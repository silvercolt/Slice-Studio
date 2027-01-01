"""Resolve an exact printer hardware combination from trusted local presets."""

from contextlib import contextmanager
import fcntl
import hashlib
import logging
import json
import math
import os
from pathlib import Path
import re
import tempfile

TEMPLATE = (
    Path("/state/template")
    if os.getenv("STUDIO_PACKAGED") == "1"
    else Path(__file__).resolve().parent
) / "multi88.3mf"
STOCK = "plus4"
PEI = "Textured PEI Plate"
PLATES = {
    PEI: "textured_plate_temp",
    "High Temp Plate": "hot_plate_temp",
    "Cool Plate": "cool_plate_temp",
    "Engineering Plate": "eng_plate_temp",
}
DEFAULT = dict(profile=STOCK, nozzle=0.4, diameter=1.75, plate=PEI)
FILES = ("machine", "process", "filament")
INVALID = "Check the printer preset pack and installed hardware."


def load(path):
    if path.is_symlink() or path.stat().st_size > 2**20:
        raise ValueError(INVALID)
    record = json.loads(path.read_text(encoding="utf8"))
    if not isinstance(record, dict):
        raise ValueError(INVALID)
    return record


def folder(root, profile):
    return (
        root / "profiles"
        if profile == STOCK or profile.startswith("vendor-")
        else root / "profiles" / "hardware" / profile
    )


def fingerprint(data):
    return hashlib.sha256(json.dumps(data, sort_keys=True, allow_nan=False).encode()).hexdigest()


def spec(pack):
    data = load(pack / "approved.json")
    if data.get("schema") != 1 or data.get("feed_verified") is not True:
        raise ValueError(INVALID)
    for key, lo, hi in (("nozzle", 0.1, 1.2), ("diameter", 1, 3)):
        if type(data.get(key)) not in (int, float) or not lo <= data[key] <= hi:
            raise ValueError(INVALID)
    if data["plate"] not in PLATES:
        raise ValueError(INVALID)
    return dict(nozzle=data["nozzle"], diameter=data["diameter"], plate=data["plate"])


def single(doc, key):
    value = doc[key]
    if not isinstance(value, list) or len(value) != 1:
        raise ValueError(INVALID)
    return float(value[0])


def validate_presets(docs, item):
    machine, process, material = (docs[k] for k in FILES)
    if (
        single(machine, "nozzle_diameter") != item["nozzle"]
        or single(material, "filament_diameter") != item["diameter"]
    ):
        raise ValueError(INVALID)
    if (
        not 0 < float(process["layer_height"]) < item["nozzle"]
        or process["curr_bed_type"] != item["plate"]
    ):
        raise ValueError(INVALID)
    for suffix in ("", "_initial_layer"):
        if not 0 < single(material, PLATES[item["plate"]] + suffix) <= 120:
            raise ValueError(INVALID)


def alternative(pack):
    if (
        pack.is_symlink()
        or not re.fullmatch("[a-z][a-z0-9-]{0,39}", pack.name)
        or pack.name == STOCK
        or pack.name.startswith("vendor-")
    ):
        raise ValueError(INVALID)
    item = spec(pack)
    docs = {k: load(pack / (k + ".json")) for k in FILES}
    validate_presets(docs, item)
    return dict(item, profile=pack.name, digest=fingerprint([item, docs]))


def vendor_plates(root):
    """Read only plates explicitly listed by the installed machine preset."""
    docs = {key: load(root / "profiles" / (key + ".json")) for key in FILES}
    supported = docs["machine"].get("supported_bed_types", [])
    if not isinstance(supported, list):
        return {}
    options = {}
    for plate, field in PLATES.items():
        if plate == PEI or plate not in supported:
            continue
        profile = "vendor-" + field.split("_")[0]
        item = dict(DEFAULT, plate=plate, profile=profile)
        docs["process"]["curr_bed_type"] = plate
        validate_presets(docs, item)
        options[profile] = dict(item, digest=fingerprint([item, docs]))
    return options


def catalog(root):
    options = {STOCK: dict(DEFAULT, digest=fingerprint(DEFAULT))}
    try:
        options.update(vendor_plates(root))
    except (ValueError, OSError, KeyError, TypeError, OverflowError):
        logging.debug("Vendor plate catalog unavailable. Using validated profiles.")
    packs = root / "profiles" / "hardware"
    if packs.is_dir() and not packs.is_symlink():
        for pack in sorted(packs.iterdir()):
            try:
                options[pack.name] = alternative(pack)
            except (ValueError, OSError, KeyError, TypeError, OverflowError):
                continue
    return options


def state(root):
    return root / "dashboard" / "monitor" / "hardware.json"


def acquire(root, *, writing=False):
    """Shared readers pin the printer settings for every worker and CLI dispatch."""
    directory = state(root).parent
    directory.mkdir(parents=True, exist_ok=True)
    descriptor = os.open(directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        mode = fcntl.LOCK_EX | fcntl.LOCK_NB if writing else fcntl.LOCK_SH
        fcntl.flock(descriptor, mode)
    except OSError:
        os.close(descriptor)
        raise
    return descriptor


@contextmanager
def lock(root, *, writing=False):
    descriptor = acquire(root, writing=writing)
    try:
        yield
    finally:
        os.close(descriptor)


def saved(root):
    path = state(root)
    if not os.path.lexists(path):
        return dict(schema=1, revision=1, profile=STOCK, digest=fingerprint(DEFAULT))
    data = load(path)
    if data.get("schema") != 1 or type(data.get("revision")) is not int or data["revision"] < 1:
        raise ValueError(INVALID)
    return data


def require_revision(root):
    from flask import abort, request

    expected = request.headers.get("X-Hardware-Revision", "1")
    if str(saved(root)["revision"]) != expected:
        abort(409, "Hardware changed. Reload the printer before continuing.")


def preview(root):
    try:
        return current(root)
    except (OSError, TypeError, ValueError, KeyError):
        return None


def current(root):
    data = saved(root)
    item = catalog(root).get(data["profile"])
    if not item or item["digest"] != data["digest"]:
        raise ValueError("Hardware presets changed. Review and save the printer hardware again.")
    return dict(item, revision=data["revision"])


def store(root, update=None):
    if update is None:
        return selection(root, None)
    with lock(root, writing=True):
        return selection(root, update)


def selection(root, update):
    data = saved(root)
    options = catalog(root)
    if update is not None:
        if not isinstance(update, dict) or update.keys() != {"revision", "profile", "digest"}:
            raise ValueError(INVALID)
        selected = options.get(update["profile"])
        if not selected or selected["digest"] != update["digest"]:
            raise ValueError(INVALID)
        if type(update["revision"]) is not int or update["revision"] != data["revision"]:
            raise RuntimeError("Hardware changed elsewhere. Reload first.")
        if update["digest"] == data["digest"] and update["profile"] == data["profile"]:
            return dict(data, options=list(options.values()))
        data = dict(
            profile=selected["profile"],
            digest=selected["digest"],
            schema=1,
            revision=data["revision"] + 1,
        )
        path = state(root)
        with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, delete=False) as stream:
            json.dump(data, stream)
        Path(stream.name).replace(path)
    return dict(data, options=list(options.values()))


def install(app, root, guard):
    from flask import abort, request
    from route_guards import exclusive

    @app.route("/api/hardware", methods=["GET", "POST"])
    def printer_hardware():
        try:
            if request.method == "GET":
                return store(root())
            payload = request.get_json()
            if payload is None:
                abort(400)
            with exclusive(guard, "Printer busy. Try again when idle."):
                store(root(), payload)
                return store(root())
        except BlockingIOError:
            return abort(409, "A printer operation is running. Wait before changing hardware.")
        except RuntimeError:
            return abort(409, "Hardware changed elsewhere. Reload first.")
        except (TypeError, ValueError, KeyError):
            return abort(400, INVALID)
        except OSError:
            return abort(503, "Check hardware storage permissions.")


def matches_spool(item, spool):
    return spool["plate"] == item["plate"] and spool["diameter_mm"] == item["diameter"]


def check_spools(item, spools):
    for spool in spools:
        if not matches_spool(item, spool) or (
            spool["box_material"] == "PLA-Wood" and item["profile"] != STOCK
        ):
            raise ValueError("Confirm spool diameter and plate in Filaments before slicing.")


def base_path(root, item, spool):
    path = folder(root, item["profile"])
    directory = root if path == root / "profiles" else path
    material = "PLA" if spool["box_material"].startswith("PLA") else "PETG"
    vendor = "QIDI" if spool["box_vendor"] == "QIDI" else "Generic"
    return directory / "bases" / (vendor + "-" + material + ".json")


def material(root, item, spool):
    path = base_path(root, item, spool)
    if path.parent.is_symlink() or not path.is_file():
        raise ValueError("Missing compatible material preset. Review printer hardware.")
    data = load(path)
    if item["profile"] != STOCK:
        if single(data, "filament_diameter") != item["diameter"]:
            raise ValueError(INVALID)
        for suffix in ("", "_initial_layer"):
            if single(data, PLATES[item["plate"]] + suffix) != spool["bed"]:
                raise ValueError("Use the approved plate temperature for this material.")
    return data


def file_digest(path):
    if path.is_symlink() or not path.is_file():
        raise ValueError("Missing verified hardware preset or template.")
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def multipart_template(item, root, default):
    path = folder(root, item["profile"])
    return default if path == root / "profiles" else path / "multi88.3mf"


def describe(root, spools, multipart=False):
    item = current(root)
    check_spools(item, spools)
    path = folder(root, item["profile"])
    if multipart:
        presets = {"template": file_digest(multipart_template(item, root, TEMPLATE))}
    else:
        presets = {k: file_digest(path / (k + ".json")) for k in FILES}
        if spools:
            presets["base"] = file_digest(base_path(root, item, spools[0]))
    return dict(item, presets=presets)


def capture(root, job, spools, multipart=False):
    item = describe(root, spools, multipart)
    with (job / "hardware.json").open("x") as stream:
        json.dump(item, stream)
    return item


def require_match(root, job):
    report = load(job / "report.json")
    if "hardware" not in report:
        selected = current(root)
        if (
            selected["revision"] == 1
            and selected["profile"] == STOCK
            and not os.path.lexists(job / "hardware.json")
        ):
            return
        raise ValueError("Review legacy hardware and slice again.")
    multi = report.get("multi")
    spools = [report["spool"]] if report.get("spool") else []
    if multi:
        spools = multi["tools"]
    item = describe(root, spools, bool(multi))
    if item != report["hardware"] or item != load(job / "hardware.json"):
        raise ValueError("Printer hardware or presets changed. Slice again.")


def configure_multipart(data, item, spools):
    if item["profile"] == STOCK:
        if any(s["bed"] != 60 for s in spools):
            raise ValueError("Use a 60 C bed for the stock multicolor template.")
        return
    n = len(spools)
    if single(data, "nozzle_diameter") != item["nozzle"] or not math.isclose(
        float(data["layer_height"]), 0.08, rel_tol=0, abs_tol=1e-9
    ):
        raise ValueError("The verified multipart template must match nozzle and fine layer height.")
    if [float(v) for v in data["filament_diameter"]] != [item["diameter"]] * n:
        raise ValueError(INVALID)
    data["curr_bed_type"] = item["plate"]
    for suffix in ("", "_initial_layer"):
        key = PLATES[item["plate"]] + suffix
        if [float(v) for v in data[key]] != [s["bed"] for s in spools]:
            raise ValueError("Check plate temperatures in the trusted multipart template.")


def verify_output(keys, item, count):
    if item["profile"] == STOCK:
        return
    if keys.get("curr_bed_type") != item["plate"]:
        raise ValueError("Plate mismatch. Slice again.")
    values = keys.get("filament_diameter", "").split(",")
    if [float(value) for value in values] != [item["diameter"]] * count:
        raise ValueError("Filament diameter mismatch. Slice again.")

"""Resolve an exact printer hardware combination from trusted local presets."""

import hashlib
import json
import os
from pathlib import Path
import re
import tempfile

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
        pass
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


def saved(root):
    path = state(root)
    if not os.path.lexists(path):
        return dict(schema=1, revision=1, profile=STOCK, digest=fingerprint(DEFAULT))
    data = load(path)
    if data.get("schema") != 1 or type(data.get("revision")) is not int or data["revision"] < 1:
        raise ValueError(INVALID)
    return data


def current(root):
    data = saved(root)
    item = catalog(root).get(data["profile"])
    if not item or item["digest"] != data["digest"]:
        raise ValueError("Hardware presets changed. Review and save the printer hardware again.")
    return dict(item, revision=data["revision"])


def store(root, update=None):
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
        except RuntimeError:
            abort(409, "Hardware changed elsewhere. Reload first.")
        except (TypeError, ValueError, KeyError):
            abort(400, INVALID)
        except OSError:
            abort(503, "Check hardware storage permissions.")

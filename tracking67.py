import guard89

"""Read-only on the printer connector. Trusted metadata is published by the slicer."""
import fcntl
import hashlib
import json
import os
import re
import tempfile
import time
import uuid
from pathlib import Path

STAGE = Path(os.environ.get("QIDI_STAGING_DIR", "/var/opt/qidi-mcp/staging"))
INDEX = STAGE / ".print-details.json"
BASE = r"plus4-s([1-4])-v([01])-f(6|7|39)-c([1-9]|1[0-9]|2[0-4])-([0-9a-f]{32})\.gcode"
OLD = re.compile(r"(?:[A-Za-z0-9][A-Za-z0-9-]{0,55}__)?mcp-([0-9a-f]{32})-(" + BASE + r")")
CLEAN = re.compile(r"[A-Za-z0-9][A-Za-z0-9-]{0,69}\.gcode")


def index():
    if INDEX.is_symlink():
        raise ValueError("Invalid print index")
    try:
        return json.loads(INDEX.read_text())
    except FileNotFoundError:
        return {}


def binding():
    printer = os.environ.get("STUDIO_PRINTER_ID")
    if not printer:
        return None
    return [printer, os.environ["STUDIO_BINDING_REVISION"]]


def record(name):
    if not CLEAN.fullmatch(name):
        return None
    x = index().get(name)
    if x is None:
        if name.startswith("MC89-"):
            raise ValueError("Missing multicolor registration.")
        return None
    if (
        not isinstance(x, dict)
        or x.get("filename") != name
        or not re.fullmatch(BASE, x.get("identity", ""))
        or not re.fullmatch("[a-f0-9]{32}", x.get("upload", ""))
        or not re.fullmatch("[a-f0-9]{64}", x.get("sha256", ""))
    ):
        raise ValueError("Invalid print metadata")
    if x.get("binding") != binding():
        return None
    if name.startswith("MC89-") or "tools89" in x:
        if not name.startswith(guard89.prefix(x.get("tools89"), x["sha256"])):
            raise ValueError("Changed multicolor registration.")
        first = x["tools89"][0]
        if tuple(map(int, re.fullmatch(BASE, x["identity"]).groups()[:4])) != tuple(
            first[k] for k in ("slot", "vendor", "filament", "color")
        ):
            raise ValueError("Changed first slot.")
    return x


def lookup(name):
    name = name.removeprefix(".cache/")
    m = None if binding() else OLD.fullmatch(name)
    if m:
        return m[2]
    row = record(name)
    if row:
        return row["identity"]
    return "" if binding() else name


def details(name):
    name = name.removeprefix(".cache/")
    m = None if binding() else OLD.fullmatch(name)
    row = None if m else record(name)
    if not row and not m:
        return None
    match = re.fullmatch(BASE, m[2] if m else row["identity"])
    s, v, f, c, job = match.groups()
    return dict(
        job=job,
        tools89=row.get("tools89") if row else None,
        slot=int(s),
        vendor=int(v),
        filament=int(f),
        color=int(c),
        upload=m[1] if m else row["upload"],
        sha256=None if m else row["sha256"],
    )


def info(name):
    try:
        return details(name)
    except (ValueError, OSError, TypeError, KeyError):
        return None


def confirm(name, digest):
    x = record(name)
    if binding() and not x:
        raise ValueError("Restage for the selected printer.")
    if x and x["sha256"] != digest:
        raise ValueError("Print metadata mismatch. Review the staged file.")


def publish(identity, raw, title, occupied, tools89=None):
    if not re.fullmatch(BASE, identity):
        raise ValueError("Invalid slot metadata")
    title = re.sub(r"(?i)\.(?:stl|gcode)$", "", title)
    title = re.sub(r"(?i)[a-f0-9]{8}-(?:[a-f0-9]{4}-){3}[a-f0-9]{12}|[a-f0-9]{32,64}", "", title)
    title = re.sub("[^A-Za-z0-9]+", "-", title).strip("-")[:56].strip("-") or "Model"
    if title.lower().startswith(("mcp-", "plus4-s")):
        title = "Print-" + title
    digest = hashlib.sha256(raw).hexdigest()
    if tools89 is not None:
        guard89.check_code(raw, tools89)
        title = guard89.prefix(tools89, digest) + title[:32]
    elif title.startswith("MC89-"):
        title = "Print-" + title
    with (STAGE / ".publish.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        db = index()
        if (STAGE / identity).exists() or any(x["identity"] == identity for x in db.values()):
            raise ValueError("Already staged")
        used = (
            {p.name.casefold() for p in STAGE.iterdir()}
            | {n.casefold() for n in db}
            | {n.casefold() for n in occupied}
        )
        name = next(
            title + ("-" + str(i) if i > 1 else "") + ".gcode"
            for i in range(1, 100000)
            if (title + ("-" + str(i) if i > 1 else "") + ".gcode").casefold() not in used
        )
        assert CLEAN.fullmatch(name)
        db[name] = dict(
            filename=name,
            identity=identity,
            upload=uuid.uuid4().hex,
            sha256=digest,
            created=int(time.time()),
        )
        if binding():
            db[name]["binding"] = binding()
        if tools89 is not None:
            db[name]["tools89"] = tools89

        def temp(b):
            with tempfile.NamedTemporaryFile(dir=STAGE, delete=False) as f:
                f.write(b)
                f.flush()
                os.fchmod(f.fileno(), 0o640)
                os.fsync(f.fileno())
                return Path(f.name)

        tmp = temp(raw)
        try:
            temp(json.dumps(db, sort_keys=True).encode()).replace(INDEX)
            os.link(tmp, STAGE / name)
        finally:
            tmp.unlink(missing_ok=True)
        return STAGE / name

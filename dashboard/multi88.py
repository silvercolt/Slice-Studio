"""Multipart PLA projects. Workspace staging never enables the legacy single-tool sender."""

from route_guards import exclusive
import hashlib
import io
import json
import math
import os
import re
import shutil
import struct
import subprocess
import tempfile
import time
import uuid
import zipfile
from pathlib import Path

from defusedxml import ElementTree as ET
from flask import abort, jsonify, request, send_file

import box42
import slicer_runtime

ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = ROOT / "multi88.3mf"
CONFIG = "Metadata/project_settings.config"
META = "Metadata/model_settings.config"
MODEL = "3D/3dmodel.model"
IDENT = [1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0]


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def read(p):
    return json.loads(p.read_text())


def write(p, v):
    t = p.with_name(uuid.uuid4().hex + ".tmp")
    t.write_text(json.dumps(v, indent=2))
    t.replace(p)


def digest(p):
    with p.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def checked(p, h):
    require(
        p.is_file() and not p.is_symlink() and digest(p) == h,
        "File changed. Reopen the original project.",
    )
    return p


def transform(v, t):
    return tuple(t[9 + i] + sum(v[k] * t[k * 3 + i] for k in range(3)) for i in range(3))


def matrix(e):
    a = list(map(float, e.get("transform", "").split())) or IDENT
    require(len(a) == 12 and all(math.isfinite(x) for x in a), "Invalid transform.")
    return a


def xml(z, name):
    info = z.getinfo(name)
    require(
        info.file_size <= 70 * 1024**2 and info.compress_type in (0, 8),
        "3MF member too large or unsupported.",
    )
    raw = z.read(info)
    require(b"<!" not in raw and b"\x00" not in raw, "Only plain UTF-8 project XML is supported.")
    x = ET.fromstring(raw.decode("utf-8-sig"))
    for e in x.iter():
        e.tag = e.tag.split("}")[-1]
    return x


def value(e, key):
    m = e.find("metadata[@key='" + key + "']")
    return m.get("value", "") if m is not None else ""


def geometry(src):
    # Rebuild geometry only. Ignore all uploaded machine settings, macros and G-code.
    with zipfile.ZipFile(src) as z:
        require(
            len(z.infolist()) < 150 and sum(x.file_size for x in z.infolist()) <= 192 * 1024**2,
            "Project exceeds import limits.",
        )
        model = xml(z, MODEL)
        meta = xml(z, META)
        items = model.findall("build/item")
        require(
            model.get("unit", "millimeter") == "millimeter"
            and len(items) == 1
            and len(meta.findall("object")) == 1,
            "Choose a single assembly in mm with one part per color.",
        )
        item = items[0]
        a = matrix(item)
        obj = meta.find("object")
        require(obj.get("id") == item.get("objectid"), "Assembly mismatch.")
        assembly = next(
            e for e in model.findall("resources/object") if e.get("id") == item.get("objectid")
        )
        components = assembly.findall("components/component")
        require(
            2 <= len(components) <= 24 and len(obj.findall("part")) == len(components),
            "Use a multipart 3MF with per-part tool assignments. Painted triangles are unsupported.",
        )
        cache = {MODEL: model}
        parts = []
        total = 0
        for comp in components:
            oid = comp.get("objectid")
            part = next(e for e in obj.findall("part") if e.get("id") == oid)
            tool = int(value(part, "extruder") or value(obj, "extruder") or 1) - 1
            require(
                0 <= tool < 4 and part.get("subtype", "normal_part") == "normal_part",
                "Only normal tool-assigned parts are supported.",
            )
            name = next(
                (v.lstrip("/") for k, v in comp.attrib.items() if k.endswith("}path")), MODEL
            )
            if name not in cache:
                cache[name] = xml(z, name)
            mesh = next(
                e for e in cache[name].findall("resources/object") if e.get("id") == oid
            ).find("mesh")
            b = matrix(comp)
            vs = [
                transform(transform(tuple(float(v.get(k)) for k in "xyz"), b), a)
                for v in mesh.find("vertices")
            ]
            ts = []
            for t in mesh.find("triangles"):
                require(
                    set(t.attrib) == {"v1", "v2", "v3"},
                    "Use per-part assignments instead of painted facets.",
                )
                tri = tuple(int(t.get(k)) for k in ("v1", "v2", "v3"))
                require(min(tri) >= 0 and max(tri) < len(vs), "Invalid triangle index.")
                ts.append(tri)
            total += len(ts)
            require(
                ts
                and total <= 900000
                and all(math.isfinite(x) and abs(x) < 10000 for v in vs for x in v),
                "Invalid mesh or over 900k faces.",
            )
            label = re.sub("[^A-Za-z0-9 ._-]", "", value(part, "name"))[:48] or "Part " + oid
            parts.append((label, tool, vs, ts))
        used = {p[1] for p in parts}
        require(
            len(used) >= 2 and used == set(range(len(used))),
            "Assign at least two consecutive tools starting at T0.",
        )
        return parts


def build(p, parts, slots):
    n = len(slots)
    require(
        n == len(set(t for _, t, _, _ in parts))
        and len(set(slots)) == n
        and all(type(s) is int and 1 <= s <= 4 for s in slots),
        "Choose one distinct Box slot per tool.",
    )
    spools = [box42.profile(s) for s in slots]
    require(
        all(
            s["box_material"] == "PLA Basic"
            and s["brand"] in ("Generic", "QIDI")
            and s["bed"] == 60
            and 190 <= s["nozzle"] <= 230
            for s in spools
        ),
        "Use QIDI or Generic PLA Basic profiles with a 60 C bed.",
    )
    with zipfile.ZipFile(TEMPLATE) as z:
        d = json.loads(z.read(CONFIG))
        template = z.read(MODEL).split(b"<resources>")[0].decode()
        extras = {k: z.read(k) for k in ["[Content_Types].xml", "_rels/.rels"]}
    ix = [
        2 if s["brand"] == "Generic" else 0 if s["rgb"].upper() == "#060606" else 1 for s in spools
    ]
    for k, v in list(d.items()):
        if isinstance(v, list) and len(v) == 3:
            d[k] = [v[i] for i in ix]
    for k in ("filament_dev_ams_drying_temperature", "filament_dev_ams_drying_time"):
        d[k] = d[k][:4] * n
    for k in ("nozzle_temperature", "nozzle_temperature_initial_layer"):
        d[k] = [str(s["nozzle"]) for s in spools]
    old = d["flush_volumes_matrix"]
    d.update(
        filament_colour=[s["rgb"] for s in spools],
        different_settings_to_system=[""] * (n + 2),
        flush_volumes_vector=["140"] * (n * 2),
        flush_volumes_matrix=[
            "0" if i == j else old[x * 3 + y] if x != y else "710"
            for i, x in enumerate(ix)
            for j, y in enumerate(ix)
        ],
    )
    lo, hi = zip(
        *[
            (
                min(v[k] for _, _, vs, _ in parts for v in vs),
                max(v[k] for _, _, vs, _ in parts for v in vs),
            )
            for k in range(3)
        ],
        strict=False,
    )
    require(
        all(0 < h - line <= m for line, h, m in zip(lo, hi, [88, 200, 275], strict=False)),
        "Assembly exceeds centered tower clearance (88 × 200 × 275 mm).",
    )
    offset = [-(lo[i] + hi[i]) / 2 for i in (0, 1)] + [-lo[2]]
    count = sum(len(ts) for _, _, _, ts in parts)
    stl = bytearray(struct.pack("<80sI", b"Slice Studio multipart", count))
    xmlout = [template + "<resources>"]
    obj = len(parts) + 1
    meta = [
        f'<config><object id="{obj}"><metadata key="name" value="Assembly"/><metadata key="extruder" value="1"/>'
    ]
    runs = []
    for i, (label, t, vs, ts) in enumerate(parts, 1):
        coords = [tuple(v[j] + offset[j] for j in range(3)) for v in vs]
        xmlout.append(f'<object id="{i}" type="model"><mesh><vertices>\n')
        xmlout.extend('<vertex x="%.9g" y="%.9g" z="%.9g"/>\n' % v for v in coords)
        xmlout.append("</vertices><triangles>\n")
        for u, v, w in ts:
            xmlout.append(f'<triangle v1="{u}" v2="{v}" v3="{w}"/>\n')
            stl.extend(struct.pack("<12fH", 0, 0, 0, *coords[u], *coords[v], *coords[w], 0))
        xmlout.append("</triangles></mesh></object>")
        runs.append(dict(name=label, tool=t, faces=len(ts)))
        meta.append(
            f'<part id="{i}" subtype="normal_part"><metadata key="name" value="{label}"/><metadata key="extruder" value="{t + 1}"/><mesh_stat face_count="{len(ts)}" edges_fixed="0" degenerate_facets="0" facets_removed="0" facets_reversed="0" backwards_edges="0"/></part>'
        )
    xmlout.append(
        f'<object id="{obj}" type="model"><components>'
        + "".join(f'<component objectid="{i}"/>' for i in range(1, obj))
        + f'</components></object></resources><build><item objectid="{obj}" transform="1 0 0 0 1 0 0 0 1 152.5 152.5 0" printable="1"/></build></model>'
    )
    meta.append(
        '</object><plate><metadata key="plater_id" value="1"/><metadata key="locked" value="false"/><metadata key="filament_map_mode" value="Manual"/><metadata key="filament_maps" value="'
        + " ".join(["1"] * n)
        + f'"/><model_instance><metadata key="object_id" value="{obj}"/><metadata key="instance_id" value="0"/><metadata key="identify_id" value="3882"/></model_instance></plate></config>'
    )
    with zipfile.ZipFile(p / "source.3mf", "w", 8) as z:
        for k, v in extras.items():
            z.writestr(k, v)
        z.writestr(MODEL, "".join(xmlout))
        z.writestr(META, "".join(meta))
        z.writestr(CONFIG, json.dumps(d, indent=2))
    (p / "input.stl").write_bytes(stl)
    (p / "presets").mkdir(exist_ok=True)
    write(
        p / "presets/process.json",
        {
            k: d[k]
            for k in (
                "layer_height",
                "wall_loops",
                "sparse_infill_density",
                "sparse_infill_pattern",
                "brim_width",
            )
        },
    )
    return dict(runs=runs, tools=spools, source=digest(p / "source.3mf"), height=hi[2] - lo[2])


def verify(p, m):
    checked(p / "source.3mf", m["source"])
    g = p / "output.gcode"
    require(1000 < g.stat().st_size < 128 * 1024**2, "G-code size outside limits.")
    with zipfile.ZipFile(p / "project.3mf") as z:
        require(
            z.getinfo("Metadata/plate_1.gcode").file_size == g.stat().st_size
            and z.read("Metadata/plate_1.gcode") == g.read_bytes(),
            "Embedded toolpath differs.",
        )
    data = read(p / "result.json")
    require(data["return_code"] == 0 and len(data["sliced_plates"]) == 1, "Slice failed.")
    f = data["sliced_plates"][0]["filaments"]
    tools = m["tools"]
    expected = set(range(len(tools)))
    require(
        {int(r["id"]) - 1 for r in f if r["main_used_g"] > 0} == expected,
        "Missing model extrusion for a color.",
    )
    used = set()
    layers = []
    changes = 0
    tool = None
    wall = False
    keys = {}
    for line in g.open():
        if line.startswith("; Z_HEIGHT:"):
            layers.append(float(line.split()[-1]))
        if line.startswith("; FEATURE:"):
            wall = "wall" in line.lower()
        if line.startswith("TOOL_CHANGE_START "):
            changes += 1
        if re.fullmatch(r"T\d+\s*", line):
            tool = int(line[1:])
            require(tool in expected, "Unexpected tool.")
        if (
            wall
            and line.startswith(("G1 X", "G2 X", "G3 X"))
            and " E" in line
            and " E-" not in line
        ):
            used.add(tool)
        if line.startswith("; ") and " = " in line:
            k, v = line[2:].split(" = ", 1)
            keys[k] = v.strip()
    require(
        used == expected
        and changes >= len(tools) - 1
        and layers
        and abs(layers[-1] - m["height"]) < 0.13
        and all(0 < b - a < 0.09 for a, b in zip(layers, layers[1:], strict=False)),
        "Incomplete toolpath. Review the assembly.",
    )
    for k, v in dict(
        nozzle_temperature=",".join(str(s["nozzle"]) for s in tools),
        filament_colour=";".join(s["rgb"] for s in tools),
        filament_type=";".join(["PLA"] * len(tools)),
        printer_model="X-Plus 4",
        nozzle_diameter="0.4",
        layer_height="0.08",
        enable_prime_tower="1",
    ).items():
        require(keys.get(k) == v, "Profile mismatch in " + k)
    m.update(
        changes=changes,
        layers=len(layers),
        project=digest(p / "project.3mf"),
        grams=[
            round(next(x["total_used_g"] for x in f if int(x["id"]) == i + 1), 2)
            for i in sorted(expected)
        ],
    )
    return f


# Docker mount option inside the isolated slicer, not a host file path.
DOCKER_TMPFS = "/tmp:rw,nosuid,nodev,size=768m"  # nosec B108


def slice_project(p, m):
    cmd = [
        "docker",
        "run",
        "--rm",
        "--network=none",
        "--pull=never",
        "--read-only",
        "--tmpfs",
        DOCKER_TMPFS,
        "--cap-drop=ALL",
        "--security-opt=no-new-privileges",
        "--memory=5g",
        "--cpus=4",
        "--pids-limit=256",
        "--ulimit",
        "fsize=134217728:134217728",
        "--user",
        f"{os.getuid()}:{os.getgid()}",
        "-v",
        f"{p}:/job",
        "-w",
        "/job",
        "--entrypoint",
        "/usr/bin/timeout",
        "slice-studio-qidi:2.7.2.73",
        "865",
        "xvfb-run",
        "-a",
        "/opt/qidi/AppRun",
        "--arrange",
        "0",
        "--slice",
        "0",
        "--outputdir",
        "/job",
        "--export-3mf",
        "project.3mf",
        "/job/source.3mf",
    ]
    cmd = slicer_runtime.command(cmd, p)
    with (p / "slice.log").open("wb") as log:
        r = subprocess.run(cmd, cwd=p, stdout=log, stderr=subprocess.STDOUT, timeout=895)
    require(
        r.returncode == 0,
        "QIDI Studio could not slice this assembly. Check geometry and prime tower clearance.",
    )
    (p / "plate_1.gcode").rename(p / "output.gcode")
    f = verify(p, m)
    return dict(
        spool=None,
        review_required=True,
        multi=m,
        input_sha256=digest(p / "input.stl"),
        sha256=digest(p / "output.gcode"),
        bytes=(p / "output.gcode").stat().st_size,
        filaments=f,
        slicer_log_errors=sorted(
            set(
                line.split("[error]")[-1].strip()[:180]
                for line in (p / "slice.log").open(errors="replace")
                if "[error]" in line
            )
        )[:24],
    )


def stage(p, hashval):
    r = read(p / "report.json")
    m = r["multi"]
    require(r["sha256"] == hashval, "Slice changed. Reload first.")
    for file, h in [
        ("output.gcode", hashval),
        ("project.3mf", m["project"]),
        ("input.stl", r["input_sha256"]),
        ("source.3mf", m["source"]),
    ]:
        checked(p / file, h)
    write(p / "workspace-stage.json", dict(hash=hashval, at=time.time()))


def staged(p, j):
    marker = p / "workspace-stage.json"
    if j.get("multi") and marker.is_file():
        x = read(marker)
        if x["hash"] == j["hash"]:
            return x["at"]
    return 0


def install(app, job, summary, guard):
    @app.get("/api/multi88/<jid>/project")
    def project88(jid):
        p = job(jid)
        m = read(p / "report.json")["multi"]
        return send_file(
            checked(p / "project.3mf", m["project"]),
            as_attachment=True,
            download_name="SliceStudio-" + jid[:8] + ".3mf",
        )

    @app.post("/api/multi88/<action>")
    def multi88(action):
        with exclusive(guard, "Another slice is running."):
            try:
                if action == "stage":
                    a = request.get_json()
                    require(a.get("reviewed") is True, "Review the staged colors first.")
                    p = job(a["id"])
                    stage(p, a["hash"])
                    return jsonify(ok=True)
                require(action in ("import", "reslice"), "Unknown operation.")
                require(shutil.disk_usage(ROOT).free > 1600 * 1024**2, "Low disk space.")
                if action == "reslice":
                    a = request.get_json()
                    origin = job(a["id"])
                    j = summary(origin)
                    require(j.get("multi") and j["hash"] == a["hash"], "Reopen the multicolor job.")
                    src = checked(origin / "source.3mf", j["multi"]["source"])
                    slots = a["slots"]
                    name = j["name"]
                else:
                    require(
                        request.mimetype == "application/octet-stream"
                        and request.content_length
                        and request.content_length <= 64 * 1024**2,
                        "Choose a multipart 3MF under 64 MiB.",
                    )
                    src = io.BytesIO(request.get_data())
                    name = re.sub("[^a-zA-Z0-9 ._-]", "", request.args.get("name", "Assembly"))[:95]
                    slots = None
                with tempfile.TemporaryDirectory(dir=ROOT / "jobs") as td:
                    w = Path(td) / "assembly"
                    w.mkdir()
                    parts = geometry(src)
                    if slots is None:
                        number = len({t for _, t, _, _ in parts})
                        if "slots" not in request.args:
                            return jsonify(
                                parts=[dict(name=line, tool=t) for line, t, _, _ in parts],
                                number=number,
                            )
                        slots = json.loads(request.args["slots"])
                    m = build(w, parts, slots)
                    del parts
                    report = slice_project(w, m)
                    jid = uuid.uuid4().hex
                    report["job"] = jid
                    write(w / "dashboard.json", dict(name=name))
                    write(w / "report.json", report)
                    w.rename(ROOT / "jobs" / jid)
                return jsonify(summary(job(jid)))
            except (
                ValueError,
                KeyError,
                TypeError,
                StopIteration,
                ET.ParseError,
                zipfile.BadZipFile,
                IndexError,
            ) as e:
                return abort(
                    400,
                    str(e)[:170]
                    if type(e) is ValueError
                    else "Use a single QIDI multipart 3MF with tool-assigned meshes.",
                )

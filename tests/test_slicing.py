"""Exercise the application through the actual multipart import and staging pipeline."""

import hashlib
import io
import json
import shutil
import subprocess
import zipfile
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import parse_qs

import pytest
import app
import box42 as box
import multi88 as multi


@pytest.fixture
def workspace(tmp_path, monkeypatch):
    for folder in ("jobs", "library", "profiles", "bases"):
        (tmp_path / folder).mkdir()
    shutil.copytree(Path(__file__).resolve().parents[1] / "examples/slots", tmp_path / "slots")
    for module in (app, box, multi):
        monkeypatch.setattr(module, "ROOT", tmp_path)
    monkeypatch.setattr(app, "jobs", tmp_path / "jobs")
    monkeypatch.setattr(multi.hardware, "TEMPLATE", tmp_path / "template.3mf")
    monkeypatch.setattr(shutil, "disk_usage", lambda _: SimpleNamespace(free=3 * 1024**3))
    monkeypatch.delenv("STUDIO_SLICER", raising=False)
    return tmp_path


@pytest.fixture
def client(workspace):
    c = app.app.test_client()
    c.environ_base.update(HTTP_X_SESSION=app.KEY, HTTP_ORIGIN=app.ORIGIN)
    c.environ_base["HTTP_X_CSRFTOKEN"] = c.get("/api/csrf", base_url=app.ORIGIN).json["token"]

    def call(path, method="POST", **kwargs):
        return c.open("/api/" + path, base_url=app.ORIGIN, method=method, **kwargs)

    return call


@pytest.fixture
def spool(workspace):
    return box.profile(1)


@pytest.mark.parametrize("diameter", [1.74999, 1.75001, 2.85, True, "1.75", float("nan")])
def test_bad_diameter(spool, diameter):
    with pytest.raises(ValueError, match="preset"):
        box.validate(dict(spool, diameter_mm=diameter), 1)


def test_preset_config(workspace, spool):
    for key in ("machine", "process", "filament"):
        multi.write(workspace / f"profiles/{key}.json", {"name": key})
    for s in (spool, box.WALNUT):
        multi.write(workspace / f"bases/{s['box_vendor']}-PLA.json", {})
        job = workspace / str(s["slot"])
        job.mkdir()
        output = box.prepare(workspace, job, s)
        filament = multi.read(output / "filament.json")
        process = multi.read(output / "process.json")
        assert filament["filament_colour"] == [s["rgb"]]
        assert filament["textured_plate_temp"] == ["60"]
        assert filament["nozzle_temperature_initial_layer"] == [str(s["nozzle"])]
        assert process["curr_bed_type"] == s["plate"]
        if box.walnut(s):
            assert filament["filament_max_volumetric_speed"] == ["5"]
            assert process["outer_wall_speed"] == ["38"]
            assert box.ids(s) == dict(vendor=0, filament=6, color=21)


@pytest.fixture
def printer(monkeypatch):
    state = dict(
        save_variables={"variables": {"enable_box": 1, "value_t0": "slot1"}},
        box_extras={
            "boxes": [{"is_online": 1, "box_inserted_0": 1}],
            "box_button_state": 0,
            "b_endstop_state": 0,
            "loaded_slot": "slot0",
            "last_load_slot": "slot0",
        },
        print_stats={"state": "standby"},
        virtual_sdcard={"is_active": False},
        pause_resume={"is_paused": False},
        webhooks={"state": "ready"},
    )
    state["box_stepper slot0"] = {"runout_button": 0}
    v = state["save_variables"]["variables"]
    for i in range(4):
        v.update({f"vendor_slot{i}": 1, f"filament_slot{i}": 7, f"color_slot{i}": 1, f"slot{i}": 1})
    writes = []

    def transport(url, data=None, timeout=None):
        assert url.startswith(box.BASE + "/") and timeout == 6
        if url.endswith(".cfg"):
            return io.BytesIO(
                b"[vendor_list]\n1=QIDI\n[fila7]\nfilament=PLA Basic\n[colordict]\n1=#FAFAFA\n2=#060606\n"
            )
        if data:
            cmd = parse_qs(data.decode())["script"][0]
            writes.append(cmd)
            if cmd == "SAVE_VARIABLE VARIABLE=color_slot0 VALUE=1":
                v["color_slot0"] = 1
            elif "VARIABLE=value_t0" in cmd:
                v["value_t0"] = "slot0"
            else:
                raise AssertionError(cmd)
            return io.BytesIO(b'{"result":"ok"}')
        return io.BytesIO(json.dumps({"result": {"status": state}}).encode())

    monkeypatch.setattr(box.client, "open", transport)
    return state, v, writes


def test_slot_readback_and_interlocks(printer, spool):
    state, v, writes = printer
    v["slot0"] = 2
    assert box.read()[2][1]["configured"]
    state["box_stepper slot0"]["runout_button"] = 1
    with pytest.raises(ValueError, match="No spool"):
        box.verify_slot(spool)
    v["color_slot0"] = 2
    state["box_stepper slot0"]["runout_button"] = 0
    with pytest.raises(ValueError, match="Unload"):
        box.sync(spool)
    v["slot0"] = 1
    state["print_stats"]["state"] = "printing"
    with pytest.raises(ValueError, match="idle"):
        box.sync(spool)
    state["print_stats"]["state"] = "complete"
    assert not writes
    box.sync(spool)
    assert v["color_slot0"] == 1 and len(writes) == 1
    state["virtual_sdcard"]["is_active"] = True
    with pytest.raises(ValueError, match="idle"):
        box.verify_slot(spool, True)
    state["virtual_sdcard"]["is_active"] = False
    with pytest.raises(ValueError, match="Enable Box"):
        box.verify_slot(spool)
    box.verify_slot(spool, True)
    assert v["value_t0"] == "slot0" and len(writes) == 2
    box.verify_slot(spool, True)
    assert len(writes) == 2


def test_library_validation(printer, client, workspace):
    payload = dict(material="PLA", brand="QIDI", product="PLA Basic", color=1, nozzle=215, bed=60)
    assert client("save", json=dict(payload, nozzle=280)).status_code == 400
    key = client("save", json=payload).json["key"]
    assert multi.read(workspace / f"library/{key}.json")["nozzle"] == 215
    state = client("box", "GET").json
    assert state["library"][key]["color_id"] == 1
    assert len(state["slots"]) == 4
    printer[0]["box_extras"]["boxes"][0]["is_online"] = 0
    assert client("box", "GET").json["live"] is None


def test_stl_roundtrip(monkeypatch, workspace, client, spool):
    raw = b"solid part\n" + b" " * 95 + b"endsolid part"
    digest = hashlib.sha256(raw).hexdigest()
    code = b"G1 X0"
    jid = "b" * 32
    folder = workspace / "jobs" / jid
    commands = []

    def invoke(args, **kwargs):
        commands.append(args)
        assert args[0] == str(workspace / "slice")
        if args[1] == "--stage":
            assert args[2] == jid
            return subprocess.CompletedProcess(args, 0, "/staging/checked.gcode")
        assert Path(args[2]).read_bytes() == raw
        assert args[-1] == "--model-name=part.stl"
        folder.mkdir()
        (folder / "output.gcode").write_bytes(code)
        (folder / "input.stl").write_bytes(raw)
        report = dict(
            job=jid,
            spool=spool,
            input_sha256=digest,
            sha256=multi.digest(folder / "output.gcode"),
            bytes=len(code),
        )
        multi.write(folder / "report.json", report)
        multi.write(
            folder / "result.json",
            dict(sliced_plates=[dict(total_predication=12, filaments=[dict(total_used_g=2.34)])]),
        )
        return subprocess.CompletedProcess(args, 0, "ok\n" + json.dumps(report))

    monkeypatch.setattr(subprocess, "run", invoke)

    def upload(profile, checksum):
        return client(
            "slice?slot=1&name=part.stl",
            headers={"X-Profile": json.dumps(profile), "X-Digest": checksum},
            content_type="application/octet-stream",
            data=raw,
        )

    assert upload({}, digest).status_code == 400
    assert upload(spool, "stale").status_code == 400
    assert commands == []
    data = upload(spool, digest).json
    assert data["name"] == "part.stl" and data["grams"] == pytest.approx(2.34)
    with app.app.test_request_context():
        assert app.history().json == [data]
    url = f"file/{jid}/output.gcode"
    assert client(url, "GET").data == code
    a = dict(id=jid, hash=data["hash"], reviewed=False)
    assert client("stage", json=a).status_code == 400
    assert len(commands) == 1
    assert client("stage", json=dict(a, reviewed=True)).json["result"] == "checked.gcode"
    (folder / "output.gcode").write_bytes(b"modified")
    assert client(url, "GET").status_code == 400


def assembly(bad=""):
    mesh = '<mesh><vertices><vertex x="0" y="0" z="0"/><vertex x="1" y="0" z="0.16"/><vertex x="0" y="2" z="0"/></vertices><triangles><triangle v1="0" v2="1" v3="2"/></triangles></mesh>'
    model = f'<model><resources><object id="1">{mesh}</object><object id="2">{mesh}</object><object id="3"><components><component objectid="1"/><component objectid="2" transform="1 0 0 0 1 0 0 0 1 1 0 0"/></components></object></resources><build><item objectid="3"/></build></model>'
    meta = '<config><object id="3"><part id="1"><metadata key="extruder" value="1"/></part><part id="2"><metadata key="extruder" value="2"/></part></object></config>'
    src = io.BytesIO()
    with zipfile.ZipFile(src, "w") as z:
        if bad:
            model = model.replace(*bad)
        z.writestr(multi.MODEL, model)
        z.writestr(multi.META, meta)
        z.writestr("unexpected.gcode", "ignored")
    return src.getvalue()


@pytest.mark.parametrize(
    "bad",
    [
        ('v3="2"', 'v3="4"'),
        ('z="0"', 'z="nan"'),
        ("<model>", '<model unit="inch">'),
        ('transform="1', 'transform="2 1'),
        ("<triangle ", '<triangle paint="red" '),
    ],
)
def test_geometry_limits(bad):
    with pytest.raises(ValueError):
        multi.geometry(io.BytesIO(assembly(bad)))


def simulator(args, cwd, stdout, **kwargs):
    assert "--network=none" in args and "--read-only" in args
    with zipfile.ZipFile(cwd / "source.3mf") as source:
        assert "unexpected.gcode" not in source.namelist()
        cfg = json.loads(source.read(multi.CONFIG))
    colors = ";".join(cfg["filament_colour"])
    code = f"""; nozzle_temperature = 210,210
; filament_colour = {colors}
; filament_type = PLA;PLA
; printer_model = X-Plus 4
; nozzle_diameter = 0.4
; layer_height = 0.08
; enable_prime_tower = 1
; Z_HEIGHT: 0.08
; FEATURE: outer wall
T0
G1 X1 E1
TOOL_CHANGE_START 1
T1
; Z_HEIGHT: 0.16
G1 X2 E1
""" + ("; line\n" * 160)
    (cwd / "plate_1.gcode").write_text(code)
    with zipfile.ZipFile(cwd / "project.3mf", "w") as out:
        out.writestr("Metadata/plate_1.gcode", code)
    multi.write(
        cwd / "result.json",
        dict(
            return_code=0,
            sliced_plates=[
                dict(
                    total_predication=42,
                    filaments=[dict(id=i, main_used_g=i, total_used_g=i + 0.1) for i in (1, 2)],
                )
            ],
        ),
    )
    stdout.write(b"[error] review color\n")
    return subprocess.CompletedProcess(args, 0)


def test_two_tool_job(workspace, spool, monkeypatch, client):
    multi.write(workspace / "slots/2.json", dict(spool, slot=2, color_id=2, rgb="#060606"))
    config = dict(
        layer_height="0.08",
        wall_loops="2",
        sparse_infill_density="15%",
        sparse_infill_pattern="grid",
        brim_width="0",
        filament_dev_ams_drying_temperature=[0] * 12,
        filament_dev_ams_drying_time=[0] * 12,
        flush_volumes_matrix=list(range(9)),
        filament_type=["PLA"] * 3,
    )
    with zipfile.ZipFile(multi.hardware.TEMPLATE, "w") as template:
        template.writestr(multi.CONFIG, json.dumps(config))
        template.writestr(multi.MODEL, "<model><resources></resources></model>")
        for key in ("[Content_Types].xml", "_rels/.rels"):
            template.writestr(key, "placeholder")
    monkeypatch.setattr(subprocess, "run", simulator)

    def upload(slots=""):
        return client(
            "multi88/import?name=test.3mf" + slots,
            content_type="application/octet-stream",
            data=assembly(),
        )

    assert upload().json["number"] == 2
    assert upload("&slots=[1,1]").status_code == 400
    assert not list((workspace / "jobs").iterdir())
    j = upload("&slots=[1,2]").json
    assert j["multi"]["grams"] == pytest.approx([1.1, 2.1])
    assert j["multi"]["changes"] == 1 and j["multi"]["layers"] == 2
    assert j["warnings"] == ["review color"]
    p = workspace / "jobs" / j["id"]
    assert client(f"multi88/{p.name}/project", "GET").data == (p / "project.3mf").read_bytes()
    a = dict(id=j["id"], hash=j["hash"], reviewed=True)
    assert client("multi88/stage", json=dict(a, reviewed=False)).status_code == 400
    assert not multi.staged(p, j)
    assert client("multi88/stage", json=a).json["ok"]
    assert multi.staged(p, j) > 0
    new = client("multi88/reslice", json=dict(a, slots=[2, 1])).json
    assert new["id"] != j["id"] and new["multi"]["tools"][0]["slot"] == 2
    (p / "output.gcode").write_bytes(b"changed")
    assert client("multi88/stage", json=a).status_code == 400

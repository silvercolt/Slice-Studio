"""Run the real transfer, approval and monitor paths against an offline Moonraker."""

import asyncio
import fcntl
import hashlib
import io
import json
import re
import sys
import threading
import time
from pathlib import Path
from unittest.mock import AsyncMock, Mock
from urllib.parse import parse_qs, unquote

import httpx
import pytest
from flask import Flask
from PIL import Image

import control69
import guard89
import studio_config
import tracking67 as tracking
from v62 import local
from v66 import review66 as review

run = asyncio.run
JOB = "e" * 32
IDENTITY = f"plus4-s1-v0-f7-c2-{JOB}.gcode"
REMOTE = "mcp-" + "a" * 32 + "-" + IDENTITY
CODE = b"; Model label: Twist\n; inert fixture\n"
DIGEST = hashlib.sha256(CODE).hexdigest()
TOOLS = [
    dict(tool=i, slot=i + 1, vendor=0, filament=7, color=i + 2, rgb=color, nozzle=205, purge=240)
    for i, color in enumerate(["#112233", "#445566"])
]
MULTI = b"""; nozzle_temperature = 205,205
; nozzle_temperature_initial_layer = 205,205
; textured_plate_temp = 60,60
; textured_plate_temp_initial_layer = 60,60
; filament_colour = #112233;#445566
; filament_vendor = Generic;Generic
; filament_type = PLA;PLA
; nozzle_temperature_range_high = 240,240
; nozzle_diameter = 0.4
; printer_model = X-Plus 4
; enable_prime_tower = 1
; model printing time: 1m; total estimated time: 2m 12s
PRINT_START EXTRUDER=0
T0
TOOL_CHANGE_START F=0 T=1
T1
"""


def scene(mark=False):
    image = Image.new("RGB", (640, 480), "white")
    image.paste("black", (0, 0, 320, 480))
    if mark:
        image.paste("white", (100, 300, 160, 400))
    out = io.BytesIO()
    image.save(out, "PNG")
    return out.getvalue()


class Printer:
    """HTTP contract double. Only allow explicitly modeled requests."""

    def __init__(self):
        self.server = dict(klippy_connected=True, klippy_state="ready")
        self.disk = dict(total=2_000_000_000, used=500_000_000, free=1_500_000_000)
        self.metadata = dict(
            size=len(CODE),
            slicer="QIDI Studio",
            estimated_time=80,
            nozzle_diameter=0.4,
            layer_height=0.16,
            filament_type="PLA",
        )
        self.files = {REMOTE: CODE}
        self.actions = []
        self.camera = scene()
        self.age = 0
        self.frame = 0
        self.post_result = "ok"
        self.upload_started = False
        self.variables = dict(enable_box=1)
        self.box = dict(is_online=1, filament_info=[])
        self.objects = {
            "webhooks": dict(state="ready"),
            "pause_resume": dict(is_paused=False),
            "virtual_sdcard": dict(is_active=False, file_position=5, file_size=len(CODE)),
            "print_stats": dict(state="standby", filename=REMOTE),
            "extruder": {},
            "heater_bed": {},
            "heater_generic chamber": {},
            "idle_timeout": dict(state="Idle"),
            "filament_switch_sensor fila": dict(enabled=True, filament_detected=True),
            "filament_motion_sensor box_motion_sensor": dict(enabled=True, filament_detected=True),
            "save_variables": dict(variables=self.variables),
            "box_extras": dict(boxes=[self.box], box_button_state=0),
        }
        for i, t in enumerate(TOOLS):
            self.variables.update(
                {
                    f"value_t{i}": f"slot{i}",
                    f"slot{i}": 1,
                    f"vendor_slot{i}": 0,
                    f"filament_slot{i}": 7,
                    f"color_slot{i}": t["color"],
                }
            )
            self.box[f"box_inserted_{i}"] = 1
            self.box["filament_info"].append(
                dict(
                    index=i,
                    filament_type="PLA",
                    filament_id="QFA00",
                    color_rgb_str=[t["rgb"]],
                    min_temp=190,
                    max_temp=245,
                )
            )
            self.objects[f"box_stepper slot{i}"] = dict(runout_button=0)

    def mode(self, state):
        self.objects["print_stats"]["state"] = state
        self.objects["pause_resume"]["is_paused"] = state == "paused"
        self.objects["virtual_sdcard"]["is_active"] = state == "printing"

    def request(self, req):
        path = req.url.path
        assert req.url.host in ("moon.invalid", "camera.invalid")
        if req.method == "POST":
            self.actions.append((path, dict(req.url.params)))
            if path == "/server/files/upload":
                name = re.search(rb'filename="([^"]+)"', req.content)[1].decode()
                content = req.content.split(b"application/octet-stream\r\n\r\n")[1].rsplit(
                    b"\r\n--", 1
                )[0]
                assert b'name="print"\r\n\r\nfalse' in req.content
                assert hashlib.sha256(content).hexdigest().encode() in req.content
                assert name not in self.files
                self.files[name] = content
                return httpx.Response(
                    200,
                    json=dict(
                        item=dict(path=name, root="gcodes", size=len(content)),
                        print_started=self.upload_started,
                        print_queued=False,
                    ),
                )
            assert path in [f"/printer/print/{op}" for op in ("start", "pause", "resume", "cancel")]
            return httpx.Response(200, json=dict(result=self.post_result))
        if path in ("/webcam/", "/webcam2/"):
            self.frame += 1
            return httpx.Response(
                200, content=self.camera + str(self.frame).encode(), headers={"Age": str(self.age)}
            )
        if path.startswith("/server/files/gcodes/"):
            return httpx.Response(
                200, content=self.files[path.removeprefix("/server/files/gcodes/")]
            )
        names = unquote(req.url.query.decode()).split("&")
        values = {
            "/server/info": self.server,
            "/printer/info": {"state": "ready"},
            "/server/files/list": [
                dict(path=k, size=len(v), modified=i) for i, (k, v) in enumerate(self.files.items())
            ],
            "/printer/objects/list": {"objects": list(self.objects)},
            "/printer/objects/query": {
                "status": {k: self.objects[k] for k in names if k in self.objects}
            },
            "/server/files/directory": dict(disk_usage=self.disk),
            "/server/history/list": dict(jobs=[]),
            "/server/files/metadata": self.metadata,
        }
        return httpx.Response(200, json={"result": values[path]})


@pytest.fixture
def lab(monkeypatch, tmp_path):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "connector"))
    for k, v in dict(
        MOONRAKER_URL="http://moon.invalid",
        CAMERA_BASE="http://camera.invalid",
        V3C_SHA="fixture",
        V64_SHA="fixture",
    ).items():
        monkeypatch.setenv(k, v)
    import server
    from v62 import bridge

    printer = Printer()
    printer.api, printer.bridge = server, bridge
    client = httpx.AsyncClient

    def offline(**kwargs):
        assert kwargs["trust_env"] is False and kwargs["follow_redirects"] is False
        return client(transport=httpx.MockTransport(printer.request), **kwargs)

    monkeypatch.setattr(httpx, "AsyncClient", offline)
    monkeypatch.setattr(server, "PRINTER_URL", "http://moon.invalid")
    monkeypatch.setattr(server, "CAMERA_BASE", "http://camera.invalid")
    monkeypatch.setattr(server, "V3B_DIR", tmp_path / "approvals")
    stage = tmp_path / "stage"
    stage.mkdir()
    monkeypatch.setattr(server, "V3_STAGE", stage)
    monkeypatch.setattr(review, "STAGE", stage)
    monkeypatch.setattr(tracking, "STAGE", stage)
    monkeypatch.setattr(tracking, "INDEX", stage / ".print-details.json")
    (stage / IDENTITY).write_bytes(CODE)
    ref = tmp_path / "ref.png"
    ref.write_bytes(printer.camera)
    chain = tmp_path / "chain.rgb"
    chain.write_bytes(bytes(216 * 80 * 3))
    for key, f in [("V3C", ref), ("V64", chain)]:
        monkeypatch.setattr(server, key + "_SHA", hashlib.sha256(f.read_bytes()).hexdigest())
    monkeypatch.setattr(server, "V3C_REF", ref)
    monkeypatch.setattr(server, "V64_CHAIN", chain)
    monkeypatch.setattr(server, "PLATE74", tmp_path / "plates")
    server.PLATE74.mkdir()
    monkeypatch.setattr(asyncio, "sleep", AsyncMock())
    return printer


def test_readonly_tools(lab):
    s = lab.api
    assert run(s.get_server_info()) == lab.server
    assert run(s.get_printer_info()) == {"state": "ready"}
    assert run(s.get_printer_status())["status"]["webhooks"]["state"] == "ready"
    assert run(s.get_print_history()) == dict(jobs=[])
    assert run(s.get_print_diagnostics())["klipper_connected"]
    assert "heater_generic chamber" in run(s.get_chamber_status())["status"]
    assert "box_extras" in run(s.get_filament_status())["status"]
    assert run(s.get_printer_storage())["used_percent"] == 25
    assert run(s.list_print_files(0, -2))["files"][0]["path"] == REMOTE
    assert run(s.get_file_metadata(REMOTE)) == lab.metadata
    assert run(s.get_print_estimate(REMOTE))["estimated_seconds"] == 80
    assert run(s.query_objects(["other"]))["missing_objects"] == ["other"]
    for name in ["", "../x.gcode", "bad.txt", "a\\b.gcode"]:
        with pytest.raises(ValueError):
            run(s.get_file_metadata(name))
        with pytest.raises(ValueError):
            s.v3_printer_name(name)
    assert run(s.get_camera_snapshot()).data.startswith(b"\x89PNG")
    lab.camera = b"\xff\xd8"
    assert run(s.get_camera_snapshot("front")).data.startswith(lab.camera)
    assert lab.actions == []


def test_preflight(lab):
    s = lab.api
    good = run(s.check_print_readiness(REMOTE))
    assert good["software_preflight_passed"] and not good["physical_readiness_verified"]
    lab.server.update(
        warnings=["motion warning"], failed_components=["files"], klippy_connected=False
    )
    lab.objects["webhooks"]["state"] = "shutdown"
    lab.objects["filament_switch_sensor fila"]["enabled"] = False
    lab.objects["filament_motion_sensor box_motion_sensor"]["filament_detected"] = False
    lab.mode("paused")
    lab.disk["free"] = 0
    lab.age = 2
    bad = run(s.check_print_readiness("missing.gcode"))
    assert not bad["software_preflight_passed"]
    assert len(bad["software_blockers"]) == 7
    assert len(bad["cautions"]) == 3
    assert "Cached" in bad["plate_check"]["blocker"]
    with pytest.raises(ValueError, match="Upload blocked"):
        run(s.upload_print_file(IDENTITY))
    with pytest.raises(ValueError, match="not confirmed"):
        run(s.v3b_job())
    with pytest.raises(ValueError, match="filament"):
        run(s.v3b_check_filament())
    assert not lab.actions


def test_camera_integrity(lab, monkeypatch):
    s = lab.api
    first = run(s.v3c_require())
    assert run(s.v3c_require(first))["chain_pose"] == "original"
    lab.frame = 0
    with pytest.raises(ValueError, match="repeated frames"):
        run(s.v3c_require(first))
    ref = s.v3c_decode(scene())
    parked = s.v64_refs(ref)["parked"]
    assert s.v64_match(ref, [parked, parked])[0] == "parked"
    for frames in [(ref,), (parked, ref)]:
        with pytest.raises(ValueError):
            s.v64_match(ref, frames)
    lab.camera = scene(True)
    with pytest.raises(ValueError, match="Lower camera"):
        run(s.v3c_require())
    for data in [b"error", b"z" * 4194305]:
        lab.camera = data
        with pytest.raises(ValueError):
            run(s.get_camera_snapshot())
        assert not run(s.check_build_plate())["matches_reference"]
    monkeypatch.setattr(s, "v3c_frame", AsyncMock(return_value=scene()))
    with pytest.raises(ValueError, match="Duplicate"):
        run(s.v3c_inspect())
    s.V64_CHAIN.write_bytes(b"altered")
    with pytest.raises(ValueError, match="integrity"):
        s.v64_refs(ref)
    pointer = s.PLATE74 / "current"
    pointer.write_text("invalid")
    with pytest.raises(ValueError, match="Invalid calibration"):
        s.reference74()
    pointer.write_text(DIGEST)
    (s.PLATE74 / DIGEST).write_bytes(b"wrong")
    with pytest.raises(ValueError, match="Saved reference"):
        s.reference74()
    s.V3C_REF.write_bytes(b"changed")
    assert not run(s.check_build_plate())["matches_reference"]
    assert not lab.actions


def test_staged_upload_guards(lab):
    s = lab.api
    stage = s.V3_STAGE
    (stage / "ignore.txt").touch()
    (stage / "zero.gcode").touch()
    (stage / "link.gcode").symlink_to(stage / IDENTITY)
    assert run(s.list_staged_files())["total_files"] == 1
    with pytest.raises(OSError):
        s.v3_open_staged("link.gcode")
    with pytest.raises(ValueError, match="nonempty"):
        s.v3_open_staged("zero.gcode")
    for raw, reason in [
        (b"bad\x00data", "NUL"),
        (b"T2", "Multicolor"),
        (b"TOOL_CHANGE_START", "Multicolor"),
    ]:
        (stage / "invalid.gcode").write_bytes(raw)
        with pytest.raises(ValueError, match=reason):
            run(s.upload_print_file("invalid.gcode"))
    with pytest.raises(ValueError, match="changed"):
        run(s.upload_checked66(IDENTITY, "0" * 64))
    lab.disk["free"] = s.V3_RESERVE_BYTES
    with pytest.raises(ValueError, match="storage"):
        run(s.upload_print_file(IDENTITY))
    assert not lab.actions


def test_staged_digest_checks_size_across_chunks_and_rewinds(lab):
    payload = b"G1 X1\n" * 180000
    stream = io.BytesIO(payload)
    digest = hashlib.sha256(payload).hexdigest()
    assert lab.api.staged_digest(stream, len(payload), digest) == digest
    assert stream.tell() == 0
    with pytest.raises(ValueError, match="changed while reading"):
        lab.api.staged_digest(stream, len(payload) + 1, digest)
    with pytest.raises(ValueError, match="NUL"):
        lab.api.staged_digest(io.BytesIO(payload + b"\x00"), len(payload) + 1, None)
    assert not lab.actions


def test_transfer(lab):
    s, b = lab.api, lab.bridge
    req = dict(op="send66", staged=IDENTITY, hash=DIGEST, confirmed=True)
    with pytest.raises(ValueError, match="Upload already"):
        run(b.run(req))
    lab.files.clear()
    uploaded = run(b.run(req))
    assert uploaded["verified"] and uploaded["filename"].startswith("Twist__mcp-")
    assert uploaded["sha256"] == DIGEST
    assert lab.files == {uploaded["filename"]: CODE}
    assert lab.actions == [("/server/files/upload", {})]
    assert run(b.run({"op": "list"})) == {"files": list(lab.files)}
    lab.upload_started = True
    assert not run(s.upload_print_file(IDENTITY))["verified"]
    lab.files[REMOTE] = b"bad\x00"
    with pytest.raises(ValueError, match="Unexpected"):
        run(s.v3b_fingerprint(REMOTE))
    with pytest.raises(ValueError, match="absent"):
        run(s.v3b_fingerprint("unknown.gcode"))


def approval(lab, action="start", direct=False, **opts):
    b = lab.bridge
    data = dict(filename=REMOTE, action=action, source="dashboard")
    reviewed = run(b.run(dict(data, op="review", **opts)))
    return dict(
        data,
        op="approve-start" if direct else "approve",
        token=reviewed["token"],
        sha256=reviewed["fingerprint"]["sha256"],
        startNow=direct,
        inspected=True,
        supervising=True,
    ), reviewed


@pytest.mark.parametrize("direct", [True, False])
def test_exact_once_start(lab, direct):
    b, s = lab.bridge, lab.api
    assert run(b.run(dict(op="plate")))["match"]
    req, seen = approval(lab, direct=direct)
    assert seen["slot"] == 1 and seen["nozzle"] == 0.4
    with pytest.raises(ValueError, match="Explicit"):
        run(b.run(dict(req, supervising=False)))
    result = run(b.run(req))
    if not direct:
        assert result["armed"] and not lab.actions
        result = run(s.start_print(REMOTE))
    assert result["accepted"] is True
    with pytest.raises(ValueError, match="consumed"):
        run(b.run(req))
    with pytest.raises(ValueError, match="No local approval"):
        run(s.start_print(REMOTE))
    assert lab.actions == [("/printer/print/start", {"filename": REMOTE})]


def test_approval_binding(lab):
    s, b = lab.api, lab.bridge
    req, _ = approval(lab)
    lab.files[REMOTE] = b"?" * len(CODE)
    with pytest.raises(ValueError, match="differs from staged"):
        run(b.run(req))
    lab.files[REMOTE] = CODE
    req, _ = approval(lab)
    run(b.run(req))
    grant = s.v3b_read_grant("start", REMOTE)
    with pytest.raises(ValueError, match="does not match"):
        s.v3b_read_grant("resume", REMOTE)
    with pytest.raises(ValueError, match="changed"):
        run(s.guarded_start67(REMOTE, "wrong"))
    s.v3b_store_grant(dict(grant, direct67=True))
    with pytest.raises(ValueError, match="reserved"):
        run(s.start_print(REMOTE))
    with pytest.raises(ValueError, match="already used"):
        s.v3b_consume_grant(grant)
    expired = dict(grant, expires=0)
    s.v3b_store_grant(expired)
    with pytest.raises(ValueError, match="expired"):
        s.v3b_consume_grant(expired)
    s.v3b_store_grant(expired)
    with pytest.raises(ValueError, match="expired"):
        run(s.start_print(REMOTE))
    s.v3b_store_grant(grant)
    lab.files[REMOTE] = b"!" * len(CODE)
    with pytest.raises(ValueError, match="differs from local"):
        run(s.start_print(REMOTE))
    lab.files[REMOTE] = CODE
    lab.camera = scene(True)
    with pytest.raises(ValueError, match="Lower camera"):
        run(s.start_print(REMOTE))
    assert not (s.V3B_DIR / "approval.json").exists()
    s.V3B_DIR.chmod(0o755)
    with pytest.raises(ValueError, match="permissions"):
        s.v3b_store_grant(grant)
    assert not lab.actions


def test_recalibration(lab):
    lab.camera = scene(True)
    b = lab.bridge
    with pytest.raises(ValueError, match="Lower"):
        approval(lab)
    req, r = approval(lab, direct=True, allowInspection=True)
    inspection = r["inspection74"]
    assert set(inspection) == {"image", "digest"}
    accepted = run(
        b.run(
            dict(
                req,
                replaceReference=True,
                imageDigest=inspection["digest"],
                removedDebris=True,
                checkedFile=True,
            )
        )
    )
    assert accepted["accepted"] is True
    assert lab.api.reference74()[0] == inspection["digest"]
    assert (lab.api.PLATE74 / "previous").read_text() == lab.api.V3C_SHA
    assert len(lab.actions) == 1


def test_pause_resume_cancel(lab):
    s, b = lab.api, lab.bridge
    with pytest.raises(ValueError, match="unpaused"):
        run(s.pause_print(REMOTE))
    with pytest.raises(ValueError, match="active or paused"):
        run(s.cancel_print(REMOTE))
    lab.mode("printing")
    with pytest.raises(ValueError, match="filename"):
        run(s.pause_print("other.gcode"))
    assert run(s.pause_print(REMOTE))["accepted"]
    lab.mode("paused")
    assert run(b.run(dict(op="paused")))["filename"] == REMOTE
    req, r = approval(lab, "resume")
    assert r["position"] == [5, len(CODE)]
    run(b.run(req))
    lab.server["warnings"] = ["blocked"]
    with pytest.raises(ValueError, match="warnings"):
        run(s.resume_print(REMOTE))
    lab.server["warnings"] = []
    lab.objects["virtual_sdcard"]["file_position"] = 6
    with pytest.raises(ValueError, match="position changed"):
        run(s.resume_print(REMOTE))
    lab.objects["virtual_sdcard"]["file_position"] = 5
    lab.files[REMOTE] = b"?" * len(CODE)
    with pytest.raises(ValueError, match="differs"):
        run(s.resume_print(REMOTE))
    lab.files[REMOTE] = CODE
    assert run(s.resume_print(REMOTE))["accepted"]
    lab.post_result = "unexpected"
    assert run(s.cancel_print(REMOTE))["accepted"] is None
    assert lab.actions == [(f"/printer/print/{op}", {}) for op in ("pause", "resume", "cancel")]


def test_cli_requires_local_confirmation(lab, monkeypatch):
    s = lab.api
    monkeypatch.setattr(sys, "argv", ["local", "approve", "start", REMOTE])
    monkeypatch.setattr(sys.stdin, "isatty", lambda: False)
    with pytest.raises(SystemExit):
        run(s.v3b_local_cli())
    monkeypatch.setattr(sys.stdin, "isatty", lambda: True)
    monkeypatch.setattr("builtins.input", lambda prompt: "skip")
    run(s.v3b_local_cli())
    assert not (s.V3B_DIR / "approval.json").exists()
    monkeypatch.setattr("builtins.input", lambda prompt: "ARM START")
    run(s.v3b_local_cli())
    assert s.v3b_read_grant("start", REMOTE)["fingerprint"]["sha256"] == DIGEST
    monkeypatch.setattr(sys, "argv", ["local", "revoke"])
    run(s.v3b_local_cli())
    assert not (s.V3B_DIR / "approval.json").exists()
    lab.mode("paused")
    monkeypatch.setattr(sys, "argv", ["local", "approve", "resume", REMOTE, "--sha256", "bad"])
    with pytest.raises(ValueError, match="checksum"):
        run(s.v3b_local_cli())
    monkeypatch.setattr(sys, "argv", ["local", "approve", "resume", REMOTE])
    monkeypatch.setattr("builtins.input", lambda prompt: "ARM RESUME")
    run(s.v3b_local_cli())
    assert s.v3b_read_grant("resume", REMOTE)["position"] == [5, len(CODE)]
    assert not lab.actions


def test_box_loaded_and_wood_identity(lab):
    s = lab.api
    with pytest.raises(ValueError, match="no longer loaded"):
        run(s.check_box_profile80(1, 0, 7, 2, loaded=True))
    box = lab.objects["box_extras"]
    box["box_button_state"] = 1
    with pytest.raises(ValueError, match="finish"):
        run(s.v42_check(REMOTE))
    box["box_button_state"] = 0
    lab.variables["slot0"] = 2
    with pytest.raises(ValueError, match="disagree"):
        run(s.v42_check(REMOTE))
    box.update(loaded_slot="slot0", last_load_slot="slot0", b_endstop_state=0)
    run(s.check_box_profile80(1, 0, 7, 2, loaded=True))
    lab.variables.update(filament_slot0=6, color_slot0=21)
    with pytest.raises(ValueError, match="mismatch"):
        run(s.v42_check(REMOTE))
    with pytest.raises(ValueError, match="Live Box"):
        run(s.check_box_profile80(1, 0, 6, 21))
    live = lab.box["filament_info"][0]
    live.update(filament_id="QFA16", color_rgb_str=["#6E3812"], info_from_rfid=0)
    run(s.check_box_profile80(1, 0, 6, 21))
    live["min_temp"] = 205
    with pytest.raises(ValueError, match="195 C"):
        run(s.check_box_profile80(1, 0, 6, 21))
    lab.box["filament_info"].clear()
    with pytest.raises(ValueError, match="Walnut"):
        run(s.check_box_profile80(1, 0, 6, 21))


def test_start_checks_fail_safe(lab):
    s = lab.api
    for name, reason in [
        ("unregistered.gcode", "uniquely"),
        ("bad__mcp-test.gcode", "labelled"),
        (REMOTE.replace("-c2-", "-c95-"), "identifier"),
    ]:
        with pytest.raises(ValueError, match=reason):
            run(s.v3b_start_checks(name))
    lab.metadata["slicer"] = "other"
    with pytest.raises(ValueError, match="QIDI Studio"):
        run(s.v3b_start_checks(REMOTE))
    lab.metadata.update(slicer="", size=999)
    assert len(run(s.validate_print_file(REMOTE))["cautions"]) == 2
    with pytest.raises(ValueError, match="incomplete"):
        run(s.v3b_start_checks(REMOTE))
    lab.mode("printing")
    with pytest.raises(ValueError, match="preflight"):
        run(s.v3b_start_checks(REMOTE))
    assert not lab.actions


@pytest.mark.parametrize(
    ("before", "after"),
    [
        (b"205,205", b"205,215"),
        (b"T1\n", b"T3\n"),
        (b"F=0", b"F=1"),
        (b"T1\n", b""),
        (b"EXTRUDER=0", b"EXTRUDER=2"),
        (b"PLA;PLA", b"PLA;PETG"),
    ],
)
def test_reject_changed_manifest(before, after):
    with pytest.raises(ValueError):
        guard89.check_code(MULTI.replace(before, after), TOOLS)


def test_multicolor_registration(lab):
    s, b = lab.api, lab.bridge
    (tracking.STAGE / IDENTITY).unlink()
    file = tracking.publish(IDENTITY, MULTI, "Twist", [], tools89=TOOLS)
    assert tracking.lookup(file.name) == IDENTITY
    assert tracking.details(file.name)["tools89"] == TOOLS
    assert tracking.lookup(".cache/" + REMOTE) == IDENTITY
    assert tracking.info(REMOTE)["slot"] == 1
    assert tracking.details("unknown.gcode") is None
    lab.files.clear()
    lab.metadata["size"] = len(MULTI)
    lab.variables["slot0"] = 2
    lab.objects["box_extras"].update(loaded_slot="slot0", last_load_slot="slot0", b_endstop_state=0)
    sha = hashlib.sha256(MULTI).hexdigest()
    result = run(
        b.run(dict(op="send66", staged=file.name, confirmed=True, tools89=TOOLS, hash=sha))
    )
    assert lab.files == {file.name: MULTI}
    assert run(b.review(file.name, "start"))["tools89"] == TOOLS
    assert run(s.check_print_readiness(file.name))["verified_tools"] == TOOLS
    with pytest.raises(ValueError, match="already exists"):
        run(s.upload_print_file(file.name))
    lab.variables["color_slot0"] = 11
    bad = run(s.check_print_readiness(file.name))
    assert not bad["software_preflight_passed"] and bad["file_review"]["cautions"]
    assert result["verified"] and len(lab.actions) == 1
    with pytest.raises(ValueError, match="metadata mismatch"):
        tracking.confirm(file.name, DIGEST)
    row = tracking.record(file.name)
    for patch in [
        dict(filename="other"),
        dict(identity=IDENTITY.replace("s1", "s2")),
        dict(sha256=DIGEST),
    ]:
        tracking.INDEX.write_text(json.dumps({file.name: dict(row, **patch)}))
        with pytest.raises(ValueError):
            tracking.record(file.name)
        assert tracking.info(file.name) is None
    tracking.INDEX.write_text("{}")
    with pytest.raises(ValueError, match="Missing"):
        tracking.record(file.name)


def test_tracking_collisions(lab):
    (tracking.STAGE / IDENTITY).unlink()
    f = tracking.publish(IDENTITY, CODE, "mcp-A.stl", ["PRINT-MCP-A.gcode"])
    assert f.name == "Print-mcp-A-2.gcode"
    with pytest.raises(ValueError, match="Already staged"):
        tracking.publish(IDENTITY, CODE, "second", [])
    with pytest.raises(ValueError, match="slot metadata"):
        tracking.publish("bad", CODE, "", [])
    name = tracking.publish(IDENTITY.replace(JOB, "b" * 32), CODE, "MC89-Other", []).name
    assert name == "Print-MC89-Other.gcode"
    tracking.INDEX.unlink()
    tracking.INDEX.symlink_to(f)
    with pytest.raises(ValueError, match="index"):
        tracking.index()


@pytest.fixture
def client(lab, tmp_path, monkeypatch):
    app = Flask(__name__)
    app.testing = True
    guard = threading.Lock()
    folder = tmp_path / "jobs" / JOB
    (folder / "presets").mkdir(parents=True)
    (folder / "presets/process.json").write_text(json.dumps(dict(wall_loops=4)))
    (folder / "input.stl").write_bytes(b"model")
    (folder / "output.gcode").write_bytes(CODE)
    (folder / "report.json").write_text("{}")
    spools = [dict(t, net_g=100) for t in TOOLS]
    row = dict(id=JOB, name="Twist", hash=DIGEST, spool=spools[0], grams=5, bytes=len(CODE), at=10)
    state = (None, lab.objects, {1: dict(configured=True, assigned_T0=True)})

    def job(jid):
        if jid != JOB:
            raise ValueError("Unknown job")
        return folder

    review.install(app, tmp_path, job, lambda path: row.copy(), guard)
    app.add_url_rule("/api/jobs", view_func=app.view_functions["history"])
    control69.install(app)
    local.install(app)
    lab.guard, lab.row, lab.state, lab.folder, lab.spools = guard, row, state, folder, spools
    lab.history = []

    def get(path, *args):
        if path.startswith("/server/history"):
            return json.dumps(dict(result=dict(jobs=lab.history)))
        if path == "/server/files/list?root=gcodes":
            return json.dumps(
                dict(result=[dict(path=k, size=len(v)) for k, v in lab.files.items()])
            )
        raise AssertionError(path)

    lab.files.clear()
    monkeypatch.setattr(review.box, "get", get)
    monkeypatch.setattr(review.box, "profile", lambda n: spools[n - 1])
    monkeypatch.setattr(
        review.box, "ids", lambda t: {k: t[k] for k in ("vendor", "filament", "color")}
    )
    monkeypatch.setattr(review.box, "read", lambda: state)
    monkeypatch.setattr(review.box, "plan", lambda *args: [])
    monkeypatch.setattr(review.box, "verify_slot", lambda *args: None)
    monkeypatch.setattr(local, "call", lambda data: run(lab.bridge.run(data)))
    monkeypatch.setattr(control69, "D", tmp_path)
    return app.test_client()


def post(client, path, data):
    return client.post(
        "/api/" + path,
        base_url=studio_config.ORIGIN,
        json=data,
        headers={"Origin": studio_config.ORIGIN, "X-Session": "test"},
    )


def test_retained_models_and_remote_history(lab, client, monkeypatch):
    base = "/api/"

    def get(path):
        return client.get(base + path)

    file = tracking.STAGE / IDENTITY
    assert get("jobs").json[0]["staged"]
    assert get("review-job/" + JOB).json["job"]["settings"]["walls"] == 4
    assert get("staged/latest").json["job"]["id"] == JOB
    assert get("toolpath66/" + review.tag(file)).data == CODE
    assert get("toolpath66/j" + JOB).data == CODE
    assert get("toolpath66/nonsense").status_code == 404
    lab.files["Spare.gcode"] = CODE
    lab.history = [
        dict(filename=".cache/" + REMOTE, job_id="A", metadata={"size": len(CODE)}, status="done"),
        dict(filename="Spare.gcode", job_id="B", metadata={"size": len(CODE)}, status="done"),
        dict(filename="gone.gcode", job_id="C", status="failed"),
    ]
    retained, remote, gone = get("past66").json
    assert retained["name"] == "Twist" and remote["raw"] == "rB" and gone["unavailable"]
    download = Mock(side_effect=[io.BytesIO(CODE), io.BytesIO(b"short")])
    monkeypatch.setattr(review.box.client, "open", download)
    assert get("toolpath66/rB").data == CODE
    assert get("toolpath66/rB").status_code == 409
    assert get("toolpath66/rC").status_code == 404
    (lab.folder / "input.stl").unlink()
    assert get("jobs").json[0]["raw"] == "j" + JOB
    assert get("staged/latest").json["job"]["raw"] == review.tag(file)
    file.write_bytes(b"changed")
    assert not get("staged/" + JOB).json["staged"]
    assert len(get("jobs").json) == 2
    (lab.folder / "output.gcode").write_bytes(b"\x00")
    assert get("toolpath66/j" + JOB).status_code == 404
    file.unlink()
    assert get("staged/latest").json["job"] is None


def test_single_review_blockers(lab, client, monkeypatch):
    def reason():
        return client.get("/api/staged-review").json["rows"][0]["blocked"]

    assert reason() == ""
    lab.row["grams"] = 500
    assert "weight" in reason()
    lab.row["grams"] = 2
    lab.state[2][1]["assigned_T0"] = False
    assert "map T0" in reason()
    lab.state[2][1]["configured"] = False
    assert "feeder" in reason()
    monkeypatch.setattr(review.box, "read", Mock(side_effect=OSError))
    assert "unavailable" in reason()
    (lab.folder / "output.gcode").write_bytes(b"changed")
    assert "changed" in reason()
    dest = lab.folder / "receipt66.json"
    dest.write_text('{"pending":true}')
    assert "pending" in reason()
    dest.write_text('{"filename":"stored.gcode"}')
    assert client.get("/api/staged-review").json["rows"] == []


@pytest.mark.parametrize("kind", ["upload", "map-tools"])
def test_post_boundaries(lab, client, kind):
    path = f"staged/{JOB}/{kind}"
    assert client.post("/api/" + path, json={}).status_code == 403
    for data in [{}, ["invalid"], dict(payload="x" * 1300)]:
        assert post(client, path, data).status_code == 400
    data = dict(confirmed=True, confirmMapping=True, hash="wrong")
    with lab.guard:
        assert post(client, path, data).status_code == 409
    assert post(client, path, data).status_code == 409
    assert not lab.actions


@pytest.mark.parametrize("uncertain", [True, False])
def test_upload_with_receipt(lab, client, monkeypatch, uncertain):
    import previews91

    path = f"staged/{JOB}/upload"

    def upload():
        return post(client, path, dict(confirmed=True, hash=DIGEST))

    assert upload().status_code == 409
    monkeypatch.setattr(previews91, "extract", lambda data: {96: b"thumb", 272: b"thumb"})
    lab.row["grams"] = 500
    assert upload().status_code == 409
    lab.row["grams"] = 2
    lab.mode("printing")
    assert upload().status_code == 409
    lab.mode("standby")
    assert not lab.actions
    lab.upload_started = uncertain
    if uncertain:
        monkeypatch.setattr(local, "call", lambda data: dict(verified=False))
    outcome = upload()
    assert outcome.status_code == (409 if uncertain else 200)
    saved = client.get("/api/staged/" + JOB).json["receipt"]
    if uncertain:
        assert saved["pending"]
    else:
        assert saved["verified"] and saved["sha256"] == DIGEST
    assert upload().status_code == 409
    assert len(lab.actions) == int(not uncertain)


def test_tool_remapping_and_multicolor_send(lab, client, monkeypatch):
    import previews91

    path = f"staged/{JOB}/"
    (tracking.STAGE / IDENTITY).unlink()
    p = lab.folder
    multi = dict(tools=lab.spools, grams=[5, 6], project=DIGEST)
    sha = hashlib.sha256(MULTI).hexdigest()
    lab.row.update(multi=multi, hash=sha, name="Twist.3mf")
    (p / "workspace-stage.json").write_text(json.dumps(dict(hash=sha, at=100)))
    (p / "project.3mf").write_bytes(CODE)
    (p / "output.gcode").write_bytes(MULTI)
    monkeypatch.setattr(previews91, "attach", lambda folder, raw: raw)
    assert client.get("/api/staged/latest").json["job"]["stageAt"] == 100
    lab.variables["value_t0"] = "slot3"
    observed = client.get("/api/staged-review").json["rows"][0]
    assert observed["canMap"] and "mapping required" in observed["blocked"]
    calls = []
    original = review.box.get

    def remap(route, data=None):
        if route == "/printer/gcode/script":
            calls.append(parse_qs(data.decode())["script"])
            lab.variables["value_t0"] = "slot0"
            return json.dumps(dict(result="ok"))
        if route.startswith("/printer/objects/query?"):
            key = unquote(route.split("?")[1])
            return json.dumps(dict(result=dict(status={key: lab.objects[key]})))
        return original(route)

    monkeypatch.setattr(review.box, "get", remap)
    payload = dict(confirmMapping=True, hash=sha, observed=[])
    assert post(client, path + "map-tools", payload).status_code == 409
    assert not calls
    payload["observed"] = observed["observed"]
    assert post(client, path + "map-tools", payload).json["verified"]
    assert calls == [["SAVE_VARIABLE VARIABLE=value_t0 VALUE=\"'slot0'\""]]
    lab.variables["slot0"] = 2
    lab.objects["box_extras"].update(loaded_slot="slot0", last_load_slot="slot0", b_endstop_state=0)
    assert post(client, path + "map-tools", dict(payload, observed=["slot0", "slot1"])).json[
        "verified"
    ]
    assert len(calls) == 1
    data = dict(hash=sha, confirmed=True)
    multi["grams"][1] = 200
    assert post(client, path + "upload", data).status_code == 409
    multi["grams"][1] = 6
    (p / "project.3mf").write_bytes(b"changed")
    assert post(client, path + "upload", data).status_code == 409
    (p / "project.3mf").write_bytes(CODE)
    result = post(client, path + "upload", data).json
    assert result["verified"] and result["tools89"] == TOOLS
    assert result["source_sha256"] == sha
    assert b"estimated printing time (normal mode) = 2m 12s" in lab.files[result["filename"]]
    assert json.loads((p / "receipt66.json").read_text()) == result
    assert client.get("/api/staged-review").json["rows"] == []
    assert len(client.get("/api/jobs").json) == 1
    assert post(client, path + "upload", data).status_code == 409
    assert lab.actions == [("/server/files/upload", {})]


def test_missing_telemetry_and_invalid_tools(lab):
    with pytest.raises(ValueError, match="Incomplete"):
        guard89.mapping(TOOLS, {})
    for changed in [dict(slot=1), dict(tool=3), dict(nozzle=300), dict(slot=True)]:
        with pytest.raises(ValueError):
            guard89.schema([TOOLS[0], dict(TOOLS[1], **changed)])
    with pytest.raises(ValueError, match="unavailable"):
        lab.variables["slot0"] = 0
        guard89.mapping(TOOLS, lab.objects)
    with pytest.raises(ValueError, match="mapping required"):
        lab.variables.update(slot0=1, value_t0="slot2")
        guard89.mapping(TOOLS, lab.objects)


def test_approval_http(lab, client):
    lab.files[REMOTE] = CODE
    assert client.post("/api/approval/list", json={}).status_code == 403
    assert post(client, "approval/unknown", {}).status_code == 400
    for bad in [[], dict(source="codex"), dict(op="approve"), dict(data="z" * 2100)]:
        assert post(client, "approval/list", bad).status_code == 400
    assert post(client, "approval/list", {}).json == dict(files=[REMOTE])
    req = dict(action="start", filename=REMOTE)
    lab.history = [dict(filename=REMOTE)]
    assert post(client, "approval/review", req).status_code == 409
    lab.history = []
    reviewed = post(client, "approval/review", req).json
    assert reviewed["fingerprint"]["sha256"] == DIGEST
    assert not lab.actions


def test_local_json_transport(monkeypatch):
    result = Mock(returncode=0, stdout='{"files":[]}')
    command = Mock(return_value=result)
    monkeypatch.setattr(local.subprocess, "run", command)
    payload = dict(op="list", filename="A name with spaces")
    assert local.call(payload) == dict(files=[])
    assert command.call_args.args[0] == [
        "docker",
        "exec",
        "-i",
        "qidi-mcp",
        "python",
        "/app/bridge.py",
    ]
    assert json.loads(command.call_args.kwargs["input"]) == payload
    assert command.call_args.kwargs["timeout"] == 100
    result.returncode = 1
    with pytest.raises(ValueError, match="unavailable"):
        local.call(dict(op="send66"))
    assert command.call_args.kwargs["timeout"] == 310


@pytest.mark.parametrize(
    ("action", "outcome"),
    [
        ("pause", "ok"),
        ("cancel", "ok"),
        ("pause", "rejected"),
        ("cancel", "stuck"),
        ("cancel", "stale"),
        ("pause", "restarted"),
        ("pause", "rewound"),
        ("cancel", "slow"),
    ],
)
def test_control_exact_run(lab, client, monkeypatch, action, outcome):
    v = control69.v
    lab.mode("printing")
    current = dict(status="in_progress", job_id="1", filename=REMOTE, start_time=1)
    monkeypatch.setattr(v, "get", lambda path: dict(jobs=[current]))
    token = control69.identity(lab.objects)
    snap = dict(
        online=True, mode="printing", name=REMOTE, position=5, checked=time.time(), controlId=token
    )
    monkeypatch.setattr(v, "snapshot", lambda: snap)
    monkeypatch.setattr(v, "current", lambda: dict(status=lab.objects))
    timer = Mock()
    timer.time.return_value = snap["checked"]
    timer.monotonic.side_effect = [0, 11 if outcome == "slow" else 1]
    monkeypatch.setattr(control69, "time", timer)

    def send(req, timeout):
        assert timeout == 16 and req.method == "POST"
        lab.actions.append(req.full_url)
        if outcome == "ok":
            lab.mode("paused" if action == "pause" else "cancelled")
        return io.BytesIO(
            json.dumps(dict(result="bad" if outcome == "rejected" else "ok")).encode()
        )

    monkeypatch.setattr(control69.urllib.request, "build_opener", lambda *args: Mock(open=send))
    if outcome == "restarted":
        current["job_id"] = "2"
    if outcome == "rewound":
        snap["position"] = 6
    if outcome == "stale":
        snap["checked"] -= 40
    data = dict(action=action, mode="printing", controlId=token, confirmed=True)
    response = post(client, "print-control", data)
    if outcome in ("stale", "restarted", "rewound", "slow"):
        assert response.status_code == 409
        assert not lab.actions
    else:
        assert response.status_code == (200 if outcome == "ok" else 503)
        assert post(client, "print-control", data).status_code == 409
        assert lab.actions == [v.PRINTER + "/printer/print/" + action]


def test_invalid_control(lab, client):
    assert client.post("/api/print-control", json={}).status_code == 403
    for data in [dict(confirmed=False), [], dict(reason="x" * 600)]:
        assert post(client, "print-control", data).status_code == 400
    for action, mode in [("start", "printing"), ("pause", "paused"), ("cancel", "absent")]:
        assert not control69.apply(action, "x", mode)
    assert not lab.actions


@pytest.mark.parametrize("inspect", [False, True])
def test_concurrent_local_approval_consumes_review_without_arming(lab, inspect):
    if inspect:
        lab.camera = scene(True)
    req, reviewed = approval(lab, direct=True, allowInspection=inspect)
    if inspect:
        req.update(
            replaceReference=True,
            imageDigest=reviewed["inspection74"]["digest"],
            removedDebris=True,
            checkedFile=True,
        )
    with (lab.api.V3B_DIR / "dashboard-start.lock").open("a") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX)
        with pytest.raises(ValueError, match="in progress"):
            run(lab.bridge.run(req))
    with pytest.raises(ValueError, match="consumed"):
        run(lab.bridge.run(req))
    assert not (lab.api.V3B_DIR / "approval.json").exists()
    assert not (lab.api.PLATE74 / "current").exists()
    assert lab.actions == []


def test_changed_file_between_review_and_transfer(lab, monkeypatch):
    s = lab.api
    original = lab.request

    def changed(request):
        response = original(request)
        if request.url.path.startswith("/server/files/gcodes/"):
            # A second client replaces the file while the first download is in flight.
            lab.files[REMOTE] += b"; new revision"
        return response

    monkeypatch.setattr(lab, "request", changed)
    with pytest.raises(ValueError, match="changed during verification"):
        run(s.v3b_fingerprint(REMOTE))
    assert not lab.actions


def test_accepted_command_not_retried_when_telemetry_goes_offline(lab, monkeypatch):
    original = lab.request

    def disconnected(req):
        response = original(req)
        if req.method == "POST":
            lab.server["klippy_connected"] = False
        return response

    monkeypatch.setattr(lab, "request", disconnected)
    lab.mode("printing")
    result = run(lab.api.pause_print(REMOTE))
    assert result["accepted"] and result["observed_job"] is None
    assert lab.actions == [("/printer/print/pause", {})]


def test_unsafe_calibration_inputs(lab):
    s = lab.api
    for dims, message in [((800, 600), "resolution"), ((640, 480), "contrast")]:
        buf = io.BytesIO()
        Image.new("RGB", dims, "white").save(buf, "PNG")
        with pytest.raises(ValueError, match=message):
            s.v3c_decode(buf.getvalue())
    assert not lab.actions

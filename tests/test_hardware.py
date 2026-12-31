import json

import pytest
import hardware as hw


def pack(root):
    folder = hw.folder(root, "fixture")
    folder.mkdir(parents=True)
    for key, data in {
        "approved": dict(
            schema=1, feed_verified=True, nozzle=0.6, diameter=2.85, plate="High Temp Plate"
        ),
        "machine": dict(nozzle_diameter=["0.6"]),
        "process": dict(layer_height="0.2", curr_bed_type="High Temp Plate"),
        "filament": dict(
            filament_diameter=["2.85"], hot_plate_temp=["55"], hot_plate_temp_initial_layer=["60"]
        ),
    }.items():
        (folder / (key + ".json")).write_text(json.dumps(data))
    return folder


def test_isolated_printers(tmp_path):
    a, b = tmp_path / "a", tmp_path / "b"
    hw.state(a).parent.mkdir(parents=True)
    folder = pack(a)
    first = hw.store(a)
    assert first["revision"] == 1
    item = first["options"][1]
    update = dict(profile="fixture", revision=1, digest=item["digest"])
    assert hw.store(a, update)["revision"] == 2
    assert hw.current(a) == dict(item, revision=2)
    assert hw.current(b)["profile"] == hw.STOCK
    assert hw.preview(a) == hw.current(a)
    with pytest.raises(RuntimeError):
        hw.store(a, update)
    for bad in ({}, dict(update, profile="other"), dict(update, digest="unknown")):
        with pytest.raises(ValueError):
            hw.store(a, bad)
    (folder / "process.json").write_text("{}")
    with pytest.raises(ValueError):
        hw.current(a)
    assert len(hw.store(a)["options"]) == 1
    assert hw.preview(a) is None
    hw.state(a).write_text('{"schema":3}')
    with pytest.raises(ValueError):
        hw.store(a)


def test_incompatible(tmp_path):
    folder = pack(tmp_path)
    item = hw.spec(folder)
    docs = {k: hw.load(folder / (k + ".json")) for k in hw.FILES}
    for bad in (dict(item, nozzle=0.4), dict(item, diameter=1.75), dict(item, plate=hw.PEI)):
        with pytest.raises(ValueError):
            hw.validate_presets(docs, bad)
    for bad in (dict(item, nozzle=-1), dict(item, plate="unknown"), dict(item, diameter=True)):
        (folder / "approved.json").write_text(json.dumps(dict(bad, schema=1, feed_verified=True)))
        assert len(hw.catalog(tmp_path)) == 1


def test_hardware_route(tmp_path):
    import threading
    from flask import Flask

    app = Flask(__name__)
    hw.install(app, lambda: tmp_path, threading.Lock())
    hw.state(tmp_path).parent.mkdir(parents=True)
    pack(tmp_path)
    c = app.test_client()
    url = "/api/hardware"
    data = c.get(url).json
    item = data["options"][1]
    request = dict(profile=item["profile"], revision=1, digest=item["digest"])
    assert c.post(url, json=request).status_code == 200
    assert c.post(url, json=request).status_code == 409
    assert c.post(url, json=dict(request, extra=1)).status_code == 400
    assert c.post(url, json=dict(request, revision=2)).json["revision"] == 2


def test_vendor_plates(tmp_path):
    profiles = tmp_path / "profiles"
    profiles.mkdir()
    for key, data in dict(
        machine=dict(nozzle_diameter=["0.4"], supported_bed_types=["High Temp Plate"]),
        process=dict(layer_height="0.16"),
        filament=dict(
            filament_diameter=["1.75"], hot_plate_temp=["55"], hot_plate_temp_initial_layer=["55"]
        ),
    ).items():
        (profiles / (key + ".json")).write_text(json.dumps(data))
    assert hw.catalog(tmp_path)["vendor-hot"]["plate"] == "High Temp Plate"
    assert hw.folder(tmp_path, "vendor-hot") == profiles


def choose(root):
    directory = pack(root)
    hw.state(root).parent.mkdir(parents=True)
    item = hw.catalog(root)["fixture"]
    hw.store(root, dict(revision=1, profile="fixture", digest=item["digest"]))
    spool = dict(
        slot=1,
        box_vendor="QIDI",
        box_material="PLA Basic",
        brand="QIDI",
        product="PLA",
        plate=item["plate"],
        diameter_mm=item["diameter"],
        nozzle=205,
        nozzle_range=[190, 215],
        bed=55,
        rgb="#112233",
    )
    base = hw.base_path(root, item, spool)
    base.parent.mkdir()
    base.write_text(
        json.dumps(
            dict(
                filament_diameter=["2.85"],
                hot_plate_temp=["55"],
                hot_plate_temp_initial_layer=["55"],
            )
        )
    )
    return directory, spool


def test_material_and_replay(tmp_path):
    import box42

    directory, spool = choose(tmp_path)
    job = tmp_path / "job"
    job.mkdir()
    target = box42.prepare(tmp_path, job, spool)
    snapshot = hw.load(job / "hardware.json")
    assert hw.load(target / "filament.json")["filament_diameter"] == ["2.85"]
    assert hw.load(target / "filament.json")["hot_plate_temp"] == ["55"]
    assert hw.load(target / "machine.json")["nozzle_diameter"] == ["0.6"]
    assert hw.load(target / "process.json")["curr_bed_type"] == "High Temp Plate"
    (job / "report.json").write_text(json.dumps(dict(spool=spool, hardware=snapshot)))
    hw.require_match(tmp_path, job)
    with pytest.raises(ValueError):
        hw.check_spools(snapshot, [dict(spool, diameter_mm=1.75)])
    with pytest.raises(ValueError):
        hw.material(tmp_path, snapshot, dict(spool, bed=60))
    (directory / "bases/QIDI-PLA.json").write_text("{}")
    with pytest.raises(ValueError):
        hw.require_match(tmp_path, job)
    with pytest.raises(ValueError):
        hw.material(tmp_path, snapshot, dict(spool, box_vendor="Generic"))


def test_template_and_output(tmp_path):
    directory, spool = choose(tmp_path)
    item = hw.current(tmp_path)
    assert hw.multipart_template(item, tmp_path, None) == directory / "multi88.3mf"
    data = dict(
        filament_diameter=["2.85"] * 2,
        nozzle_diameter=["0.6"],
        layer_height="0.08",
        hot_plate_temp=["55"] * 2,
        hot_plate_temp_initial_layer=["55"] * 2,
    )
    spools = [spool, dict(spool, slot=2)]
    hw.configure_multipart(data, item, spools)
    assert data["curr_bed_type"] == "High Temp Plate"
    for field in ("nozzle_diameter", "hot_plate_temp", "filament_diameter"):
        with pytest.raises(ValueError):
            hw.configure_multipart(dict(data, **{field: ["0.4"]}), item, spools)
    output = dict(curr_bed_type=item["plate"], filament_diameter="2.85,2.85")
    hw.verify_output(output, item, 2)
    for change in (dict(curr_bed_type=hw.PEI), dict(filament_diameter="1.75,1.75")):
        with pytest.raises(ValueError):
            hw.verify_output(output | change, item, 2)
    with pytest.raises(ValueError):
        hw.configure_multipart({}, hw.DEFAULT, spools)


def test_legacy_replay(tmp_path):
    job = tmp_path / "old"
    job.mkdir()
    (job / "report.json").write_text("{}")
    hw.require_match(tmp_path, job)
    choose(tmp_path)
    with pytest.raises(ValueError):
        hw.require_match(tmp_path, job)
    with pytest.raises(ValueError):
        hw.file_digest(job / "missing")


def test_hardware_changes_require_exclusive_access(tmp_path):
    _, spool = choose(tmp_path)
    slot = tmp_path / "slots/1.json"
    slot.parent.mkdir()
    baseline = json.dumps(spool)
    slot.write_text(baseline)
    stock = hw.catalog(tmp_path)[hw.STOCK]
    request = dict(revision=2, profile=hw.STOCK, digest=stock["digest"])
    with hw.lock(tmp_path), hw.lock(tmp_path):
        with pytest.raises(BlockingIOError):
            hw.store(tmp_path, request)
        assert hw.current(tmp_path)["profile"] == "fixture"
    hw.store(tmp_path, request)
    assert slot.read_text() == baseline
    with pytest.raises(ValueError):
        hw.check_spools(hw.current(tmp_path), [json.loads(slot.read_text())])


def test_conflicting_session(tmp_path):
    from flask import Flask
    from werkzeug.exceptions import Conflict

    app = Flask(__name__)
    choose(tmp_path)
    with app.test_request_context(headers={"X-Hardware-Revision": "1"}), pytest.raises(Conflict):
        hw.require_revision(tmp_path)
    with app.test_request_context(headers={"X-Hardware-Revision": "2"}):
        hw.require_revision(tmp_path)


def test_cli_hardware_preview(tmp_path):
    import shutil
    import os
    from pathlib import Path
    import sys
    import subprocess
    from dashboard import identity

    script = tmp_path / "slice"
    shutil.copyfile(Path("slice"), script)
    target = identity.printer_id(tmp_path)

    def run(printer):
        return subprocess.run(
            [sys.executable, str(script), "--printer", printer, "--hardware"],
            cwd=tmp_path,
            env=dict(os.environ, PYTHONPATH=str(Path.cwd())),
            capture_output=True,
            text=True,
        )

    result = run(target)
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout) == dict(printer=target, hardware=hw.current(tmp_path))
    assert run("0" * 32).returncode != 0

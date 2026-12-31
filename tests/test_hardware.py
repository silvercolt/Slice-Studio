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
    with pytest.raises(RuntimeError):
        hw.store(a, update)
    for bad in ({}, dict(update, profile="other"), dict(update, digest="unknown")):
        with pytest.raises(ValueError):
            hw.store(a, bad)
    (folder / "process.json").write_text("{}")
    with pytest.raises(ValueError):
        hw.current(a)
    assert len(hw.store(a)["options"]) == 1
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

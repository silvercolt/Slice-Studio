import studio_config as config

"""Plus4 first Box. Restricted metadata sync and T0 selection."""
import configparser
import hardware
import json
import re
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
BASE = config.PRINTER


class Direct(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


client = urllib.request.build_opener(urllib.request.ProxyHandler({}), Direct)


def get(path, data=None):
    with client.open(BASE + path, data=data, timeout=6) as r:
        return r.read(3000000)


def require(test, msg):
    if not test:
        raise ValueError(msg)


def loaded84(i, raw):
    target = "slot" + str(i)
    motor = "box_stepper " + target
    live = json.loads(get("/printer/objects/query?box_stepper%20" + target + "&box_extras"))[
        "result"
    ]["status"]
    for sample in (raw["box_extras"], live["box_extras"]):
        b = sample["boxes"][0]
        if (
            b.get("is_online") != 1
            or b.get("box_inserted_" + str(i)) != 1
            or sample.get("loaded_slot") != target
            or sample.get("last_load_slot") != target
            or sample.get("box_button_state") != 0
            or sample.get("b_endstop_state") != 0
            or live.get(motor, {}).get("runout_button") != 0
        ):
            return False
    return True


def read():
    cfg = configparser.ConfigParser(interpolation=None, strict=False)
    cfg.read_string(get("/server/files/config/officiall_filas_list.cfg").decode("utf-8-sig"))
    raw = json.loads(
        get(
            "/printer/objects/query?save_variables&box_extras&print_stats&virtual_sdcard&pause_resume&webhooks"
        )
    )["result"]["status"]
    v = raw["save_variables"]["variables"]
    box = raw["box_extras"]["boxes"][0]
    require(box["is_online"] == 1, "Box offline")
    slots = {}
    for i in range(4):
        ids = {k: int(v[k + "_slot" + str(i)]) for k in ("vendor", "filament", "color")}
        slots[i + 1] = dict(
            ids=ids,
            vendor=cfg.get("vendor_list", str(ids["vendor"]), fallback="unknown"),
            material=cfg.get("fila" + str(ids["filament"]), "filament", fallback="unknown"),
            color=cfg.get("colordict", str(ids["color"]), fallback="unknown"),
            assigned_T0=v.get("value_t0") == "slot" + str(i),
            configured=v.get("slot" + str(i)) == 1
            or (v.get("slot" + str(i)) == 2 and loaded84(i, raw)),
        )
    return cfg, raw, slots


# This small wood reel uses the printer's existing Generic PLA-Wood brown entry.
WALNUT = {
    "slot": 3,
    "brand": "OVV3D",
    "product": "Walnut PLA + Wood",
    "diameter_mm": 1.75,
    "net_g": 200,
    "nozzle_range": [185, 195],
    "bed_range": [60, 80],
    "speed_mm_s": [25, 100],
    "part_fan": True,
    "nozzle": 195,
    "bed": 60,
    "color_id": 21,
    "rgb": "#6E3812",
    "box_vendor": "Generic",
    "box_material": "PLA-Wood",
    "plate": "Textured PEI Plate",
    "density_assumed_g_cm3": 1.2,
}


def walnut(s):
    return bool(s) and s.get("box_material") == "PLA-Wood"


def validate(s, n, *, stored=False):
    if walnut(s):
        require(
            type(n) is int and 1 <= n <= 4 and s == dict(WALNUT, slot=n),
            "Check OVV3D Walnut label and preset",
        )
        return s
    require(type(n) is int and 1 <= n <= 4, "Select slot 1-4")
    require(
        s["slot"] == n
        and s["plate"] in hardware.PLATES
        and s["box_material"] in ("PLA Basic", "PETG Basic")
        and s["box_vendor"] in ("Generic", "QIDI")
        and type(s["diameter_mm"]) in (int, float)
        and 1 <= s["diameter_mm"] <= 3
        and (stored or hardware.matches_spool(hardware.current(ROOT), s)),
        "Unsupported preset",
    )
    for field in ("brand", "product"):
        require(re.fullmatch("[A-Za-z0-9][A-Za-z0-9 .+-]{0,55}", s[field]), "Invalid spool name")
    require(
        type(s["color_id"]) is int
        and 1 <= s["color_id"] <= 24
        and re.fullmatch("#[A-Fa-f0-9]{6}", s["rgb"]),
        "Unknown swatch",
    )
    require(
        s["box_vendor"] == ("QIDI" if s["brand"].casefold() == "qidi" else "Generic"),
        "Brand/vendor mismatch",
    )
    for field, lo, hi in (
        [("bed", 0, 65), ("nozzle", 190, 240)]
        if s["box_material"] == "PLA Basic"
        else [("bed", 60, 90), ("nozzle", 240, 270)]
    ):
        a, b = s[field + "_range"]
        require(
            all(type(t) is int for t in (a, b, s[field])) and lo <= a <= s[field] <= b <= hi,
            "Out-of-range " + field,
        )
    return s


def profile(n):
    paths = {1: "1.json", 2: "2.json", 3: "3.json", 4: "4.json"}
    require(type(n) is int and n in paths, "Invalid slot")
    f = ROOT / "slots" / paths[n]
    require(not f.is_symlink(), "Invalid profile file")
    return validate(json.loads(f.read_text()), n, stored=True)


def ids(s):
    if walnut(s):
        validate(s, s["slot"])
        return dict(vendor=0, filament=6, color=21)
    return {
        "vendor": int(s["box_vendor"] == "QIDI"),
        "filament": 7 if s["box_material"] == "PLA Basic" else 39,
        "color": s["color_id"],
    }


def plan(s, state):
    cfg, raw, slots = state
    n = s["slot"]
    require(
        cfg["vendor_list"][str(ids(s)["vendor"])] == s["box_vendor"]
        and cfg["fila" + str(ids(s)["filament"])]["filament"] == s["box_material"]
        and cfg["colordict"][str(s["color_id"])].upper() == s["rgb"].upper(),
        "Printer definitions changed",
    )
    require(slots[n]["configured"], "No spool configured")
    desired = ids(s)
    return {k: v for k, v in desired.items() if slots[n]["ids"][k] != v}


def verify_slot(s, remap=False):
    state = read()
    require(not plan(s, state), "Box differs from profile. Review --slots before --sync-box.")
    if remap and not state[2][s["slot"]]["assigned_T0"]:
        raw = state[1]
        require(
            raw["save_variables"]["variables"]["enable_box"] == 1
            and raw["print_stats"]["state"] in ("standby", "complete", "cancelled")
            and raw["virtual_sdcard"]["is_active"] is False
            and raw["pause_resume"]["is_paused"] is False
            and raw["webhooks"]["state"] == "ready",
            "Printer not idle or Box disabled",
        )
        i = s["slot"] - 1
        require(type(i) is int and 0 <= i < 4, "Invalid slot")
        command = f"""SAVE_VARIABLE VARIABLE=value_t0 VALUE="'slot{i}'" """
        reply = json.loads(
            get(
                "/printer/gcode/script",
                urllib.parse.urlencode({"script": command.strip()}).encode(),
            )
        )
        require(reply.get("result") == "ok", "Mapping uncertain. Read --slots before retrying.")
        state = read()
        require(not plan(s, state), "Spool changed during mapping")
    require(
        state[1]["save_variables"]["variables"]["enable_box"] == 1
        and state[2][s["slot"]]["assigned_T0"],
        "Verify Enable Box and map T0 to the selected slot in QIDI Studio before staging.",
    )


def sync(s):
    state = read()
    changes = plan(s, state)
    raw = state[1]
    if changes:
        require(
            raw["save_variables"]["variables"].get("slot" + str(s["slot"] - 1)) == 1,
            "Unload the active spool before changing its stored profile.",
        )
    if changes and walnut(s):
        raise ValueError(
            "Set Generic PLA-Wood and brown on the printer and check the physical reel before syncing."
        )
    if changes:
        require(
            raw["print_stats"]["state"] in ("standby", "complete", "cancelled")
            and raw["virtual_sdcard"]["is_active"] is False
            and raw["pause_resume"]["is_paused"] is False
            and raw["webhooks"]["state"] == "ready",
            "Printer not idle",
        )
        i = s["slot"] - 1
        commands = "\n".join(
            f"SAVE_VARIABLE VARIABLE={k}_slot{i} VALUE={v}" for k, v in changes.items()
        )
        reply = json.loads(
            get("/printer/gcode/script", urllib.parse.urlencode({"script": commands}).encode())
        )
        require(reply.get("result") == "ok", "Unexpected reply. Inspect dashboard before retrying.")
    current = read()
    require(not plan(s, current), "Box did not confirm all settings. Inspect dashboard.")
    print(
        json.dumps(dict(changed=changes, slot=s["slot"], dashboard=current[2][s["slot"]]), indent=2)
    )


def plastic(s):
    return "PLA" if walnut(s) else s["box_material"].split()[0]


def prepare(root, job, s):
    item = hardware.capture(root, job, [s] if s else [])
    source = hardware.folder(root, item["profile"])
    profiles = job / "presets"
    profiles.mkdir()
    for key in ("machine", "process", "filament"):
        d = hardware.load(source / f"{key}.json")
        if key == "process":
            d["curr_bed_type"] = item["plate"]
        if key == "filament" and s:
            d = hardware.material(root, item, s)
            name = s["brand"] + " " + s["product"] + f" @Qidi X-Plus 4 {item['nozzle']} nozzle"
            d.update(
                name=name,
                filament_settings_id=[name],
                filament_vendor=[s["brand"]],
                filament_diameter=[str(item["diameter"])],
                filament_colour=[s["rgb"]],
                nozzle_temperature_range_low=[str(s["nozzle_range"][0])],
                nozzle_temperature_range_high=[str(s["nozzle_range"][1])],
            )
            for suffix in ("", "_initial_layer"):
                d["nozzle_temperature" + suffix] = [str(s["nozzle"])]
                d[hardware.PLATES[item["plate"]] + suffix] = [str(s["bed"])]
        if walnut(s):
            validate(s, s["slot"])
            if key == "filament":
                d.update(
                    filament_density=["1.2"],
                    filament_max_volumetric_speed=["5"],
                    fan_min_speed=["100"],
                    fan_max_speed=["100"],
                    close_fan_the_first_x_layers=["0"],
                    full_fan_speed_layer=["1"],
                    slow_down_min_speed=["25"],
                    additional_cooling_fan_speed=["0"],
                )
            elif key == "process":
                for k, v in dict(
                    initial_layer_speed=25,
                    initial_layer_infill_speed=30,
                    outer_wall_speed=38,
                    inner_wall_speed=55,
                    small_perimeter_speed=30,
                    top_surface_speed=35,
                    gap_infill_speed=32,
                    internal_solid_infill_speed=55,
                    sparse_infill_speed=60,
                    support_speed=40,
                    support_interface_speed=35,
                    bridge_speed=25,
                    overhang_1_4_speed=30,
                    overhang_2_4_speed=25,
                    overhang_3_4_speed=25,
                    overhang_4_4_speed=25,
                    overhang_totally_speed=25,
                    slowdown_start_speed=60,
                    slowdown_end_speed=60,
                    default_acceleration=3000,
                    outer_wall_acceleration=1400,
                    inner_wall_acceleration=2400,
                ).items():
                    d[k] = [str(v)]
                d.update(wall_generator="arachne", sparse_infill_pattern="gyroid")
        (profiles / f"{key}.json").write_text(json.dumps(d, indent=2))
    return profiles

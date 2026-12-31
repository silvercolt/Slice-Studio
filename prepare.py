"""Resolve stock profiles from a locally supplied QIDI Studio AppImage."""

import json
from pathlib import Path

import hardware


def resolve(folder, name):
    docs = {
        d["name"]: d for f in folder.glob("*.json") if "name" in (d := json.loads(f.read_text()))
    }
    seen = set()
    result = {}
    while name:
        if name in seen:
            raise ValueError("Cyclic preset inheritance")
        seen.add(name)
        if name not in docs:
            raise ValueError(f"{name} missing from {folder}. Check the QIDI Studio build.")
        data = docs[name].copy()
        name = data.pop("inherits", None)
        result = data | result
    return result


def main():
    root = Path("build/squashfs-root/resources/profiles/X 4 Series")
    nozzle = hardware.DEFAULT["nozzle"]
    names = {
        "machine": f"X-Plus 4 {nozzle} nozzle",
        "process": "0.16mm Optimal @XPlus4",
        "filament": f"QIDI PLA Basic @Qidi X-Plus 4 {nozzle} nozzle",
    }
    for kind, name in names.items():
        data = resolve(root / kind, name)
        data[
            dict(
                machine="printer_settings_id",
                process="print_settings_id",
                filament="filament_settings_id",
            )[kind]
        ] = [name] if kind == "filament" else name
        Path(f"profiles/{kind}.json").write_text(json.dumps(data, indent=2))
    for vendor in ("QIDI", "Generic"):
        for plastic in ("PLA", "PETG"):
            name = f"{vendor} {plastic} {'Basic ' if vendor == 'QIDI' else ''}@Qidi X-Plus 4 {nozzle} nozzle"
            data = resolve(root / "filament", name)
            data["filament_settings_id"] = [""]
            Path(f"bases/{vendor}-{plastic}.json").write_text(json.dumps(data, indent=2))


if __name__ == "__main__":
    main()

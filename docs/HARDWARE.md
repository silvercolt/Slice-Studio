# Printer hardware

Use **Setup Wizard → Start and verify** or **Settings → Printer hardware** on the printer's dashboard. Match all three values to the installed hardware and save. The list combines compatible values so changing the nozzle cannot silently select an unsupported filament or plate. Selecting a profile changes slicing preferences only. It never changes the machine.

The existing Plus4 configuration defaults to a 0.4 mm nozzle, 1.75 mm filament and textured PEI. The selector discovers additional plate choices when installed machine presets explicitly advertise them in `supported_bed_types` and the filament preset supplies usable first and subsequent layer temperatures. A different feed path requires separate verification. Do not infer compatibility from the extrusion diameter alone.

Additional combinations require trusted installation presets. A pack under `profiles/hardware/<id>` contains resolved machine, process and filament JSON presets plus `approved.json` with schema 1, numeric nozzle and diameter in millimetres, the exact plate name and a verified feed path flag `feed_verified`. Pack IDs start with a lowercase letter and contain up to 40 lowercase letters, digits or hyphens. Reserve `plus4` and `vendor-` for the built-in choices. Presets are operator-trusted executable inputs. The dashboard never accepts uploaded presets or approval flags. Test fixtures do not establish physical support.

Each printer root keeps its selection in `dashboard/monitor/hardware.json`. A changed or missing selected pack requires review. Use the previous verified backup for recovery. Preserve profile files and the selection together. Never substitute a default when restoring a nonstandard configuration.

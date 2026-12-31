# Printer hardware

Use **Setup Wizard → Check materials and camera** on managed Core or **Settings → Printer hardware** on the printer's dashboard. Match all three values to the installed hardware and save. The list combines compatible values so changing the nozzle cannot silently select an unsupported filament or plate. Selecting a profile changes slicing preferences only. It never changes the machine.

The existing Plus4 configuration defaults to a 0.4 mm nozzle, 1.75 mm filament and textured PEI. The selector discovers additional plate choices when installed machine presets explicitly advertise them in `supported_bed_types` and the filament preset supplies usable first and subsequent layer temperatures. A different feed path requires separate verification. Do not infer compatibility from the extrusion diameter alone.

Additional combinations require trusted installation presets. A pack under `profiles/hardware/<id>` contains resolved machine, process and filament JSON presets plus `approved.json` with schema 1, numeric nozzle and diameter in millimetres, the exact plate name and a verified feed path flag `feed_verified`. Pack IDs start with a lowercase letter and contain up to 40 lowercase letters, digits or hyphens. Reserve `plus4` and `vendor-` for the built-in choices. Presets are operator-trusted executable inputs. The dashboard never accepts uploaded presets or approval flags. Test fixtures do not establish physical support.

Each printer root keeps its selection in `dashboard/monitor/hardware.json`. A changed or missing selected pack requires review. Use the previous verified backup for recovery. Preserve profile files and the selection together. Never substitute a default when restoring a nonstandard configuration.

## Slicing and replay

After changing hardware, confirm the physical spool and use Filaments to save a matching diameter, plate and temperature for each assigned slot. The material profile must match the selected plate's approved first and subsequent layer temperatures. Existing jobs retain the original hardware. The Workspace preview and Jobs show the effective choice. A CLI slice returns a hardware object for use in a chat preview. Staging, reprinting and upload compare saved evidence against the current selection and preset hashes. A mismatch requires a new slice and human review.

| Path | Compatibility requirement |
| --- | --- |
| STL with a Box slot | The selected pack must include a resolved material base under `bases` using the corresponding QIDI or Generic PLA or PETG filename. Unsupported materials are blocked. The Walnut preset is restricted to stock hardware. |
| Multipart 3MF | The selected pack requires a trusted `multi88.3mf` template with matching nozzle, filament diameters and plate temperatures. Vendor plate choices use the installed template. The fine layer height remains 0.08 mm and each tool needs PLA Basic with the same bed temperature. |
| Physical multipart transfer | The current connector independently enforces the stock 0.4 mm nozzle and 60 °C textured plate contract. Alternate packs support offline evaluation only. Verify each combination with the connector before enabling additional physical configurations. |

The slicer receives the actual filament diameter for extrusion calculations. Never scale extrusion again after slicing. Check the reported spool usage and inspect the layers before staging. The automated 0.6 mm nozzle, 2.85 mm filament and high-temperature plate case is synthetic and does not certify the Plus4 feed path.

## Confirm the chat target

Use the existing session to request a hardware preview before slicing. The local CLI equivalent is `bash studio slice --hardware`. It returns the verified printer ID and effective hardware. Compare them with the physical printer. Include `--printer <id>` on the next slice command to reject a mismatched target. A printer ID only identifies a destination. It never grants upload or start authority.

Saving a hardware choice never edits assigned spools. Saving during an active slice or transfer is rejected. If another session changes hardware, reload the printer and review all slots before continuing.

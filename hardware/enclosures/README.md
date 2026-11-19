# PangoMesh enclosures

Parametric CadQuery scripts and exported models for the two PangoMesh boxes: the **relay** box and the
**gateway** box. Both are built to look like trail cameras and hang on a tree trunk with a strap.

Status (19 Nov 2026): **designed, fit-checked and sliced. Not yet printed or field-tested.** The outdoor test of
November 2026 used a bench gateway, not these boxes. Treat every print setting, screw length and adhesive as
"to confirm on the bench" until a first box has been built and leak-tested.

Build instructions for a person printing the boxes: [`docs/build/enclosures.md`](../../docs/build/enclosures.md).
Electronics build guides: [`docs/build/relay.md`](../../docs/build/relay.md) and
[`docs/build/gateway.md`](../../docs/build/gateway.md).

## Files

| File | Status | What it is |
|---|---|---|
| `simple_boxes.py` | **current design ("simple boxes v1", 2026-11-11)** | Relay and gateway box: one tub + one flat lid each. `--check` runs the fit checks. Writes `out/simple_<box>_<part>.stl/.step` and `out/simple_<box>_assembly.step`. |
| `models/` | current design | The exports of `simple_boxes.py`, ready to slice (see below). |
| `slice.py` | current | Slices the STLs for a Bambu Lab X1 Carbon with the Bambu Studio command-line interface. Use the `simple` job. |
| `print_check.py` | current | Printability check of STLs in print orientation: watertight, bed contact, overhangs > 45 deg, islands. |
| `PART_DIMENSIONS.md` | reference | Published dimensions of every bought part the boxes are built around, with the source and a confidence level for each value. |
| `previous/gateway_box.py` | superseded | Gateway v0.6 ("bought-parts" version): a camera body with a removable tray plus a separate battery box, TPU gaskets, rubber grommets. |
| `previous/relay_box.py` | superseded | Relay v0.7: tray that slides in low and lifts, TPU gasket and SMA boot, saddle. |
| `previous/relay_check.py` | superseded | Fit checks for `previous/relay_box.py` (imports it). |
| `previous/cell_holder.py`, `previous/dcell_holder.py` | superseded | Printed AA / D cell holders from an earlier power design. The current design uses bought battery holders. |

The `previous/` scripts are kept for reference and for anyone who wants a tray-based or gasketed design. They
were also checked and sliced but never printed. Their exports are not included. They write into
`previous/out/`. `simple_boxes.py` does not import any of them.

## Toolchain

| Tool | Used for | Version |
|---|---|---|
| Python 3 | everything | 3.9 or newer; the exports were reproduced with Python 3.13 |
| [CadQuery](https://github.com/CadQuery/cadquery) | `simple_boxes.py`, `previous/*.py` | not pinned in the sources; the shipped exports were reproduced with CadQuery 2.8.0 (same volumes and sizes) |
| numpy, [trimesh](https://trimesh.org), [shapely](https://shapely.readthedocs.io) | `print_check.py` | checked with trimesh 5.1.1 and shapely 2.2.0 |
| Bambu Studio (desktop app, used through its CLI) | `slice.py` | version not recorded; any recent release with the "Bambu Lab X1 Carbon 0.4 nozzle" system preset |

Install (a virtual environment keeps CadQuery's large dependencies apart):

```sh
python3 -m venv cadenv
cadenv/bin/pip install cadquery trimesh shapely numpy
```

## Regenerate the models

```sh
cd hardware/enclosures
../../cadenv/bin/python simple_boxes.py --check   # or: cadenv/bin/python, wherever your venv is
```

Expected output (about 20 s):

```
relay: inside 84 x 140 x 47, outside 90 x 146 x 54 (flange 110 x 166, ears 122 wide)
  relay tub x lid 0.00 mm3
  relay boards slid down onto the standoffs (SMA into the floor pocket): worst 0.0 mm3
  relay check: OK
gateway: inside 170 x 200 x 81, outside 176 x 206 x 88 (flange 196 x 226, ears 208 wide)
  gateway tub x lid 0.00 mm3
  gateway 9704 pushed in from the front onto its rails: worst 0.0 mm3
  gateway RAK lowered onto its pocket: worst 0.0 mm3
  gateway 8xAA holders pulled out forwards: worst 0.0 mm3
  gateway check: OK
```

`--check` models every board, plug and battery holder as a box ("contents") and checks that nothing overlaps
the tub, the lid or another part, and that the boards and holders can be put in and taken out along their
assembly paths. The exit code is 1 if any check fails.

The script writes into `out/` next to itself. Copy the files you changed into `models/` if you want to commit
them. The models in `models/` are the 2026-11-11 exports. Regenerating them on 19 Nov 2026 with CadQuery 2.8.0
gave the same volumes and sizes.

Then check printability:

```sh
../../cadenv/bin/python print_check.py out/simple_*.stl
```

All four parts report `watertight=True` and `islands=[]`. The tubs show a few hundred mm² of > 45 deg
overhang: these are the short undersides of the strap ears and rails, which print without support.

## Models

All dimensions in mm. "Outside" is width x height x depth with the lid on; the flange and the strap ears stick
out beyond it.

| File | Part | Size in print orientation | Orientation |
|---|---|---|---|
| `simple_relay_tub.stl` / `.step` | relay tub | 122 x 166 x 50 | back wall on the bed, open side up |
| `simple_relay_lid.stl` / `.step` | relay lid | 110 x 166 x 4 | inner (seal) face down, trail-cam face up |
| `simple_gateway_tub.stl` / `.step` | gateway tub | 208 x 226 x 84 | back wall on the bed, open side up |
| `simple_gateway_lid.stl` / `.step` | gateway lid | 196 x 226 x 4 | inner (seal) face down |
| `simple_relay_assembly.step` | relay tub + lid + contents envelopes | | assembly orientation |
| `simple_gateway_assembly.step` | gateway tub + lid + contents envelopes | | assembly orientation |

The STLs are in print orientation. The single-part STEP files are in assembly orientation (Y = depth, Z = up when
the box hangs). The assembly STEP files include the "contents" envelopes (boards, plugs, holders) in green, so
you can see where everything goes.

| Box | Inside | Outside (lid on) | Flange | Across the strap ears |
|---|---|---|---|---|
| Relay | 84 x 140 x 47 | 90 x 146 x 54 | 110 x 166 | 122 |
| Gateway | 170 x 200 x 81 | 176 x 206 x 88 | 196 x 226 | 208 |

The gateway tub needs a bed of at least 210 x 230 mm (the X1C bed is 256 x 256).

## What each part is

**Tub** (both boxes): 3 mm walls, a 10 mm flange round the opening with a 45 deg chamfer behind it (so it
prints back-down without support), a 3 x 1.5 mm glue groove in the flange face, M3 heat-set insert holes
(4.0 mm x 6 mm deep) in the flange, and two strap ears flush with the back, each with 2 slots for 25 mm webbing.
All openings are in the floor (the wall that points down when the box hangs).

- **Relay tub:** 3 standoffs (11 mm, on the Nucleo-64 hole pattern) on the back wall. The two upper ones take M3
  inserts; the lower one is a rest under the shield, without a hole. One antenna pocket in the floor: the floor is
  thinned to 1.5 mm in a 16 mm circle, with a 10 mm hole for the shield's SMA jack. 4 lid screws.
- **Gateway tub:** a floor bay for 4 standing 8 x AA holders, closed at the front by a 3.5 mm 45 deg ramp; a
  left strip with the RAK3272S pocket (same as the relay pocket) and a printed back rest; a 13 mm floor hole with a
  5 mm "glue cup" for the Iridium cable; rails and a ledge for the RockBLOCK 9704; rails for the XL4015 buck and
  the relay module; 4 Pi standoffs (6 mm) with M2 insert holes (3.0 mm x 5 mm deep). 8 lid screws.

**Lid** (both boxes): a flat 4 mm plate with the flange outline, M3 clearance holes (3.4 mm) and shallow
trail-camera face details on the outside (dummy lens ring, PIR rectangle, IR-LED dots, 0.8 to 1.5 mm deep).
The battery holders are glued to its inside (3 x 2 AA on the relay lid, 2 x 2 AA on the gateway lid).

## Print settings

From `slice.py` (job `simple`) and the 2026-11-11 slicing run. All four parts are printed solid (100 % infill)
so the walls are watertight.

| Setting | Value |
|---|---|
| Printer profile | Bambu Lab X1 Carbon, 0.4 mm nozzle |
| Process preset | `0.20mm Standard @BBL X1C` (0.20 mm layers) |
| Material | PETG (`Generic PETG` preset; about 255 °C nozzle in that preset). Dry it before printing. |
| Plate | Textured PEI |
| Walls | 4 loops |
| Top / bottom shells | 5 / 4 layers |
| Infill | 100 %, zig-zag (the `simple` job override; the older designs used 25 % gyroid) |
| Supports | none |
| Brim | none |
| Arrange / auto-orient | arrange on, auto-orient off (the STLs are already in print orientation) |

| Plate (output of `slice.py simple`) | Parts | Time | Filament |
|---|---|---|---|
| `simple_relay_X1C_PETG.gcode.3mf` | relay tub + lid | 7.3 h | 308 g |
| `simple_gateway_1_tub_X1C_PETG.gcode.3mf` | gateway tub | 12.7 h | 547 g |
| `simple_gateway_2_lid_X1C_PETG.gcode.3mf` | gateway lid | 4.5 h | 209 g |

The sliced `.gcode.3mf` files are printer-specific and are not included. Re-slice for your printer with the
settings above, or run `slice.py`:

```sh
python3 slice.py simple     # always name the job: with no argument it runs the old "relay" job
```

`slice.py` expects the STLs in `out/` (run `simple_boxes.py` first, or copy `models/*.stl` to `out/`). It reads the
Bambu Studio system presets from the macOS app bundle by default; set `BAMBU_STUDIO_APP` and
`BAMBU_STUDIO_PROFILES` to use another install. It also sets the X1C model id in the output so the printer
accepts the file. On another printer, use the table above in your own slicer.

PETG is fine for a prototype. ASA is the better field material (UV and heat), but these boxes have not been
sliced or tested in ASA. Do not use carbon- or metal-filled filament anywhere: it blocks radio.

## Sealing and coating

- **Glue gasket, formed in place.** Run a bead of a flexible adhesive (the design notes name "Loctite flexible
  adhesive"; the exact product and cure time are not fixed) in the flange groove. Lay cling film on the lid, close
  the lid with **one M3 washer on each screw between the flanges**, and let the bead cure fully. Then remove the
  screws, washers and film. When the lid is screwed down for real, it squeezes the cured bead by about 0.5 mm.
  Relay: 4 screws. Gateway: 8 screws.
- **Antenna jacks** point down through the floor pockets. Fill the pocket round the jack flange with glue; rigid
  2-part epoxy is preferred, because it takes the antenna's twisting force away from the board's solder joints.
  Screw the antenna or a cap on first so the thread stays clean. About 5.4 mm of thread stands outside.
- **Iridium cable** (gateway): feed the plug up through the 13 mm hole, screw it to the modem by hand, tape the
  hole from outside, then fill the glue cup.
- **Leak test:** fill each tub with water overnight before any electronics go in.
- **Coat** the outside (plastic primer + matt camouflage spray). Never on the flange faces, the groove or the
  inside of the lid where it meets the bead. No metallic paint.

## Known open items

These are not fixed by the CAD and must be confirmed on the first build:

1. Screw lengths: M3 lid screws (4 mm lid into a 6 mm insert in an 8 mm flange; the drawings suggest M3 x 8),
   M3 screws for the Nucleo (M3 x 6?), M2 screws for the Pi (M2 x 6?).
2. The real size of the 8 x AA holders must fit the 64 mm deep bay with the snap on top.
3. Positions of the battery holders on the lids and the routing of their leads.
4. RAK3272S pin side (the box assumes the pins and Dupont plugs face the lid).
5. Adhesives: seal bead, antenna pockets, modules on the rails, holders on the lids.
6. How the Iridium antenna is mounted outside the gateway (no bracket is designed; the 1 m cable limits it).
7. Whether masking tape over the floor holes is good enough for the overnight water test.

## License

The scripts and models in this folder are hardware design files and are licensed under CERN-OHL-P-2.0 (see
[`LICENSE-HARDWARE`](../../LICENSE-HARDWARE)).

# Printing and preparing the enclosures

This is the plan for printing, preparing and sealing the PangoMesh boxes ("simple boxes v1"). It covers the
printed parts and the box work only. Wiring and the electronics go in [relay.md](relay.md) and
[gateway.md](gateway.md).

**Status (Nov 2026): the boxes are designed, fit-checked in CAD and sliced, but not yet printed or tested
in the field.** Steps marked **(confirm)** have not been tried on a real print. Check them on your first box.

Design files, toolchain and how to regenerate the models: [`hardware/enclosures/`](../../hardware/enclosures/).

## 1. What you are making

Each box is one printed **tub** and one flat printed **lid**. Nothing else is printed. The box hangs on a tree
with the lid facing out, like a trail camera.

Words used below:

- **Back wall**: the bottom of the tub, against the tree. Boards are fixed on it.
- **Floor**: the tub wall that points down when the box hangs. All antenna and cable holes are in the floor.
- **Flange**: the wide flat rim round the tub opening. It holds the glue groove and the M3 inserts.

| Box | Per network | Outside (lid on) | Lid screws | Floor openings |
|---|---|---|---|---|
| Relay | one per relay | 90 x 146 x 54 mm (flange 110 x 166) | 4 x M3 | one 10 mm antenna hole in a pocket |
| Gateway | one | 176 x 206 x 88 mm (flange 196 x 226) | 8 x M3 | one 10 mm antenna hole in a pocket (LoRa), one 13 mm cable hole with a glue cup (Iridium) |

Figures (1:1 mm, drawn from the CAD):

| Relay | Gateway |
|---|---|
| [Open tub, front view](../figures/relay_1_front.svg) | [Open tub, front view](../figures/gateway_1_front.svg) |
| [Section through the centre](../figures/relay_2_section.svg) | [Section A: RAK, 9704, Iridium cable](../figures/gateway_2_sectionA.svg) |
| [Lid, inside face](../figures/relay_3_lid.svg) | [Section B: batteries, buck, relay, Pi](../figures/gateway_3_sectionB.svg) |
| [Wiring](../figures/relay_4_wiring.svg) | [Lid, inside face](../figures/gateway_4_lid.svg) |
| | [Wiring](../figures/gateway_5_wiring.svg) |

![Relay box, open tub](../figures/relay_1_front.svg)

![Gateway box, open tub](../figures/gateway_1_front.svg)

## 2. Parts per box

### Printed

| Part | File (in `hardware/enclosures/models/`) | Filament (PETG) | Print time (X1C) |
|---|---|---|---|
| Relay tub + lid (one plate) | `simple_relay_tub.stl`, `simple_relay_lid.stl` | 308 g | 7.3 h |
| Gateway tub | `simple_gateway_tub.stl` | 547 g | 12.7 h |
| Gateway lid | `simple_gateway_lid.stl` | 209 g | 4.5 h |

Times and weights are slicer estimates at 100 % infill, not measured prints.

### Hardware for the box itself

| Item | Relay box | Gateway box | Notes |
|---|---|---|---|
| M3 heat-set inserts (hole 4.0 mm, 6 mm deep) | 6 (4 flange + 2 standoffs) | 8 (flange) | |
| M2 heat-set inserts (hole 3.0 mm, 5 mm deep) | 0 | 4 (Pi standoffs) | |
| M3 lid screws, stainless | 4 | 8 | length **(confirm)**: 4 mm lid into an insert 6 mm deep in an 8 mm flange; M3 x 8 is the working guess |
| M3 washers (only while the seal cures) | 4 | 8 | removed afterwards |
| M3 screws for the Nucleo | 2 | 0 | length **(confirm)**, M3 x 6 is the working guess |
| M2 screws for the Pi | 0 | 4 | length **(confirm)**, M2 x 6 is the working guess |
| Flexible adhesive for the seal bead | ~1 small tube shared | | the design notes name a Loctite flexible adhesive; product and cure time **(confirm)** |
| 2-part epoxy (rigid) | antenna pocket | antenna pocket + Iridium glue cup | |
| Glue or VHB tape | 3 battery holders on the lid | 9704, XL4015 and relay module on their rails, 2 battery holders on the lid, RAK back rest | adhesive **(confirm)** |
| Cling film, masking tape | yes | yes | |
| Silica gel bag (5 g) | 1 | 2 | |
| 25 mm cam-buckle strap, ~1.8 m | 1 | 1 to 2 | |
| Plastic primer + matt camouflage spray | shared | shared | no metallic paint |

## 3. Print

Settings (from `hardware/enclosures/slice.py`, job `simple`):

| Setting | Value |
|---|---|
| Printer | Bambu Lab X1 Carbon, 0.4 mm nozzle (any printer with a bed of at least 210 x 230 mm works for the gateway tub) |
| Material | PETG, dried |
| Layer height | 0.20 mm |
| Walls | 4 |
| Top / bottom layers | 5 / 4 |
| Infill | 100 % (zig-zag). Solid walls are part of the seal: do not reduce it. |
| Supports | none |
| Brim | none |
| Plate | textured PEI |
| Orientation | as in the STL: tubs on their back wall, open side up; lids with the inner (seal) face down |

Notes:

- The flange has a 45 deg chamfer behind it so the tub prints without supports. Do not turn the tub over.
- The lid prints with its seal face on the bed, so that face comes out flat.
- Do not use carbon- or metal-filled filament: it blocks radio.
- ASA would be better than PETG for long field use (UV, heat), but it has not been tested with this design.

## 4. Post-processing

Do this before any electronics go in.

1. Let each print cool on the plate, then remove it.
2. Clean up the **flange face** and the **glue groove** with a craft knife. They must be flat and smooth: run a
   fingernail over the flange face and feel for blobs.
3. Check every floor hole is open. Relay: one 10 mm hole. Gateway: one 10 mm hole and one 13 mm hole with a
   short collar inside (the glue cup). An SMA antenna thread must pass the 10 mm hole; the Iridium cable's SMA
   plug must pass the 13 mm hole.
4. Hold each tub against a light and look for gaps between layers.
5. **Heat-set inserts.** Soldering iron at about 230 to 245 °C with an insert tip. Press each insert in slowly
   and straight until it is flush. Do not let melted plastic bulge into the glue groove. While the plastic is
   soft, press a flat metal object on top for 5 s. When cool, screw a screw in and out: it must go in straight and
   the insert must not spin.
   - Relay tub: 4 x M3 in the flange, 2 x M3 in the two upper standoffs. The lower standoff has no hole (it is a
     rest).
   - Gateway tub: 8 x M3 in the flange, 4 x M2 in the Pi standoffs.
6. **Leak test.** Tape the floor holes from outside with 2 layers of masking tape **(confirm)**. Stand the tub on
   its back wall and fill it with water to just below the flange. Leave it overnight on paper towels. The towels
   must be dry and the level unchanged the next morning. A wet spot means a porous wall: reprint, or seal it.
   Empty, untape and dry the tub fully (a day in a warm room).
7. **Paint (outside only).** Mask the flange face, the groove, the floor holes, the insert holes, the strap
   slots and the inside of the tub. On the lid, mask the inner face where it meets the flange. Scuff the outside
   lightly, wipe with isopropyl alcohol, spray one thin coat of plastic primer, then camouflage colours in
   patches. Make the dummy lens and the PIR rectangle on the lid dark. Let it dry 24 h, then unmask.

## 5. Form the glue seal

The seal is a bead of flexible glue in the flange groove. It cures with the lid held about 1 mm off the flange
by washers. When the lid is later screwed down without the washers, it squeezes the cured bead by about 0.5 mm.

1. Lay cling film over the inner face of the lid.
2. Run one continuous bead of the flexible adhesive along the whole groove. Fill the groove and leave it slightly
   proud, with no gap where the bead starts and ends.
3. Put the lid on, film side down.
4. Fit each lid screw through the lid, then **one M3 washer between lid and flange**, then into the insert.
   Tighten only until the washer is held.
5. Let it cure fully (at least 24 h, or as the tube says).
6. Remove screws, washers, lid and film. Trim any glue that squeezed into the box.
   The bead must be even, rubbery and slightly above the flange face all the way round.

## 6. Assembly order

The box and electronics steps interleave. Follow this order; the details are in the build guides.

| Step | Relay | Gateway |
|---|---|---|
| 1 | Print, clean, inserts, leak test, paint (sections 3 to 4) | same |
| 2 | Form the glue seal (section 5) | same |
| 3 | Wire and bench-test the electronics outside the box ([relay.md](relay.md)) | same ([gateway.md](gateway.md)) |
| 4 | Slide the Nucleo + shield stack down onto the standoffs until the SMA thread comes out through the floor; 2 M3 screws | Push the 9704 onto its rails and ledge; glue it |
| 5 | Screw the antenna (or a cap) on from outside, stand the tub floor-down on blocks, fill the pocket with epoxy | Feed the Iridium cable up through the 13 mm hole, screw it on by hand, tape outside, fill the glue cup |
| 6 | Glue the 3 battery holders inside the lid (close the lid dry first to check clearance) | Lower the RAK3272S onto its pocket, antenna or cap on, epoxy the pocket, glue dab on the back rest |
| 7 | | Glue the XL4015 and the relay module on their rails; fit the Pi on its standoffs (4 x M2) |
| 8 | | Stand the 4 x 8 AA holders in the bay; lay the fuse holder in front of the ramp; glue the RAK's 2 battery holders inside the lid |
| 9 | Final power-up checks (build guide) | same |
| 10 | Silica gel in, check no wire crosses the bead, screw the lid down **without washers**, crosswise, a little at a time, until the bead is evenly squeezed. Do not overtighten: the inserts can pull out. | same |

After step 5 a board can only come out by cutting the epoxy. Do the bench test (step 3) first.

## 7. Mounting

- Thread a 25 mm cam strap through the 2 slots of each strap ear. Pull it tight so the box cannot turn.
- The antennas point straight down. Keep them clear of the trunk and any metal.
- Relays: 3 to 5 m up a trunk is the plan (higher is better for range). Site them with the install LED
  (see [operations/installation.md](../operations/installation.md)).
- Gateway: the Iridium antenna needs open sky and the cable is only 1 m, so the box must be near a canopy gap.
  Fix the antenna pointing up, wrap the outdoor SMA joint with self-fusing silicone tape and leave a drip loop.
  No antenna bracket is designed yet.

## 8. To confirm on the bench

1. Screw lengths: M3 lid screws, M3 Nucleo screws, M2 Pi screws.
2. The real 8 x AA holders fit the 64 mm deep bay with their snap on top, and slide in and out by hand.
3. Positions of the battery holders on both lids, and the routing of their leads and XT30 plugs.
4. Adhesive products and cure times (seal bead, pockets, rails, holders).
5. RAK3272S pin side: the box assumes the pins and Dupont plugs face the lid.
6. Which way round the XL4015 and the relay module sit on their rails (terminal ends).
7. Masking tape over the floor holes during the overnight water test.
8. Iridium antenna mounting outside the box and the gateway's mounting height.
9. The real squeeze of the cured bead and whether the box stays dry in heavy rain (no rain test yet).
10. Long-term behaviour of PETG in sun and heat; ASA as an alternative.

# PangoMesh enclosure parts: published dimensions

Research 2026-11-11 (online only, nothing bought or measured). All values in mm. **Confidence:**
datasheet = manufacturer drawing or datasheet; listing = a retailer's product listing;
scaled = read off an official drawing or photo by pixel scaling (±0.5 to 1 mm); typical = generic or similar part, not this exact one.
Coordinates: X from the left edge, Y from the bottom edge, board seen from the component side.

## 1. ST Nucleo-L476RG (MB1136, Nucleo-64)
Drawing: UM1724 Rev 14, Fig. 5, p. 15. Source: https://www.st.com/resource/en/user_manual/um1724-stm32-nucleo64-boards-mb1136-stmicroelectronics.pdf (mirror used: https://mikrocontroller.ti.bfh.ch/_static/datasheets/nucleoF446re/um1724.pdf). Orientation: ST-LINK/USB at the top.

| Dimension | Value | Confidence |
|---|---|---|
| Board outline | 70.00 x 82.50 | datasheet |
| MCU part (below the ST-LINK snap-off line) | 70 x 57.54 (snap line 57.54 above the bottom edge) | datasheet |
| Morpho rows CN7 to CN10 (pin centres) | 63.50 apart; CN7 outer column 10.87 - 2.54 = ~8.3 from the left edge | datasheet |
| Arduino rows CN6/CN8 to CN5/CN9 | 48.26 apart; CN8 column 10.87 from the left edge | datasheet |
| Bottom pin row | 3.04 above the bottom edge; top Morpho pin 71.12 above the bottom row | datasheet |
| Mounting holes (3, Arduino pattern on the MCU part) | about (10.8, 54.6), (59.0, 53.3), (43.9, 2.5). The bottom one is 33.02 to the right of the CN8 column (so X = 43.89) | X of the bottom hole: datasheet; the others: scaled |
| Hole Ø | not printed; 3.2 on the Arduino Uno pattern | typical |
| USB mini-B (CN1) | on the top edge, centre about X = 46, overhangs the edge by about 1.3 | scaled |
| Bottom notch | 33.00 wide, centred under the Arduino headers | datasheet |
| Total height (headers, pins on both sides) | not published | - |

## 2. Semtech SX1262MB2CAS shield (SX126xMB2xAS, PCB E499V01B)
Semtech publishes no drawing without a login. Product page: https://www.semtech.com/products/wireless-rf/lora-connect/sx1262mb2cas. Photo used for scaling: https://www.semtech.com/uploads/products/SX1262MB2CAS_shield_1_fixed.png (scale set by the 48.26 Arduino row spacing).

| Dimension | Value | Confidence |
|---|---|---|
| Form factor | Arduino R3 shield, 4-layer PCB | datasheet (DigiKey: https://www.digikey.com/en/products/detail/semtech-corporation/SX1262MB2CAS/9625070) |
| Board outline | about 54 x 64, rounded top corners | scaled (photo) |
| SMA | edge-mount SMA jack (female), centred on the narrow end opposite the header-flush end, sticks out about 10 past the PCB edge | scaled (photo) |
| Headers vs. board | header-flush end about 1.5 from the pins; about 19 of board extends past the headers on the SMA end (lies over the Nucleo ST-LINK part) | scaled (photo) |
| SMA axis height above the shield PCB, stacked height on the Nucleo | not published | - |

## 3. RAKwireless RAK3272S breakout (RAK3172)
Source: https://docs.rakwireless.com/product-categories/wisduo/rak3272s-breakout-board/datasheet/ (drawing: https://images.docs.rakwireless.com/wisduo/rak3272s-breakout-board/datasheet/rak3272s-mechanical-dimensions.png)

| Dimension | Value | Confidence |
|---|---|---|
| Board outline (XBee shape) | 25.40 wide x 32.30 long; square part 24.70 long, then a taper to a 10.20-wide tip | datasheet |
| With the SMA option | 41.80 overall length; SMA axis 12.20 from the left edge (on the tip, edge launch) | datasheet |
| Pin headers | 2 x 9 pins (J4, J5), 2.54 pitch, rows 22.86 apart, each 1.27 from its side edge; first pin 1.72 from the bottom edge, last pin 20.32 above it | datasheet |
| Antenna connector | SMA or IPEX, chosen at order (J3). The RAK3172 module itself also carries an IPEX (u.FL-type) socket | datasheet |
| Mounting holes | none | datasheet |

## 4. Raspberry Pi 4 Model B
Source: https://datasheets.raspberrypi.com/rpi4/raspberry-pi-4-mechanical-drawing.pdf

| Dimension | Value | Confidence |
|---|---|---|
| Board outline | 85 x 56, corner radius 3.0 | datasheet |
| Holes | 4 x Ø2.7, rectangle 58 x 49, 3.5 from the left, top and bottom edges | datasheet |
| GPIO header (2x20) | centre 32.5 from the left edge (29 from the left holes), 3.5 from the top edge; Z = 8.5 | datasheet |
| Tallest parts (Z above PCB top) | USB stacks 16.0, Ethernet 13.5, micro-HDMI/USB-C 3.0 to 3.2, A/V jack 6.0 | datasheet |
| Side connectors (bottom edge, centre from the left edge) | USB-C 11.2, micro-HDMI 26.0 and 39.5, A/V jack 53.5 | datasheet |
| USB/Ethernet overhang past the 85 edge | about 2 to 3 | scaled |

## 5. RockBLOCK 9704, SMA variant
Sources: https://docs.groundcontrol.com/iot/rockblock-9704/hardware (drawing RB9704-Dims, STEP and mount PDF on that page), https://www.groundcontrol.com/product/rockblock-9704

| Dimension | Value | Confidence |
|---|---|---|
| Size (spec) | 48 x 52 x 16, < 35 g without antenna | datasheet |
| PCB (drawing) | 52.00 x 47.80 | datasheet |
| Slot-mount notches | one per long edge, 2.00 wide, 0.5 deep (47.80 → 46.80), centred 26.00 from the USB-C edge | datasheet |
| SMA (jack, female) | on the short edge opposite USB-C, sticks out 7.20 past the PCB; centre about 8.4 from the top long edge, body about 8 wide | protrusion: datasheet; position: scaled |
| USB-C | on the other short edge, centreline 16.30 from the top long edge | datasheet |
| 16-pin header | 2 x 8, 2.54 pitch, first column 3.20 from the USB-C edge | datasheet |
| Mounting holes | none on the SMA variant (slot mount; Ground Control publishes a printable mount, STEP + PDF) | datasheet |
| SMA axis position | **measured from Ground Control STEP (RockBLOCK 9704-SMA-2A.step, 2026-11-11):** PCB 52.0 × 47.8 × 1.51; SMA on the **underside**, axis **6.39 mm below the PCB bottom face** (7.90 mm below the top face); protrudes **7.2 mm** past the short edge; axis **8.45 mm** from the nearest long edge. Whole assembly 16.2 mm thick (−10.3 … +5.9 relative to the PCB bottom face) | STEP (CadQuery bbox) |

## 6. Adafruit DRV8871 breakout #3190
Sources: fab print https://cdn-learn.adafruit.com/assets/assets/000/033/666/original/adafruit_products_fapbirnt.png , guide https://learn.adafruit.com/adafruit-drv8871-brushed-dc-motor-driver-breakout , size https://www.rapidonline.com/adafruit-ada3190-adafruit-drv8871-dc-motor-driver-breakout-board-3-6a-max-73-0178

| Dimension | Value | Confidence |
|---|---|---|
| Board outline | 0.80 x 0.95 in = 20.3 x 24.1 (with parts 24.4 x 20.4 x 9.7) | datasheet |
| Holes | 2, on the header edge: 15.24 (0.6 in) apart, 2.54 from that edge and from the side edges | datasheet |
| Hole Ø | not printed; Adafruit breakouts use 2.5 (M2.5) | typical |
| Terminal blocks | 2 x 2-pin, 3.5 pitch, on the edge opposite the holes, pin row 3.8 (0.15 in) from that edge; the two blocks' centres 8.6 (0.34 in) apart | datasheet |
| Height with terminal blocks | 9.7 | datasheet |

## 7. LM2596 buck module (superseded: the current design uses an XL4015 buck)
No PM96 drawing exists. Sources: protosupplies https://protosupplies.com/product/lm2596s-adjustable-dc-dc-step-down-module/ , AZ-Delivery datasheet https://cdn.shopify.com/s/files/1/1509/1638/files/AZ-LM2596S_datasheet.pdf 

| Dimension | Value | Confidence |
|---|---|---|
| PM96 outline | 45 x 23 x 14 | listing |
| Generic LM2596 board | 43 to 43.6 x 21 x 13 to 14 (height incl. inductor and trim pot, no heatsink) | typical |
| Holes | 2 x Ø3 (M3), diagonal corners; spacing differs between makers | typical |
| Height with a clip-on heatsink | not published | - |

## 8. AA battery holders

| Part | Dimension | Value | Source | Confidence |
|---|---|---|---|---|
| WAYLLSHINE 2xAA (B013GNC08C), 2 cells side by side | body | 58.5 x 32.4 x 14.6, leads 145 each, 7 g | retailer listing | listing |
| ZZHXSM 8xAA "thicken" box, 9 V snap (B0BTLTK2LX) | body | not published; lead 150, 12 V, pack = 2 holders + 2 snaps | retailer listing | listing |
| Generic 8xAA, 2 layers of 4, 9 V snap (Eagle 12BH381-GR) | body | 63 x 57.8 x 28.5 (±1) | https://www.mouser.com/datasheet/2/209/EPD-200412-1171125.pdf | typical |

## 9. Inline fuse holders (the current design uses the 5 x 20 mm glass-fuse holder; the blade type is superseded)

| Part | Dimension | Value | Source | Confidence |
|---|---|---|---|---|
| VANSIHO 2-18AWG (B0FWKN4JDJ) | type | waterproof IP65, mini blade (ATM/APM), 2-pack, **3 A mini fuses included** | retailer listing | listing |
| | wire / length | 18 AWG UL1015 tinned, 30 cm total | same | listing |
| | "item dimensions" | 1.57 x 1.38 x 0.39 in = 40 x 35 x 10 (probably the folded item or bag, not the body) | same | listing, doubtful |
| **Nilight B0C7CJ16LT** | type | **not ATO blade:** screw-type inline holder for **5 x 20 mm glass fuses**, 250 V | retailer listing | listing |
| | contents | 10 holders + 150 fast-blow fuses, 15 values 0.1 to 20 A, **3 A included** (about 10 per value) | same | listing |
| | wire / length | 16 AWG tinned, 325 total | same | listing |
| | body size | not published | - | - |

## 10. Rubber grommet, 5/8 in (15.9) hole, 1/8 in (3.2) panel
Source: Lawson 52646, https://www.lawsonproducts.com/products/rubber-grommet-3-8-id-52646

| Dimension | Value | Confidence |
|---|---|---|
| Groove Ø (= panel hole) | 15.9 (5/8 in) | typical |
| Groove width (= panel thickness) | 3.2 (1/8 in) | typical |
| Inner hole Ø | 9.5 (3/8 in) | typical |
| Outer Ø (flanges) | 22.2 (7/8 in) | typical |
| Overall height | not published | - |

## 11. Iridium antenna and 1 m cable (Ground Control)
Sources: https://docs.groundcontrol.com/iot/rockblock-9704/antenna , https://www.sparkfun.com/iridium-qualified-9704-helical-antenna.html , https://store.groundcontrol.com/products/1m-lmr240-m2m-sma-with-f2f-sma-bulkhead-connector , LMR-240 https://www.timesmicrowave.com/DataSheets/CableProducts/LMR-240.pdf

| Dimension | Value | Confidence |
|---|---|---|
| Approved antenna | ACC-HELANT-9704 = Maxtena 100-00003-02 helical, IP67 | datasheet |
| Antenna size | 49 high x Ø19, 52 g, SMA male (plug) | listing (SparkFun) |
| Cable | LMR-240, SMA plug to SMA plug, 1 m (max allowed); bulkhead kit adds an SMA jack-jack (F-F) bulkhead | datasheet |
| Cable OD | 6.1 (0.240 in) | datasheet |
| SMA plug coupling nut | 5/16 in (8 mm) hex, about 9.2 across corners | typical |

Note: the official Ground Control antenna is the short helical above. If yours is a longer whip, measure it.

## 12. Alkaline AA (IEC LR6)
Source: Energizer E91 datasheet https://data.energizer.com/pdfs/e91.pdf (IEC 60086-2 limits)

| Dimension | Value | Confidence |
|---|---|---|
| Diameter | 13.5 to 14.5 | datasheet |
| Length incl. pip | 49.2 to 50.5 | datasheet |
| Pip | Ø ≥ 5.5, height ≥ 1.0 | datasheet |

Dimensions not listed here were measured on the parts or taken from the drawings when the boxes were designed; check your own parts before printing (see `README.md`).

## Added 2026-11-11: values to design with (no measuring needed)

| Part | Design value | Source / confidence |
|---|---|---|
| XL4015 5 A CC/CV buck (gateway 5 V) | **51 × 26.3 × 14 mm**; input 8-36 V, output 1.25-32 V, 5 A max; holes only in a drawing image, so hold it in a pocket + zip tie | Handsontec XL4015-5A-PS datasheet, https://www.handsontec.com/dataspecs/module/XL4015-5A-PS.pdf |
| 8×AA holder, 2 layers of 4, 9 V snap | **64 × 61 × 32 mm** envelope (listings 57-64 × 57-60 × 25-32) + snap clip | Jaycar PH9209, Wiltronics, Core Electronics, Parts Express 140-978, Vetco |
| Nilight 5×20 inline screw fuse holder | **~48 × Ø12 mm** body, 16 AWG leads (~3 mm OD) | comparable Bussmann HHT datasheet (47.5 × Ø10.7) |
| Rubber grommet, 5/8" hole | **OD 22.2, ID 9.5, ~11 mm** overall; hole 15.9 in a 3.2 mm wall | Lawson 52646, Heyco G1133 |
| Songle SRD-03VDC-SL-C relay | coil 120 mA / 25 Ω, must-operate ≤ 2.25 V, max 3.6 V; contacts 10 A @ 30 VDC | Songle spec (electrodragon PDF) |
| Relay module board | either the H/L-jumper type **50 × 26 × 18.5 mm, 4 × Ø3.1 holes on 44.5 × 20.5**, or the narrow Teyleten 3 V type **70 × 17 × 20 mm**: check which one you have | listings |
| Nucleo-64 stack | Arduino sockets 8.5 mm above the PCB; morpho pins ~8.4 mm above and ~8.5 mm below; PCB 1.6 mm; under-board clearance ≥ 9 mm | Samtec SSQ/TSW data, ST forum (typical) |
| SX1262MB2CAS shield | Arduino R3 outline ~68.6 × 53.3 mm; PCB ~1.0 mm; estimated stack Nucleo bottom → shield top ≈ 13.6 mm; SMA edge-launch pointing up, axis ≈ 13 mm above the Nucleo bottom (to confirm on your parts) | Semtech/DigiKey listing, Johanson app note, Arduino practice |

## Shield on Nucleo: SMA position resolved (2026-11-11, from three independent desk studies)

Sources: Semtech public reference-design packages for SX1262MB2CAS (PCB e499v01b) and SX1261MB2BAS (Gerbers, pick-and-place, BOM; Salesforce links on the Semtech product pages), the Cinch 142-0701-841 drawing (https://www.cinch.com/media/drawings/products/rf-microwave/connectors/dr-ccs-john-142-0701-841.pdf), UM1724 Rev 14 Fig. 5, and the KiCad Arduino_UNO_R3 footprint.

**Shield (own frame, x along 65 mm, SMA end at x = 65):** PCB 65.0 × 53.3 × **1.0 mm**. The SMA end has R12.7 corners, with a straight edge from y 12.7 to 40.6. SMA = Cinch **142-0701-841 end-launch**, axis at y = 26.65 (mid-board), flange rear face at the board edge, flange 9.53 × 7.92 × 1.65, **protrudes 9.53 mm** past the edge, thread 1/4-36 (Ø6.35). Axis ≈ 0.2 mm above the shield top copper (≈ 1.2 mm above its underside). Flange reaches ≈ 4.1 mm above / 2.8 mm below the shield underside. Headers on the underside: digital J2+J1 at y 50.8, power/analog J3+J4 at y 2.54; D0/A5 pins at x 47.2.

**Mapped onto the Nucleo-64 frame** (X from the Nucleo left edge on the A0-A5/CN7 side, board 70 wide; Y upward from the Nucleo's main bottom edge at the D0/A5 end, toward the USB; the Nucleo tab reaches Y = −2.0): Nucleo Y = 50.24 − x_shield, Nucleo X = y_shield + 8.33.
- Shield footprint: X 8.33 … 61.63; Y from **−14.76** (SMA end, past the Nucleo end) to **+50.24** (stops short of the ST-LINK snap line at Y ≈ 55.6).
- **SMA axis: X = 34.98** (Nucleo centre line); flange rear face at Y = −14.76; **thread tip at Y ≈ −24.3**.
- **Height:** shield underside = 1.6 (Nucleo PCB) + 8.51 (sockets) + 2.54 (male-header plastic) = **12.65 mm above the Nucleo PCB bottom** → **SMA axis ≈ 13.85 mm above the Nucleo PCB bottom**, ≈ 22.4 mm above a table if the stack rests on the morpho pins (8.56 below). Tolerance ±1 mm (pin seating): give the top-wall SMA hole a little vertical slack or a slot.
- The flange bottom (≈ 2.8 below the shield underside, ≈ 9.85 above the Nucleo PCB bottom) sits beyond the Nucleo end, so it doesn't clash with the Nucleo.

## Relay module: confirmed from photos of the bought part (2026-11-11)

Narrow Teyleten-type 3 V module (Songle SRD-03VDC-SL-C): **≈ 70 × 17 × 20 mm** (board + relay + pins), **4 corner holes ≈ Ø3**. Two 3-way screw terminals at opposite ends: input **VCC / IN / GND**, contacts **NO / COM / NC**. Sold as high-level trigger (IN high = relay on), so RAK PA4 (RAK3272S J5 pin 4) HIGH = Pi + 9704 on, as in the gateway firmware (bench-check the polarity). Earlier drafts used PA8, which is not on the RAK3272S VerC header. Coil ~120 mA at 3 V, must-operate ≤ 2.25 V.

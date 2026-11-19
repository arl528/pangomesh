# Building the gateway

The gateway has two halves:

- an **always-on radio**: a RAK3172 module on a RAK3272S breakout board, on its own 4 x AA pack. It receives tag
  beacons and relay DATA frames, sends the tree beacon, keeps the records in RAM and switches the other half on and
  off;
- a **switched uplink**: a Raspberry Pi 4 and a RockBLOCK 9704 Iridium modem, fed from a 32 x AA pack through a
  fuse, a switch (relay module or MOSFET) and a 5 V buck converter. About once an hour the RAK switches it on; the
  Pi collects the records, sends one Iridium message, says `BYE` and halts; the RAK cuts the power 20 s later.

Software: [firmware/gateway-rak3172/README.md](../../firmware/gateway-rak3172/README.md),
[setup/gateway-pi.md](../setup/gateway-pi.md), [setup/iridium.md](../setup/iridium.md).
Box: [enclosures.md](enclosures.md).

Status (Nov 2026): one gateway has been built on the bench (no printed box) and ran outdoors on 18 to 19 Nov
2026. The power switch still has an open issue (section [Known issues](#known-issues)).

Figures: [front view](../figures/gateway_1_front.svg), [section A](../figures/gateway_2_sectionA.svg),
[section B](../figures/gateway_3_sectionB.svg), [lid](../figures/gateway_4_lid.svg),
[wiring](../figures/gateway_5_wiring.svg).

![Gateway wiring](../figures/gateway_5_wiring.svg)

Two values in the figures are older than this guide: they say **5.10 V** for the XL4015 (use **5.2 V**, step G4)
and a plain "3 A fuse" (use a **slow-blow T3A**, step G1).

## Parts (one gateway)

| Qty | Part | Notes |
|---|---|---|
| 1 | RAKwireless RAK3272S breakout (RAK3172 module), with header pins soldered and the SMA antenna option | VerC header: PA8 is not broken out, so the firmware uses PA4 |
| 1 | 915 MHz whip antenna, SMA male | |
| 1 | Raspberry Pi 4 Model B + microSD card | set up as in [setup/gateway-pi.md](../setup/gateway-pi.md) |
| 1 | Ground Control RockBLOCK 9704, SMA version | Iridium IMT modem; data over USB-C |
| 1 | Iridium antenna (e.g. the 9704 helical antenna) + 1 m LMR-240 SMA cable | 1 m is the longest allowed cable; an F-F SMA adapter may be needed |
| 1 | USB-A to USB-C cable | becomes the "split" 9704 cable (step G3) |
| 1 | XL4015 5 A buck converter module (8 to 36 V in, CV + CC trimmers) | feeds the Pi and the 9704 |
| 1 | 3 V relay module with a Songle SRD-03VDC-SL-C relay, terminals VCC / IN / GND and NO / COM / NC, high-level trigger | the switch; a high-side P-MOSFET switch is the planned replacement (see [Known issues](#known-issues)) |
| 1 | inline 5 x 20 mm fuse holder | |
| 2 | 5 x 20 mm **slow-blow (T) 3 A** fuses | 1 fitted, 1 spare. A fast 3 A fuse blew once on the bench. |
| 4 | 8 x AA battery holder with 9 V snap lead (2 layers of 4, ~64 x 61 x 32 mm) | Pi pack: 4 x 8S in parallel |
| 32 | AA alkaline cells, one pack | |
| 2 | 2 x AA battery holder with leads | RAK pack: 2S2P |
| 4 | AA alkaline cells, same pack | **never lithium AA** on the RAK |
| 1 | 1 kΩ resistor | in series in RAK TX → Pi RX |
| 3 | XT30 connector pairs | RAK pack, Pi 5 V, spare |
| ~1 m each | red and black wire, 20 AWG or thicker | |
| ~8 | female Dupont jumper leads | |
| 1 | gateway box (printed tub + lid) and its hardware | [enclosures.md](enclosures.md) |

Tools: soldering iron, multimeter (DC volts, continuity, DC mA), 12 V bench supply (helpful for step G4),
wire strippers, small screwdrivers, heat-shrink, hot glue, zip ties.

## Wiring tables

### RAK3272S

Pin numbers from the project build notes and the firmware (`firmware/gateway-rak3172/gate_rak3172/gate_rak3172.ino`).
Use the silkscreen labels on your board to find VDD and GND.

| RAK3272S pin | Signal | Goes to |
|---|---|---|
| VDD | 3 V supply | RAK pack + (2 x 2 AA in parallel), and relay module VCC |
| GND | ground | RAK pack −, relay module GND, Pi GND |
| J4 pin 7 | TX2 = PA2 (UART2 TX, 115200 baud) | **1 kΩ resistor** → Pi pin 10 (GPIO15, RXD) |
| J4 pin 8 | RX2 = PA3 (UART2 RX) | Pi pin 8 (GPIO14, TXD) |
| J4 pin 4 | GND | Pi pin 9 (GND) |
| J5 pin 4 | PA4 (silkscreen "SPI_CS"; SPI is not used) = `PI_EN` | relay module IN (or MOSFET driver input). **HIGH = Pi + 9704 powered.** |
| SMA | LoRa antenna | 915 MHz whip, pointing down through the floor |

Why the 1 kΩ resistor: a RAK3272S wired without it back-powered the switched-off Pi through the Pi's RX pin,
overheated and drained its pack. It was considered damaged and replaced. The resistor limits that current.

Pi pin 1 (3V3) stays **unconnected**. On the bench it is tempting to power the RAK from it; in the field the RAK
has its own pack and must keep running while the Pi is off.

### Raspberry Pi 4 GPIO header

Pin 1 is the square pad at the end away from the USB/Ethernet ports. Even pins are on the board edge.

| Pi pin | Signal | Goes to |
|---|---|---|
| 2 and 4 | 5 V in | XL4015 OUT+ (through an XT30), ≥ 20 AWG, ≤ 15 cm |
| 6 and 14 | GND | XL4015 OUT− (same XT30) |
| 8 | GPIO14 TXD | RAK J4 pin 8 (RX2, PA3) |
| 9 | GND | RAK J4 pin 4 |
| 10 | GPIO15 RXD | 1 kΩ → RAK J4 pin 7 (TX2, PA2) |
| 1 | 3V3 | not connected |

The Pi's USB-C power socket stays empty in the field. Powering through the GPIO 5 V pins bypasses the Pi's input
polyfuse, which is one reason for the fuse on the pack side.

### Power path

```
Pi pack: 4 x [8 x AA] in parallel (~12-13 V fresh)
   + ── T3A fuse ── relay module COM ──(NO, closed while IN is HIGH)── XL4015 IN+
   − ─────────────────────────────────────────────────────────────── XL4015 IN−   (common ground)

XL4015 OUT (set to ~5.2 V, CC fully up)
   ├─ pair 1 ── XT30 ── Pi pins 2+4 (5 V), 6+14 (GND)
   └─ pair 2 ── 9704 VBUS + GND (split USB cable; the Pi-side VBUS wire is cut)

RAK pack: 2 x [2 x AA] in parallel (~3.0-3.3 V fresh), always on
   + ── XT30 ── RAK VDD, relay module VCC
   − ── XT30 ── RAK GND, relay module GND
RAK PA4 (J5-4) ── relay module IN
```

The relay contacts are in the **+ line** (high side). A low-side switch (in the − line) does not work here: the
Pi's ground is tied to the RAK's ground through the UART, and the RAK's ground is the pack's −, so the buck would
still find a return path and the Pi would stay powered.

## Safety rules

1. Check polarity before every connection: measure, red probe on red, the reading must be positive.
2. The fuse goes in last, and nothing on the 12 V side runs without it.
3. Never connect the Pi or the 9704 before the XL4015 output has been set and measured (step G4).
4. Packs in parallel must match: fresh cells from one pack; measure every holder, they must agree within 0.1 V.
5. Fit cells only after the wiring is finished and checked.
6. Keep metal away from the antennas.
7. **Flash the RAK only with the Pi on direct power** (its own USB-C supply), not through the relay. While the
   RAK is in its bootloader, PA4 floats, the relay drops out and the Pi loses power in the middle of the flash.

## G1. Pi pack and fuse

1. Load each 8 x AA holder with 8 fresh cells and clip on its snap. Each reads **12.0 to 13.0 V** and the four
   agree within **0.1 V**.
2. Unclip the snaps. Solder the 4 red snap leads together and the 4 black snap leads together; insulate.
3. Joined red → one lead of the fuse holder. Other fuse-holder lead → a red wire to the relay module **COM**.
   **No fuse in yet.**
4. Joined black → a black wire to **XL4015 IN−**.
5. Continuity: red and black must not beep.

Use a **slow-blow T3A** 5 x 20 mm fuse. A fast-acting 3 A fuse blew once on the bench (the cause was not
recorded; inrush into the buck's input capacitors at switch-on is the likely one).

## G2. Relay module and RAK wiring

1. Fuse lead → relay module **COM**. Relay module **NO** → **XL4015 IN+**. **NC stays empty.**
2. RAK pack: join the 2 red and the 2 black leads of the 2 x AA holders (parallel), solder them to a female XT30.
3. Box-side lead from a male XT30: red → RAK **VDD** and relay module **VCC**; black → RAK **GND** and relay
   module **GND**.
4. Dupont lead RAK **J5 pin 4 (PA4)** → relay module **IN**.
5. UART leads as in the table above, with the 1 kΩ resistor soldered in line in the RAK TX → Pi pin 10 lead and
   covered with heat-shrink.
6. Relay module test, RAK not connected: fit the 4 AA, check **3.0 to 3.3 V** at the XT30, connect only the relay
   module's VCC and GND, and touch IN to VCC with a jumper. The relay clicks and its LED lights; COM-NO beeps.
   With IN open, COM-NC beeps instead. If it switches the other way round, the module is low-level trigger:
   change the module (or the firmware polarity).

## G3. 9704 power and data cable

The 9704 gets its 5 V from the XL4015, not from the Pi's USB port. Powering it from the Pi caused brown-out
reboots on the bench. Data still goes over USB to the Pi.

1. Cut a USB-A to USB-C cable about 10 cm from the USB-C end.
2. Identify the 4 wires (usually red = 5 V, black = GND, white = D−, green = D+); check with continuity from the
   plug pins if the colours differ.
3. Join white to white and green to green; join black to black and add a black wire to XL4015 OUT−.
4. On the **Pi side** (USB-A end), cut the red wire short and insulate it on its own.
5. On the **9704 side** (USB-C end), solder the red wire to a red wire going to XL4015 OUT+.
6. Check: the USB-A 5 V pin does **not** beep to the USB-C 5 V pin; the two GND pins do beep.

Fallback if the split cable gives trouble: the 9704's 16-pin header also takes a 5 V supply (4.0 to 5.3 V per
the build notes; check the Ground Control documentation).

## G4. Set the XL4015 (nothing on its output)

1. Feed the XL4015 input from a 12 V bench supply, or from the Pi pack (fuse in, relay held on by touching IN to
   VCC with the RAK pack on the relay module).
2. Turn the **CC** trimmer fully clockwise (multi-turn, 20+ turns: on these boards clockwise = more).
3. Turn the **CV** trimmer until the output reads **5.2 V** (5.15 to 5.25 V), stable for 30 s.
4. Disconnect the input. Put a dab of paint on both trimmers.

5.2 V rather than 5.1 V: at 5.1 V the Pi showed an under-voltage event at boot on the battery chain. Never adjust
the XL4015 with the Pi or the 9704 connected.

## G5. Pi power lead

1. From XL4015 OUT+: 2 short red wires (≥ 20 AWG, ≤ 15 cm) to a male XT30 +; from OUT−: 2 black wires to −.
2. Pi side: a female XT30 with 2 red Dupont leads for pins 2 and 4 and 2 black ones for pins 6 and 14.
3. Power the buck again and measure at the Dupont plugs: **+5.2 V**, red to black.
4. Power off, then push the plugs onto pins 2, 4, 6 and 14. Count twice: 5 V on a wrong pin can destroy the Pi.

## G6. Flash the RAK

Build and flash as in [firmware/gateway-rak3172/README.md](../../firmware/gateway-rak3172/README.md)
(Arduino IDE, RAKwireless RUI3 board package 4.3.0, board "WisDuo RAK3172 Evaluation Board"). Remember rule 7:
if you flash from the Pi over its UART, the Pi must run from its own USB-C supply, not through the relay.

## G7. Bench test (outside the box)

1. Both antennas on; the Iridium antenna outdoors or at a window with sky.
2. The 9704 split cable into a Pi USB-A port.
3. Fuse **out**. Snap on the 4 x 8 AA holders.
4. Plug in the RAK XT30. Within a few seconds the relay module clicks: at boot the RAK switches the Pi side on
   (with a 5 min timeout).
5. Fit the T3A fuse. The Pi's red LED comes on and its green LED flickers. The XL4015 must not get hot.
6. Measure Pi pin 2 to pin 6 while the Pi boots: at least **5.0 V**.
7. Software checks (with a keyboard and screen, or over SSH through Ethernet: an Ethernet cable puts the Pi in
   maintenance mode, so it does not send `BYE` and halt; see [setup/gateway-pi.md](../setup/gateway-pi.md)):

   | Check | Expected |
   |---|---|
   | `vcgencmd get_throttled` | `throttled=0x0` (no under-voltage) |
   | `ls /dev/serial/by-id/` | an `usb-FTDI...` entry: the 9704 is on USB |
   | `ST` sent to the RAK on `/dev/serial0` | `PM,ST,gateway=<id>,...,pi=1,...,period_min=60,...,rate_min=10,...,relays=<n>` |
   | `RL` sent to the RAK | one `PM,RELAY,<id>,<hops>,<rssi>,...` line per relay heard, then `PM,RLEND,<n>` |

   After power-on the RAK ignores the UART and prints nothing for 6 s (the Pi's UART carries noise while it
   boots).

## G8. Install in the box

Box ready (leak-tested, painted, glue seal cured): see [enclosures.md](enclosures.md). Unplug everything first:
fuse out, RAK XT30 out, snaps off.

1. **RockBLOCK 9704:** push it onto its 2 rails and bottom ledge (left, above the battery bay), shield towards
   the back wall, SMA down, USB-C up. Glue it to the rails.
2. **Iridium cable:** from outside, feed the plug up through the 13 mm floor hole, screw it onto the 9704 SMA by
   hand. Tape the hole outside, fill the glue cup inside, let it cure. Outside, keep the bend radius above 3 cm.
3. **RAK3272S:** lower it onto the floor pocket at the front of the left strip, SMA through the 10 mm hole, back
   against the printed rest, pins facing the lid. Antenna or cap on from outside; tub upright on blocks; epoxy the
   pocket; a glue dab between board and rest.
4. **XL4015 and relay module:** glue them on their rails above the battery bay, terminals and trimmers facing
   the lid.
5. **Pi:** on the 4 standoffs at the top, USB/Ethernet edge to the right, SD-card edge to the left; 4 x M2 screws.
6. Plug in the 9704 USB cable and coil the spare length in front of the Pi. Re-fit all Dupont plugs; a dab of hot
   glue on each group.
7. **Battery bay:** stand the 4 x 8 AA holders on the floor, cells vertical, snaps on top, pushed to the back wall.
   The ramp at the front stops them. Lay the fuse holder in front of the ramp, tied to the battery leads.
8. **Lid:** glue the RAK's 2 x 2 AA holders inside the lid, open side into the box (close the lid dry first to check
   they clear the Pi and its USB plug).

## G9. First power-up in the field

Power-on order: antennas on (Iridium antenna with open sky) → fuse out → snap on the 4 Pi packs (12 to 13 V at
the fuse holder) → plug in the RAK XT30 (relay clicks) → fit the fuse (the Pi boots).

Power-off order: fuse out → RAK XT30 out → snaps off.

The first cycle after the RAK's batteries are plugged in is an **installation check**: the Pi always sends a
message (a short "gateway alive" if there are no tag records), shows the Iridium result on its green ACT LED
(fast blink = sending, solid = sent, slow blink = failed) and flashes its red PWR LED once per relay heard. Details,
and how to site the relays with their own LEDs: [operations/installation.md](../operations/installation.md).

Close the box (silica gel in, lid screwed down without washers, crosswise) only after this check passes.

## Known issues

- **Relay coil on the RAK pack.** The Songle SRD-03VDC coil draws about 110 to 120 mA and needs at least 2.25 V
  to pull in. Fed from the RAK's 4 x AA pack, it shortens that pack's life to an estimated **~5 days** and fails
  once the cells sag. For the ~3-week target, either replace the relay module with a **high-side P-MOSFET switch**
  driven from PA4, or feed the coil from the big pack (for example a 5 V or 12 V relay module whose coil is
  powered from the Pi pack, with the RAK only driving its input). Neither has been built and tested yet. See
  [power-budget.md](../power-budget.md).
- **RAK clock.** The RAK loses its UTC time when its pack is unplugged. Set it again by hand with `TIME,<unix s>` from a trusted clock
  ([maintenance.md](../operations/maintenance.md)); the Pi does not do this, and its own clock is not trustworthy after a cold boot.
- **No listen-before-talk on the gateway:** the gateway radio does not check the channel before it transmits.
- **9704 on USB:** if `/dev/serial/by-id/usb-FTDI*` is missing, check the split cable and the 9704's 5 V before
  suspecting the software.
- The RAK3272S, the shields and the antennas are 915 MHz parts. An 868 MHz version is planned but not
  implemented ([regulatory.md](../regulatory.md), [roadmap.md](../roadmap.md)).

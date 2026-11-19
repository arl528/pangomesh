# Building a relay

A relay is an ST Nucleo-L476RG board with a Semtech SX1262 LoRa shield on top, powered by 6 AA cells. It
listens all the time, forwards tag beacons towards the gateway and rebroadcasts the gateway's tree beacon so
relays further out can join. Protocol details: [mesh-protocol.md](../mesh-protocol.md). Firmware:
[firmware/relay-nucleo/README.md](../../firmware/relay-nucleo/README.md).

Status (Nov 2026): two relays have been built and tested without enclosures, on the bench and in the
November 2026 outdoor test. None has yet been mounted in a printed box: the box steps come from the CAD, not
from a finished build.

Figures: [front view](../figures/relay_1_front.svg), [section](../figures/relay_2_section.svg),
[lid](../figures/relay_3_lid.svg), [wiring](../figures/relay_4_wiring.svg).

![Relay wiring](../figures/relay_4_wiring.svg)

The relay figures were drawn before the install LED existed: the LED on PC8 (step R3) is not in them.

## Parts (one relay)

| Qty | Part | Notes |
|---|---|---|
| 1 | ST Nucleo-L476RG (MB1136, Nucleo-64) | solder bridges SB2 and SB12 removed (step R1) |
| 1 | Semtech SX1262MB2CAS shield (SX126xMB2xAS family) | 915 MHz-matched; plugs onto the Arduino header |
| 1 | 915 MHz whip antenna, SMA male | never run the radio without an antenna |
| 3 | 2 x AA battery holder with leads (2 cells in series, ~58.5 x 32.4 x 14.6 mm) | wired in parallel = 2S3P |
| 6 | AA alkaline cells, fresh, one pack | **never lithium AA**: ~1.8 V per cell fresh puts 3.6 V on the 3.3 V rail |
| 1 | XT30 connector pair | battery plug, so the lid comes off |
| 2 | female Dupont jumper leads | onto the CN7 pins |
| 1 | red 3 mm or 5 mm LED + 270 Ω resistor | install LED on PC8 |
| 1 | relay box (printed tub + lid) and its hardware | [enclosures.md](enclosures.md) |

Tools: soldering iron, solder wick, multimeter (DC volts, continuity, DC mA), heat-shrink, hot glue, a
computer with PlatformIO, a mini-B USB cable.

## Pins used (from the code)

Shield on the Arduino header (`firmware/common/pm_nucleo_radio.h`, Semtech/Mbed pin map):

| Signal | Nucleo pin | Notes |
|---|---|---|
| NSS (SPI chip select) | D7 | |
| DIO1 (IRQ) | D5 | RX done, TX done and CAD done |
| RESET | A0 | |
| BUSY | D3 | |
| ANT_SW | D8 | powers the shield's RF switch; DIO2 drives TX/RX |
| FREQ_SEL | A1 | read at boot: low = 915 MHz-matched board |
| DEV_SEL | A2 | read at boot: low = SX1262 |
| XTAL_SEL | A3 | read at boot: low = TCXO, high = crystal |
| SPI SCK / MISO / MOSI | D13 / D12 / D11 | standard Arduino SPI |

Other pins (`firmware/relay-nucleo/src/main.cpp`, this guide):

| Function | Pin | Notes |
|---|---|---|
| Install LED | PC8 = morpho CN10 pin 2 | active high: PC8 → 270 Ω → LED anode, LED cathode → GND. The on-board LD2 (PA5) cannot be used: PA5 is SPI SCK. |
| Battery + | CN7 pin 16 (3V3) | **not** CN7 pin 18 (+5 V) next to it, and not pin 24 (VIN) |
| Battery − | CN7 pin 20 (GND) | |
| Serial console | ST-LINK virtual COM port over the mini-B USB, 115200 baud | |

## R1. Prepare the Nucleo (remove SB2 and SB12)

The batteries feed the board's 3V3 rail directly. Following ST's user manual UM1724 (section on supplying the
board from an external 3V3), solder bridges **SB2** (output of the on-board 3.3 V regulator to the 3V3 rail) and
**SB12** (ST-LINK reset to the target NRST) must be removed. Then 3V3 fed from the batteries does not
back-power the ST-LINK half and the regulator is out of the path.

1. Take the shield off. Find SB2 and SB12 using the board layout figures in UM1724 for your board revision.
   Their position differs between revisions: take a clear photo of both sides first.
2. Remove each bridge with the iron and solder wick. Leave the pads open. (Reversible: a blob of solder closes
   them again.)
3. Check: plug the bare Nucleo into USB. Measure CN6 3V3 to GND: about **0 V** (it was 3.3 V before).

After this change:

- USB powers only the ST-LINK half. **The batteries must be connected for the board to run**, also while you
  flash or debug over USB. Rule: **batteries in, then USB.**
- Without batteries the board stays off, even with USB plugged in.

## R2. Flash the firmware

See [firmware/relay-nucleo/README.md](../../firmware/relay-nucleo/README.md) for the build. In short, with
PlatformIO (`ststm32`, Arduino framework, RadioLib 7.8.1) from `firmware/relay-nucleo/`:

```sh
pio run -t upload        # over the Nucleo's ST-LINK (batteries connected, see R1)
```

Alternative: build `firmware.bin` and copy it to the `NOD_L476RG` USB drive the ST-LINK shows. The copy has
worked if no `FAIL.TXT` appears on the drive.

## R3. Install LED

Solder a 270 Ω resistor to the anode (long leg) of a red LED and insulate it. Put a female Dupont on the free
resistor end and one on the cathode.

| From | To |
|---|---|
| resistor end | CN10 pin 2 (PC8) |
| LED cathode | any GND pin (e.g. CN10 pin 20 or CN7 pin 20) |

With ~3 V and a red LED this draws about 4 mA while lit. The LED only works during the first hour after
power-up, so it costs almost nothing.

## R4. Battery pack (2S3P)

Each 2 x AA holder puts its 2 cells in series (about 3 V). Join the 3 holders **in parallel**: all reds together,
all blacks together.

1. With **no cells** in the holders, solder the 3 red leads together and the 3 black leads together.
2. Solder the reds to the **+** contact of a female XT30 and the blacks to **−**. Heat-shrink both.
3. Make the board lead: a male XT30 with a short red and black wire, each ending in a female Dupont.
4. Continuity check: red must not beep to black on either side.
5. Fit the cells. Each holder reads **3.0 to 3.3 V** and the three agree within **0.1 V**. If not, find the
   wrong or weak cell.
6. Check the beep test first: the pin you chose as 3V3 beeps to CN6 3V3, the GND pin beeps to CN6 GND.
7. Red Dupont on **CN7 pin 16 (3V3)**, black on **CN7 pin 20 (GND)**.

There is no regulator and no diode. The STM32L476 runs down to 1.71 V and the SX1262 down to 1.8 V, so the
cells can be used down to about 0.9 V each.

**Battery sense is not implemented.** The relay reports `vbat = 0` in its DATA frames (the code has a stub that
returns 0). You cannot read the relay battery remotely yet: replace the cells on a schedule
(see [power-budget.md](../power-budget.md)).

## R5. Bench test (before anything is glued)

1. Screw the antenna on the shield's SMA.
2. Plug in the battery XT30. The install LED lights for 2 s as a self-test. If it stays on, the radio did not
   start (see the serial output).
3. Plug the USB in (batteries first) and open the serial port at 115200 baud. Expected:

   ```
   PM,BOOT,relay,<id>,fw=pangomesh-step2,shield freq_sel=<n> (915) dev_sel=<n> (SX1262) osc=XTAL
   PM,CFG,freq=916000000,sf=10,bw=125,cr=4/5,pre=8,sync=3444,pwr=14,rx=0
   ```

   `<id>` is the relay's 4-digit hex ID, derived from the MCU's unique ID. Write it on a label on the board.
   `PM,ERR,radio begin ...` means the shield is not seated on the header.
4. Optional current check: multimeter on DC mA in series with the red wire. Expect roughly 10 to 30 mA
   (no MCU sleep in this firmware). Over 100 mA: disconnect and look for a fault.
5. With the gateway running (it beacons every 10 s during its first hour), type `ST` within a minute or so.
   Expected: `PM,ST,relay=<id>,parent=<gateway id>,hops=1,...,led=on`. `parent=...(lost)` means no gateway
   beacon heard lately.
6. Watch the install LED (every 3 s during the first hour):

   | LED | Meaning |
   |---|---|
   | 3 short flashes | parent beacon SNR ≥ 0 dB (good) |
   | 2 short flashes | SNR ≥ −8 dB (ok) |
   | 1 short flash | weaker (move closer) |
   | one long flash | no parent beacon heard lately |

   `LED,<min>` (0 to 240) restarts the LED window for that many minutes; `LED,0` switches it off.

Other serial commands: `ST`, `PWR,<dBm>`, `PARENT,<hex id>` / `PARENT,AUTO`, `IGNORE,<hex id>` /
`IGNORE,NONE` (bench tests of multi-hop routing on one desk).

Unplug USB, then the XT30, and take the cells out before step R6.

## R6. Mount in the box

The box must be printed, leak-tested, painted and have its cured glue seal ([enclosures.md](enclosures.md)).

1. Lay the tub on its back wall, floor towards you.
2. Hold the Nucleo + shield stack with the **USB end up** and the components facing you, the shield's SMA
   pointing at the floor.
3. Lower it onto the 3 standoffs and slide it towards the floor until the SMA enters the floor pocket and its
   thread comes out through the 10 mm hole (about 5 mm of thread outside). The bottom standoff is only a rest
   under the shield.
4. Fix it with 2 M3 screws in the upper standoffs (length to confirm). Tighten gently: the PCB must not bend.
5. Screw the antenna (or an SMA cap) on from outside.
6. Stand the tub floor-down on two blocks so the antenna hangs free. Fill the pocket round the SMA flange with
   2-part epoxy, up to the top of the flange. Keep epoxy off the shield parts. Let it cure without moving the
   tub. After this the board only comes out by cutting the epoxy.
7. Close the lid dry (no screws) with the 3 holders held in place, to check they clear the board, the USB plug
   and the Dupont leads. Then glue the holders inside the lid, open side into the box, stacked about 1.5 mm
   apart (positions to confirm). Zip-tie the leads so the XT30 reaches the board lead without pulling.
8. Put the Dupont plugs back on CN7-16, CN7-20 and the LED pins. A dab of hot glue holds them.
9. Fit the cells and plug in the XT30. Check the LED and the gateway's relay list (`RL` on the gateway, see
   [gateway.md](gateway.md)).
10. Silica gel bag in. Screw the lid down without washers, crosswise, until the glue bead is evenly squeezed.

## Siting

Power the gateway first. During its first hour it sends its tree beacon every 10 s. Carry the relay out with
its LED in view and place it where it still shows **2 flashes**. Relays further out site against the relay they
will join, in the same way. Details: [operations/installation.md](../operations/installation.md).

## Known limitations

- **No MCU sleep:** the relay firmware runs a busy loop with the receiver always on. See
  [power-budget.md](../power-budget.md) for what that means for battery life.
- **No battery sense:** `vbat` is reported as 0.
- The shields are 915 MHz-matched boards. An 868 MHz deployment needs 868 MHz-matched hardware and a
  firmware change (not implemented; see [regulatory.md](../regulatory.md) and [roadmap.md](../roadmap.md)).

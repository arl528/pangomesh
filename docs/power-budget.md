# Power budget

How long each node runs on its batteries, with the arithmetic and every assumption written out.

**Almost everything on this page is an estimate from datasheets and design notes, not a measurement.** Each
figure is marked **(est.)** or **(measured)**. No battery pack has yet been run flat in the field. Please
replace these numbers with measurements (a power profiler for the radios and tags, a logging USB/DC meter for the
Pi side) before planning a deployment.

## Summary

| Node | Pack | Average load (est.) | Runtime (est.) |
|---|---|---|---|
| Gateway, Pi side (Pi 4 + RockBLOCK 9704), wake every 60 min | 32 x AA (4 x 8S) | ~2.8 Wh/day at 5 V | **~3 weeks** (10 to 32 days depending on time awake per wake) |
| Gateway, radio side (RAK3172 + relay module coil) | 4 x AA (2S2P) | ~5 mA + coil | **~5 days** with the relay coil on this pack; ~40 days without it |
| Relay (Nucleo-L476RG + SX1262, no MCU sleep) | 6 x AA (2S3P) | ~16 mA | **~3 weeks** (10 to 30 days for 30 to 10 mA) |
| Example tag (GasCap LP firmware) | 1 x 3.6 V 2400 mAh LiSOCl2 AA | ~66 mAh/day | **~31 days** (2040 mAh usable) |

## Common assumptions: alkaline AA

| Quantity | Value | Basis |
|---|---|---|
| Capacity per AA at low current (~25 mA) to 1.0 V/cell | ~2.5 Ah | Energizer E91-class datasheet (est.) |
| Capacity per AA at 0.1 to 0.4 A pulses to 1.1 V/cell | ~2.0 Ah | same (est.) |
| Average voltage over the discharge | ~1.25 V/cell | (est.) |
| Cells in one pack | fresh, same brand and date code, replaced together | packs are wired in parallel |

Never use lithium AA cells in the relays or the RAK pack: about 1.8 V per cell fresh puts ~3.6 V on 3.3 V parts.

## Gateway, Pi side

The Pi 4 and the 9704 are switched off between wakes. The RAK switches them on every `PERIOD` minutes (default
60). The Pi collects, sends one Iridium message, sends `BYE` and halts; the RAK cuts the power 20 s after `BYE`,
or at the latest 5 min after the wake.

Assumptions:

| Quantity | Value | Basis |
|---|---|---|
| Pi 4 + 9704 power while on | ~3.5 W | design notes (est.) |
| Time on per wake (boot to power cut) | ~2 min | design notes (est.). Iridium sends took 10 to 17 s in the Nov 2026 outdoor test **(measured)**; boot and shutdown are not measured. |
| Buck converter (XL4015) efficiency | ~85 % | (est.) |
| Pack energy, 32 x AA | 32 x 2.0 Ah x 1.25 V = **80 Wh** | |
| Energy at 5 V after the buck | 80 Wh x 0.85 = **68 Wh** | |

Per day at one wake per hour:

```
24 wakes/day x (2 min / 60) h x 3.5 W = 2.8 Wh/day at 5 V
68 Wh / 2.8 Wh/day = 24 days  (about 3.5 weeks; "~3 weeks" with margin)
```

Sensitivity to the time awake per wake (60-min period):

| Time on per wake | Wh/day at 5 V | Runtime |
|---|---|---|
| 1.5 min | 2.1 | ~32 days |
| **2 min** | **2.8** | **~24 days** |
| 3 min | 4.2 | ~16 days |
| 5 min (every wake hits the RAK's hard power cut) | 7.0 | ~10 days |

Wake every 30 min instead of 60: twice the energy, half the runtime. Waiting for a satellite is the main risk: if
the antenna has a poor sky view, the 9704 may wait minutes for a pass. The Pi software caps its waits and keeps
unsent records for the next wake, so a bad pass costs energy but loses no data.

The first cycle after the batteries go in (the installation check, [operations/installation.md](operations/installation.md))
is longer, up to ~4.5 min. It happens once.

## Gateway, radio side

The RAK3272S runs from its own 4 x AA pack (2 strings of 2 in parallel) and is always on. In the current build,
the same pack also feeds the relay module that switches the Pi side.

| Quantity | Value | Basis |
|---|---|---|
| RAK3172 average, receiver always on | ~5 mA (~120 mAh/day) | design notes (est.) |
| Relay coil (Songle SRD-03VDC) while the Pi is on | ~110 to 120 mA | relay datasheet + bench notes |
| Coil pull-in voltage | must be ≥ 2.25 V | relay datasheet |
| Pi on-time per day | 24 x (2 min + 20 s) ≈ 56 min | as above (est.) |
| Pack capacity, 2 strings | ~5 Ah to 1.0 V/cell (2.0 V); much less is usable above 2.25 V (1.125 V/cell) | (est.) |

Without the relay coil:

```
5 Ah / 0.12 Ah/day ≈ 40 days
```

With the relay coil:

```
coil:  0.115 A x 0.93 h/day ≈ 107 mAh/day
total: 120 + 107 ≈ 230 mAh/day (plus any always-on LED or standby current of the relay module board)
```

The coil does two things to this pack: it roughly doubles the daily draw, and it stops working once the
loaded pack falls below 2.25 V, long before the cells are empty. The project's working figure is **~5 days**
for this configuration (est.). The plain arithmetic above gives 6 to 15 days depending on how much capacity is
left above 2.25 V and on the module's own LED current. The gap shows how uncertain these inputs are: **measure
it.**

To reach ~3 weeks on the radio side, take the coil off this pack:

- replace the relay module with a high-side P-MOSFET load switch in the Pi pack's + line, driven from PA4
  (microamps of drive current), or
- power the switching element from the big Pi pack, with PA4 only driving its input.

Neither has been built and tested yet ([build/gateway.md](build/gateway.md), "Known issues").

## Relay

The relay firmware keeps the SX1262 receiver on all the time (tag beacons arrive at random times) and runs the
STM32 in a busy loop. MCU sleep between packets is not implemented.

| Consumer | Current | Basis |
|---|---|---|
| SX1262 receive, boosted gain | ~5.3 mA | datasheet (est.) |
| STM32L476 busy loop at 80 MHz | ~10 mA | datasheet (est.) |
| Transmit (14 dBm, DATA frames + beacon rebroadcasts, ~1-2 frames/min) | ~0.5 mA average | (est.) |
| ST-LINK half | 0 (unpowered: SB2/SB12 removed) | |
| Install LED, first hour only | < 5 mAh once | ~4 mA at a low duty cycle |
| **Total** | **~16 mA** at ~3 V | (est.) |

```
Pack: 3 strings x 2.5 Ah = 7.5 Ah (to 1.0 V/cell; the board runs down to ~1.8 V, 0.9 V/cell)
7.5 Ah / 16 mA = 470 h ≈ 20 days
```

The build guide expects 10 to 30 mA on a bench meter; that range gives about 10 to 31 days. With MCU sleep
(STOP2 between packets, not implemented) the estimate drops to ~6 mA, about 7 weeks on the same pack.

**Battery sense is not implemented on the relay:** it reports `vbat = 0`, so its battery state cannot be read
remotely. Replace relay cells on a fixed schedule until it is.

## Example tag (GasCap low-power firmware)

The tag is not part of PangoMesh: any device sending the beacon works. This section shows the budget of the one
example in `firmware/tag-example-gascap-lp/` (a CMWX1ZZABZ STM32L082 + SX1276 module with GNSS, on a 3.6 V
2400 mAh LiSOCl2 AA cell; 85 % usable = 2040 mAh). All values are datasheet estimates for a tag at rest with
sky view; nothing was measured.

The original firmware left the SX1276 in standby (with its TCXO powered) between receive windows. The LP build
puts the radio to sleep instead; the behaviour is otherwise identical.

| Consumer | Original (mAh/day) | LP build (mAh/day) | Arithmetic |
|---|---|---|---|
| Radio standby + TCXO between windows | 61.5 | 0.02 | 3.1 mA x 71,466 s/day (original) |
| Radio restart before each window | - | 0.22 | ~3 mA x 6 ms x 43,200 windows |
| Receive windows, 300 ms every 2 s | 46.8 | 46.8 | 13 mA x 0.3 s x 43,200 |
| Receiver left on after each beacon (mean 1 s) | 5.2 | 5.2 | 13 mA x 1 s x 1,440 |
| Beacon TX, 24 B, SF10/BW125, 14 dBm, 370.7 ms on air, every 60 ± 10 s | 7.0 | 7.0 | 47 mA x 0.371 s x 1,440 |
| GNSS hot fix, hourly at rest (~20 s at ~31.5 mA) | 4.2 | 4.2 | 31.5 mA x 20 s x 24 |
| MCU wakes, sensors, sleep floor, flash, LEDs | ~1.3 | ~1.3 | |
| Optional data-download mode of the GasCap firmware (another project's feature), assumed once a week | 1.1 | 1.1 | |
| **Total** | **~127** (5.3 mA average) | **~66** (2.7 mA average) | |
| **Life on 2040 / 2400 mAh** | **~16 / ~19 days** | **~31 / ~36 days** | |

In the LP build the receive windows dominate (~71 %). Going further means changing behaviour (channel-activity
detection instead of receive windows, shorter or sparser windows, a longer beacon period); not done.

Beacon period matters little here: each beacon costs 47 mA x 0.371 s ≈ 17 mAs of transmit plus the receive tail
after it, so beaconing every 2 min instead of every 1 min saves only ~6 mAh/day.

The biggest uncertainties are the standby + TCXO current (1.5 to 3.3 mA; affects the original firmware only), the
GNSS on-time per fix (5 to 75 s), and how much of the LiSOCl2 capacity is usable under 47 mA pulses and in the
cold. A tag without sky view keeps its GNSS on and lasts only a few days in either build.

## What to measure first

1. Gateway Pi side: energy per wake cycle from the pack (logging DC meter between pack and buck), over a day.
2. Gateway radio side: RAK pack current with the Pi off and with the coil energised; the pack voltage when the
   relay stops pulling in.
3. Relay: average current at 3.0 V and at 2.2 V, and whether TX at 14 dBm is still clean at the low end.
4. Tag: power-profiler capture at rest (receive windows, beacon pulses, the sleep floor).

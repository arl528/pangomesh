# Roadmap

What is planned, roughly in order of priority. Nothing here is implemented yet unless stated.

## Before a field deployment

| Item | Why | Notes |
|---|---|---|
| **EU 863-870 MHz version** (Nigeria) | The 916 MHz US setting cannot be used there | Mesh, tag beacons and tree beacons on 869.525 MHz (BW 125 kHz, inside the 869.40-869.65 MHz sub-band), 14 dBm. One shared channel table in `pm_proto.h` selected at build time; 868 MHz antennas on every node; tags rebuilt for the same channel. Needs a **duty-cycle guard** in the relay and the gateway (airtime counted per hour, frames held in the queue when the budget is used): see [regulatory.md](regulatory.md). Nigerian (NCC) rules to be verified |
| **MOSFET switch for the Pi** | The relay module's coil drains the gateway radio's 4 AA pack in about 5 days | A high-side P-MOSFET driven from `PI_EN` (PA4), or a coil fed from the 32 AA pack. Target: radio pack lasts as long as the Pi pack (about 3 weeks). See [power-budget.md](power-budget.md) |
| **Print and test the enclosures** | Designed and sliced, never printed | Print in PETG, check fits listed in [build/enclosures.md](build/enclosures.md), water test, antenna placement |
| **Multi-week battery test** | All battery-life figures are estimates | Gateway and relays on their packs, field settings (wake 60 min, `RATE` 10) |
| **Forest and multi-hop test** | Only one urban test with one relay so far | Several relays in a chain, range under canopy, tag on a moving carrier |

## Firmware and software

- Relay battery voltage measurement (DATA frames carry `vbat` = 0 today).
- Relay low-power mode (MCU sleep between receptions; the radio can stay in receive).
- Listen-before-talk (CAD) for gateway beacons and ACKs, and for relay ACKs and beacon rebroadcasts.
- `run_cycle.sh`: when the time backstop kills a cycle, still send `BYE` to the gateway radio so the Pi is switched off promptly.
- Use the FTDI by-id port detection of `pm_gateway.py` in the RockBLOCK test scripts as well.
- Keep the gateway radio's UTC across battery changes (a small RTC or a GNSS time source), so `TIME` is not needed after each reset.
- Test the Cloudloop API poller (`server/cloudloop_poll.py`) against the real API (the webhook path is tested).
- Per-user roles on the website (today one shared team role).
- Optional authentication or encryption of mesh frames, if the threat model of a site needs it ([SECURITY.md](../SECURITY.md)).
- A receive-only "camp listener" (a small LoRa board with a display that shows the gateway, relays and tags it hears) for checks on site.

## Open questions

- US operation: check which FCC Part 15 rule a fixed-channel 125 kHz LoRa link at 14 dBm falls under before any US deployment ([regulatory.md](regulatory.md)).
- Iridium costs at scale, and whether a lower `RATE` (e.g. 30 min) is enough for the research questions ([costs.md](costs.md)).
- Public-view rules per species and site ([SECURITY.md](../SECURITY.md)).

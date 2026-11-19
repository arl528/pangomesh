# Bill of materials

Parts for one **relay** and one **gateway**, as built for the November 2026 tests. A minimal network is one
gateway plus as many relays as the site needs (the bench tests used two relays, the November 2026 outdoor test one).

**Tags are not in this list.** A tag is any LoRa device that sends the 24-byte PangoMesh beacon
([beacon-format.md](../beacon-format.md)). The GasCap low-power firmware in `firmware/tag-example-gascap-lp/` is one
example implementation for one specific board.

**Prices are rough planning figures (approx., Nov 2026, USD), not quotes.** The AA cell prices and the Iridium
airtime come from prices seen by the project in Oct to Nov 2026; the other figures are typical single-unit list
prices and vary a lot between suppliers and countries. Check before ordering. Shipping, tax and tools are not
included.

Source types used below:

- **distributor**: a large electronics distributor (catalogue part numbers, datasheets);
- **maker retailer**: a hobby/maker electronics shop or online marketplace;
- **manufacturer**: bought from the maker or its authorised resellers;
- **hardware store**: local DIY / hardware store.

## Relay (per relay)

| Qty | Part | Manufacturer / part number | Source type | Approx. unit price | Notes |
|---|---|---|---|---|---|
| 1 | MCU board | ST NUCLEO-L476RG (MB1136) | distributor | $15 | solder bridges SB2 + SB12 removed ([build/relay.md](../build/relay.md)) |
| 1 | LoRa shield, 915 MHz-matched | Semtech SX1262MB2CAS (SX126xMB2xAS family) | distributor | $35 | an 868 MHz deployment needs 868-matched hardware |
| 1 | LoRa antenna, 915 MHz, SMA male, ~170-200 mm whip | any | distributor / maker retailer | $8 | |
| 3 | 2 x AA holder with leads (~58.5 x 32.4 x 14.6 mm) | any | maker retailer | $1 | the box lid is laid out for this size |
| 6 | AA alkaline cell | any, one pack, same date code | any | $0.45-0.80 | never lithium AA |
| 1 | XT30 connector pair | Amass XT30 or equivalent | maker retailer | $1 | |
| 2 | female Dupont jumper leads | | maker retailer | $0.10 | |
| 1 | red LED + 270 Ω resistor | any | distributor | $0.30 | install LED on PC8 |
| 1 | printed relay tub + lid | `hardware/enclosures/` | your printer | ~$7 | ~308 g PETG at ~$22/kg |
| 6 | M3 heat-set inserts (4.0 mm hole) | | maker retailer | $0.10 | |
| 4 + 2 | M3 screws, stainless (lid; Nucleo) | | hardware store | $0.15 | lengths to confirm ([build/enclosures.md](../build/enclosures.md)) |
| 4 | M3 washers (only while the seal cures) | | hardware store | $0.05 | reusable |
| - | flexible adhesive (seal bead), 2-part epoxy, glue/VHB | | hardware store | ~$5 share | |
| 1 | 25 mm cam-buckle strap, ~1.8 m | | hardware store | $4 | |
| 1 | silica gel bag, 5 g | | any | $0.20 | |
| - | plastic primer + camouflage spray | | hardware store | ~$4 share | no metallic paint |
| | **Relay total** | | | **~$90** | |

## Gateway

| Qty | Part | Manufacturer / part number | Source type | Approx. unit price | Notes |
|---|---|---|---|---|---|
| 1 | LoRa radio breakout | RAKwireless RAK3272S (RAK3172 module), SMA option, pins soldered | manufacturer / distributor | $15 | |
| 1 | LoRa antenna, 915 MHz, SMA male | any | distributor / maker retailer | $8 | |
| 1 | single-board computer | Raspberry Pi 4 Model B (any RAM size; not measured which is needed) | distributor / maker retailer | $45-55 | |
| 1 | microSD card, 16-32 GB | any endurance-rated card | any | $8 | |
| 1 | Iridium modem | Ground Control RockBLOCK 9704, SMA variant | manufacturer | ~$300-400 (check) | the largest single cost |
| 1 | Iridium antenna | e.g. the Ground Control 9704 helical antenna (Maxtena) | manufacturer | ~$50 | needs open sky |
| 1 | antenna cable, LMR-240, SMA, 1 m (the maximum allowed) | Ground Control or equivalent | manufacturer | ~$35 | plus an SMA F-F adapter if your antenna needs one (~$5) |
| 1 | USB-A to USB-C cable | any | any | $5 | cut into the "split" 9704 cable |
| 1 | 5 V buck converter, 5 A, CV + CC | XL4015 module | maker retailer | $5 | set to ~5.2 V |
| 1 | relay module, 3 V coil, high-level trigger, VCC/IN/GND + NO/COM/NC | Songle SRD-03VDC-SL-C on a module board | maker retailer | $4 | see the open issue below |
| 1 | inline 5 x 20 mm fuse holder | any | hardware store / maker retailer | $3 | |
| 2 | fuse, 5 x 20 mm, slow-blow T3A | e.g. Littelfuse 218 series (time-lag), 3 A | distributor | $0.50 | 1 fitted, 1 spare |
| 4 | 8 x AA holder, 2 layers of 4, 9 V snap (~64 x 61 x 32 mm max) | any | maker retailer | $3 | must fit the 64 mm deep bay |
| 2 | 2 x AA holder with leads | any | maker retailer | $1 | RAK pack |
| 36 | AA alkaline cells (32 Pi pack + 4 RAK pack) | one pack, same date code | any | $0.45-0.80 | ~$16-29 per set |
| 1 | 1 kΩ resistor, 1/4 W | any | distributor | $0.10 | RAK TX → Pi RX |
| 3 | XT30 connector pairs | | maker retailer | $1 | |
| ~2 m | 20 AWG wire, red + black | | any | $3 | |
| ~8 | female Dupont jumper leads | | maker retailer | $0.10 | |
| 1 | printed gateway tub + lid | `hardware/enclosures/` | your printer | ~$17 | ~756 g PETG |
| 8 | M3 heat-set inserts | | maker retailer | $0.10 | |
| 4 | M2 heat-set inserts (3.0 mm hole) | | maker retailer | $0.10 | Pi standoffs |
| 8 + 4 | M3 lid screws; M2 Pi screws | | hardware store | $0.15 | lengths to confirm |
| 8 | M3 washers (seal curing) | | hardware store | $0.05 | |
| - | flexible adhesive, 2-part epoxy, glue/VHB, zip ties, self-fusing silicone tape | | hardware store | ~$10 share | |
| 1-2 | 25 mm cam-buckle strap | | hardware store | $4 | |
| 2 | silica gel bag, 5 g | | any | $0.20 | |
| - | plastic primer + camouflage spray | | hardware store | ~$4 share | |
| | **Gateway total (hardware)** | | | **~$600-700** | dominated by the 9704 |

### Planned alternative switch (not built yet)

The relay module's coil drains the RAK's small pack ([power-budget.md](../power-budget.md)). The planned fix is a
high-side P-MOSFET load switch in the + line of the Pi pack, driven from PA4 through a small NPN or N-MOSFET,
with a gate pull-up to the pack +. Part choice and values are not fixed; budget about $2-5. Whatever you use must
switch the **+ line** (see [build/gateway.md](../build/gateway.md), "Power path").

## Running costs

| Item | Approx. cost | Source |
|---|---|---|
| Iridium airtime, prepaid IMT (Ground Control) | ~$0.45 per 1,000 B in the 64,000 B / $29 pack (bigger packs are cheaper per byte) | price list seen Nov 2026 |
| Iridium line rental | ~$15 per modem per month | same |
| AA cells, gateway | 36 cells per swap; Pi pack ~every 3 weeks, RAK pack more often until the switch issue is fixed | [power-budget.md](../power-budget.md) |
| AA cells, relay | 6 cells per swap | [power-budget.md](../power-budget.md) |

Message sizes are in [uplink-format.md](../uplink-format.md); airtime cost per day in [costs.md](../costs.md).

## Tools (not in the totals)

Soldering iron with a heat-set insert tip, solder wick, multimeter with DC mA, 12 V bench supply (helpful),
wire strippers, small screwdrivers, heat gun or lighter for heat-shrink, hot-glue gun, a 3D printer with a bed of at
least 210 x 230 mm (for the gateway tub), a computer with PlatformIO and the Arduino IDE, a mini-B USB cable
(Nucleo) and a 5 V 3 A USB-C supply for the Pi on the bench.

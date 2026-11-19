# Architecture

![PangoMesh architecture](figures/architecture.svg)

PangoMesh moves small position beacons from tags on animals to a web map, from places with no mobile network. It is a chain of five parts, each of which can be replaced on its own.

| Part | Hardware (reference build) | Software | Power | On the air / wire |
|---|---|---|---|---|
| Tag | any LoRa device; example: GasCap tracker (STM32L082 + SX1276) | [`firmware/tag-example-gascap-lp`](../firmware/tag-example-gascap-lp/) | own battery | 24 B beacon every ~1 min ([format](beacon-format.md)) |
| Relay (optional) | Nucleo-L476RG + Semtech SX1262 shield | [`firmware/relay-nucleo`](../firmware/relay-nucleo/) | 6 × AA | DATA/ACK/tree beacon frames ([protocol](mesh-protocol.md)) |
| Gateway radio | RAK3172 on a RAK3272S breakout | [`firmware/gateway-rak3172`](../firmware/gateway-rak3172/) | 4 × AA, always on | LoRa in, UART to the Pi, switch for the Pi's power |
| Gateway computer | Raspberry Pi 4 + RockBLOCK 9704 | [`gateway/`](../gateway/) | 32 × AA through a 5 V buck, switched | Iridium IMT message, about once per hour ([format](uplink-format.md)) |
| Server | any small Linux server | [`server/`](../server/) | mains | HTTPS webhook in, web map out |

## Why it is built this way

- **The expensive, power-hungry parts sleep.** The Raspberry Pi and the Iridium modem draw hundreds of milliamps. They are powered only for one short cycle per hour (or another `PERIOD`). The RAK3172 radio listens all the time on a few milliamps, keeps the beacons in RAM, and decides when to switch the Pi on.
- **Iridium is paid per byte.** The gateway keeps at most one record per tag every 10 minutes (`RATE`), and the Pi packs each record into 12 bytes. Altitude, relay path and signal strength stay on the gateway's SD card.
- **Tags stay simple.** A tag only transmits; it needs no pairing, no acknowledgement and no clock. Anything that sends the 24-byte beacon works, including tags that already exist for other purposes.
- **Relays extend range without configuration.** The gateway floods a tree beacon; each relay picks the neighbour with the fewest hops to the gateway. A relay that loses its parent keeps queueing beacons and finds a new route at the next beacon wave.
- **Plain, inspectable tools.** The server is Python standard library + SQLite + a vendored Leaflet page. No database server, no build step for the front end.

## One gateway cycle

```mermaid
sequenceDiagram
    participant RAK as Gateway radio (RAK3172)
    participant Pi as Raspberry Pi
    participant RB as RockBLOCK 9704
    participant CL as Cloudloop
    participant WEB as Web server
    RAK->>Pi: PI_EN high (every PERIOD min, or ring 75 % full)
    Note over Pi: boots (~20 s); the RAK ignores the UART for 6 s
    Pi->>RAK: ST
    RAK-->>Pi: PM,ST,gateway=...,clock=...,utc=1
    Pi->>RAK: DUMP
    RAK-->>Pi: PM,TAG,... lines, PM,DUMPEND
    Note over Pi: store in SQLite, commit
    Pi->>RAK: CLR,<last idx>
    Pi->>RAK: RL
    RAK-->>Pi: PM,RELAY,... lines, PM,RLEND
    Note over Pi: pack uplink v3 (unsent records, oldest first)
    Pi->>RB: send (RAW topic)
    RB->>CL: Iridium IMT
    CL->>WEB: HTTP POST (webhook)
    Pi->>RAK: BYE
    Note over Pi: shutdown -h now
    RAK->>Pi: PI_EN low 20 s after BYE (hard cut 5 min after the wake)
```

- `run_cycle.sh` runs 15 s after boot (systemd timer). It aims to send `BYE` by about 265 s after power-on; a backstop kills the cycle at about 280 s, before the RAK's own 300 s cut.
- Records are deleted from the RAK only after the SQLite commit, and marked as sent only after the modem confirms. A failed send leaves them for the next cycle.
- **Maintenance mode**: with a `HOLD` file or an Ethernet cable in the Pi, the cycle tells the RAK `PION` and never sends `BYE` or shuts down.
- **Installation check**: the first cycle after the batteries are plugged in waits for the relays to answer, always sends a message, and shows the result on the Pi's LEDs. See [operations/installation.md](operations/installation.md).

## Data on the server

- Every Iridium payload is stored raw, also if it fails to decode, then decoded with `gateway/pm_uplink.py` (one implementation for both ends).
- Ingestion is idempotent: the same payload bytes are stored once, whatever path they came by (webhook, API poller, manual import), and a record re-sent in a later message is stored once.
- **Team view** (login): exact positions, tracks, gateway health, relays heard, raw messages, and positions of gateways/relays entered by hand.
- **Public view** (optional, anti-poaching): only the centre of a ~5.5 km grid cell (0.05°), only after 48 h, dates rounded to the day, no gateways, relays or raw data. Set `PMWEB_REQUIRE_LOGIN=1` to disable it completely. See [SECURITY.md](../SECURITY.md).

## Status (November 2026)

| Part | Status |
|---|---|
| Beacon, mesh protocol v1, gateway radio, relay | Bench-tested; outdoor test with one relay and one moving tag, 18-19 Nov 2026 ([report](field-tests/2026-11-outdoor.md)) |
| Pi cycle, uplink v3, Iridium, webhook, web map | Working end to end in the outdoor test (17 of 17 messages delivered) |
| Enclosures | Designed and sliced; see [build/enclosures.md](build/enclosures.md) for the print status |
| EU 863-870 MHz version (planned for Nigeria) | Design notes only, not implemented |
| Long deployment on animals | Not done yet |

Planned work: [roadmap.md](roadmap.md).

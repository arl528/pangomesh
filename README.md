# PangoMesh

**Low-power LoRa mesh + Iridium satellite link for tracking animals where there is no mobile network.**

PangoMesh collects small position beacons from tags on animals (designed for pangolins), relays them through a self-forming LoRa mesh to a battery-powered gateway, and sends them once an hour over Iridium satellite to a web map. Everything (firmware, gateway software, server, enclosure CAD and documentation) is in this repository.

Version 0.1.0 (November 2026): research prototype, tested end to end outdoors. Not yet deployed on animals.

![PangoMesh architecture](docs/figures/architecture.svg)

## The problem

Animals like pangolins live in dense forest, far from mobile networks. GPS tags can log positions, but someone has to get close to download them, and a direct satellite link on each tag is too heavy and power-hungry for a small animal. Researchers and rangers need positions within hours, not months, without exposing them to poachers.

## The approach

| Step | What happens |
|---|---|
| **Tags** | Any LoRa device that sends a 24-byte beacon (ID, sequence, GPS position, battery) every 1-2 minutes. The format is open: [docs/beacon-format.md](docs/beacon-format.md) |
| **Relays** (optional) | Nucleo-L476RG + Semtech SX1262 boards on AA batteries. They form a tree towards the gateway by themselves and forward beacons with acknowledgements and retries: [docs/mesh-protocol.md](docs/mesh-protocol.md) |
| **Gateway radio** | A RAK3172 LoRa module, always listening on 4 AA cells. It keeps at most one record per tag every 10 minutes and switches the Raspberry Pi on once an hour |
| **Gateway computer** | A Raspberry Pi 4 on 32 AA cells collects the records, stores them in SQLite, packs them into a compact binary message (12 bytes per record) and sends it with a RockBLOCK 9704 Iridium modem, then switches itself off: [docs/uplink-format.md](docs/uplink-format.md) |
| **Server and map** | Cloudloop forwards each message by HTTPS webhook to a small Python + SQLite server with a Leaflet map. Team members log in to see exact positions; an optional public view shows only coarse, delayed positions |

## Key results (outdoor test, 18-19 November 2026)

| Measure | Result |
|---|---|
| Iridium messages delivered to the website by webhook | 17 of 17 (1,422 B in total, about $0.65 of data) |
| Iridium send time | 10-17 s for most messages; 2 timed out and their records went in the next message (no loss) |
| Tag points received | 117, a tag carried over about 800 m |
| Points delivered through a relay | 65 of 117 through one relay |
| Expected running cost at field settings (hourly wake, 1 point per tag per 10 min) | about $1 per tag per day, plus the Iridium line fee |
| Expected battery life (estimates, to be measured) | Pi pack (32 AA) about 3 weeks; radio pack (4 AA) about 5 days with the current relay switch, longer with a MOSFET switch; relay (6 AA) about 3 weeks |

Details: [docs/field-tests/2026-11-outdoor.md](docs/field-tests/2026-11-outdoor.md), [docs/costs.md](docs/costs.md), [docs/power-budget.md](docs/power-budget.md).

## Status and limitations

- Tested at **916 MHz** (US ISM band). The **EU 863-870 MHz** version planned for Nigeria (mesh on 869.525 MHz, 14 dBm, duty-cycle limits) is **design notes only, not implemented**: [docs/regulatory.md](docs/regulatory.md).
- One short urban outdoor test so far (one relay, one moving tag). No forest test, no multi-week battery test, no deployment on animals.
- The enclosures are designed and sliced but **not yet printed or field-tested**: [docs/build/enclosures.md](docs/build/enclosures.md).
- The gateway radio's 4 AA pack also drives the coil of the relay module that switches the Pi; this limits it to about 5 days. A MOSFET switch is planned.
- The gateway does no listen-before-talk; relays use channel activity detection only before data frames.
- Relays do not measure their battery voltage yet.
- LoRa frames are not encrypted. See [SECURITY.md](SECURITY.md).

Planned work: [docs/roadmap.md](docs/roadmap.md).

## Quick start

Run the tests and the map on any computer with Python ≥ 3.9 (no hardware, no packages to install):

```sh
git clone https://github.com/arl528/pangomesh.git && cd pangomesh
python3 gateway/test_uplink.py                                   # uplink format round trips
python3 tools/pm_beacon.py                                       # beacon format test vector
(cd server && python3 -m unittest discover -s tests)             # web server: 24 tests
sh tools/run_tests.sh                                            # C++ protocol test (needs c++)

cd server
python3 manage.py --db /tmp/pm-demo.db import-fixtures           # 2 synthetic example messages
python3 manage.py --db /tmp/pm-demo.db fake --tags 4 --hours 48  # fake tracks, marked as fake
python3 manage.py --db /tmp/pm-demo.db adduser demo              # asks for a password (10+ characters)
python3 server.py --db /tmp/pm-demo.db --host 127.0.0.1 --port 8780
# open http://127.0.0.1:8780 and log in as demo
```

To build the real system, follow these in order:

1. Parts: [docs/hardware/bom.md](docs/hardware/bom.md)
2. Relay: [docs/build/relay.md](docs/build/relay.md), firmware [firmware/relay-nucleo](firmware/relay-nucleo/)
3. Gateway: [docs/build/gateway.md](docs/build/gateway.md), radio firmware [firmware/gateway-rak3172](firmware/gateway-rak3172/), Pi software [docs/setup/gateway-pi.md](docs/setup/gateway-pi.md), Iridium [docs/setup/iridium.md](docs/setup/iridium.md)
4. Server: [docs/setup/server.md](docs/setup/server.md)
5. Enclosures: [docs/build/enclosures.md](docs/build/enclosures.md)
6. In the field: [docs/operations/installation.md](docs/operations/installation.md), [docs/operations/maintenance.md](docs/operations/maintenance.md)
7. Tags: build your own from [docs/beacon-format.md](docs/beacon-format.md), or start from the example in [firmware/tag-example-gascap-lp](firmware/tag-example-gascap-lp/)

All documentation: [docs/index.md](docs/index.md).

## Repository map

```
firmware/
  common/                  pm_proto.h (all frame formats), pm_nucleo_radio.h (SX1262 shield)
  gateway-rak3172/         gateway radio sketch (Arduino, RAKwireless RUI3 4.3.0)
  relay-nucleo/            relay (PlatformIO, RadioLib 7.8.1)
  tag-example-gascap-lp/   one example tag (Arduino, TleraCorp STM32L0 0.0.10)
gateway/                   Raspberry Pi: collection cycle, uplink packing, Iridium, systemd units, udev rule
server/                    web server, map page, Cloudloop webhook and poller, tests, systemd user units
hardware/enclosures/       enclosure CAD scripts (CadQuery), exported STL/STEP models, print settings
tools/                     protocol host tests, beacon encoder/decoder, serial logger
docs/                      architecture, formats, build, setup, operations, power, costs, regulatory, tests
```

## License

| What | License | File |
|---|---|---|
| Code (firmware, gateway, server, tools) | MIT | [LICENSE](LICENSE) |
| Hardware design files (`hardware/`) | CERN-OHL-P-2.0 | [LICENSE-HARDWARE](LICENSE-HARDWARE) |
| Documentation and figures (`docs/`, README files) | CC BY 4.0 | [LICENSE-DOCS](LICENSE-DOCS) |

All three are permissive: you may use, change and share everything, also commercially, as long as you keep the copyright notice and give credit. The split follows the usual practice for open hardware: a software license for code, a hardware license for design files, a content license for text. Third-party files keep their own licenses: Leaflet 1.9.4 (BSD-2-Clause, [server/static/vendor/leaflet-1.9.4/LICENSE](server/static/vendor/leaflet-1.9.4/LICENSE)) and the example tag folder: its sketch is marked public domain by its header, and its sensor/flash helper files carry their own notices.

## Citation

If you use PangoMesh in research, please cite it. GitHub shows a "Cite this repository" button from [CITATION.cff](CITATION.cff):

> Lettermann, A., Miyazaki, L., & Challita, E. (2026). *PangoMesh: a low-power LoRa mesh with an Iridium uplink for wildlife tracking* (Version 0.1.0) [Computer software]. https://github.com/arl528/pangomesh

## Contributing

Issues and pull requests are welcome: see [CONTRIBUTING.md](CONTRIBUTING.md) and the [Code of Conduct](CODE_OF_CONDUCT.md). Please read [SECURITY.md](SECURITY.md) before sharing any location data.

## Acknowledgements

PangoMesh builds on open tools and libraries: RadioLib by Jan Gromeš, the RAKwireless RUI3 Arduino core, the STM32duino core and PlatformIO, the GrumpyOldPizza/TleraCorp STM32L0 core, Leaflet and OpenStreetMap, CadQuery, and Ground Control's RockBLOCK 9704 Python library.

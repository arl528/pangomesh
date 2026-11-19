# Changelog

All notable changes to this project are documented here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project uses [Semantic Versioning](https://semver.org/).

## [0.1.0] - 2026-11-19

First public release of the research prototype.

### Added

- Open 24-byte tag beacon (magic 0xA7) and mesh protocol v1: DATA (0xB1) with per-hop ACK (0xB2) and retries, tree beacon (0xB3) flooded from the gateway, parent choice by hops then RSSI, duplicate filtering.
- Gateway radio firmware (RAK3172, RUI3 4.3.0): mesh root, one record per tag every `RATE` minutes, RAM ring of 120 records, Raspberry Pi power control (`PI_EN` on PA4, wake every `PERIOD` minutes, `BYE`, 5 min hard cut, 6 s UART quiet window), relay table (`RL`), fast tree beacons during the first hour for relay siting.
- Relay firmware (Nucleo-L476RG + SX1262, RadioLib 7.8.1): tree mesh, CAD before DATA, 32-beacon queue, installation LED on PC8 showing the parent link quality for 1 h.
- Raspberry Pi gateway software: collection cycle with SQLite storage, Iridium uplink formats v1/v2/v3 (v3 adds the relays heard), RockBLOCK 9704 asynchronous send, maintenance mode (HOLD file or Ethernet cable), installation check with LED feedback, systemd timer and service, udev LED rule.
- Web server (Python standard library + SQLite + Leaflet 1.9.4): idempotent ingestion by Cloudloop webhook or API poller, team view with login, optional anti-poaching public view (~5.5 km cells, 48 h delay), relay status, manual gateway/relay positions.
- Enclosure designs (CadQuery) for the gateway and relay, with STL/STEP exports and print settings.
- Example tag firmware (GasCap tracker, low-power build).
- Documentation: architecture, formats, build and setup guides, operations, power budget, costs, regulatory notes, outdoor test report of 18-19 November 2026.
- Tests: uplink round trips, beacon test vector, C++ protocol host test, server unit and HTTP tests; GitHub Actions workflow.

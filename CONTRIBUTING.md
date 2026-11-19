# Contributing to PangoMesh

Thank you for your interest. Bug reports, field reports, new tag implementations, documentation fixes and code are all welcome.

## Before you start

- Read [SECURITY.md](SECURITY.md). **Never include real animal, tag, relay or gateway positions** in issues, pull requests, logs, screenshots or test data. Use synthetic coordinates.
- For larger changes, open an issue first so we can agree on the approach.
- By contributing you agree that your contribution is licensed under the license of the part you change: MIT for code, CERN-OHL-P-2.0 for `hardware/`, CC BY 4.0 for documentation (see [README](README.md#license)).

## Development checks

Everything below runs without hardware:

```sh
python3 gateway/test_uplink.py                         # uplink format
python3 tools/pm_beacon.py                             # beacon test vector
(cd server && python3 -m unittest discover -s tests)   # server
sh tools/run_tests.sh                                  # proto copy check + C++ protocol test (needs c++)
```

The same checks run in GitHub Actions on every push and pull request ([.github/workflows/tests.yml](.github/workflows/tests.yml)).

Firmware builds:

```sh
(cd firmware/relay-nucleo && pio run)
arduino-cli compile --fqbn rak_rui:stm32:WisDuoRAK3172EvaluationBoard firmware/gateway-rak3172/gate_rak3172
arduino-cli compile --fqbn TleraCorp:stm32l0:Cricket-L082CZ firmware/tag-example-gascap-lp/GasCap_FieldTracker_LP
```

## Rules for protocol changes

The protocol is shared by devices that are hard to reach once deployed. Please:

- Change frame layouts only in [`firmware/common/pm_proto.h`](firmware/common/pm_proto.h), then copy it to `firmware/gateway-rak3172/gate_rak3172/pm_proto.h` and run `sh tools/check_proto_copies.sh`.
- Bump `PM_VERSION` for any incompatible mesh change, and the uplink version byte for any change to [`gateway/pm_uplink.py`](gateway/pm_uplink.py). The server must keep decoding older uplink versions.
- Keep the 24-byte tag beacon backwards compatible: existing tags cannot be updated in the field.
- Update [docs/beacon-format.md](docs/beacon-format.md), [docs/mesh-protocol.md](docs/mesh-protocol.md) or [docs/uplink-format.md](docs/uplink-format.md) in the same pull request, and add a test.

## Style

- C/C++: follow the style of the surrounding file (2-space indent, `static` helpers, no dynamic allocation in the radio paths).
- Python: standard library only on the server; the gateway may use `pyserial` and the RockBLOCK 9704 library. Python ≥ 3.9.
- Documentation: plain English, short sentences, tables for parts and settings, exact commands and versions. State limitations honestly.
- Commit messages: one short summary line, then what and why.

## Field reports

Reports from real deployments are especially valuable: hardware used, region and frequency plan, distances, counts of messages sent and received, battery life. Leave out positions and anything that identifies a site.

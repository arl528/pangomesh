# Gateway software (Raspberry Pi)

Runs on the Raspberry Pi 4 inside the gateway box. The gateway radio (RAK3172) switches the Pi on every `PERIOD` minutes; one systemd-timed cycle then collects the buffered records, stores them, sends them over Iridium and switches the Pi off again. Setup step by step: [docs/setup/gateway-pi.md](../docs/setup/gateway-pi.md). The cycle is explained in [docs/architecture.md](../docs/architecture.md#one-gateway-cycle).

On the Pi, these files are copied flat into `~/pangomesh/` (`deploy_to_pi.sh` does it from a workstation).

| File | Role |
|---|---|
| `pm_gateway.py` | One cycle: `ST`, `DUMP`, SQLite (`data/pangomesh.db`), `CLR`, `RL`, pack the uplink, send with the RockBLOCK 9704, `BYE`. Installation check with LED feedback on the first cycle after battery plug-in. `--help` lists the options |
| `pm_uplink.py` | Uplink formats v1/v2/v3: `pack()` on the Pi, `unpack()` on the server ([docs/uplink-format.md](../docs/uplink-format.md)) |
| `test_uplink.py` | Round-trip tests of the formats: `python3 test_uplink.py` |
| `run_cycle.sh` | Wrapper run by systemd: reads the control files (`IRIDIUM`, `FIELD_MODE`, `HOLD`, `PERIOD_MIN`, `RATE_MIN`), detects maintenance mode (HOLD file or Ethernet cable), time backstop, `shutdown -h now` in field mode |
| `pangomesh-gateway.service`, `pangomesh-gateway.timer` | systemd units: the cycle runs 15 s after boot. Edit `User=` and the path if your user is not `pi` |
| `99-pangomesh-leds.rules`, `install_leds.sh` | udev rule that lets group `gpio` drive the Pi's ACT/PWR LEDs (installation check). Run once: `sudo sh ~/pangomesh/install_leds.sh` |
| `deploy_to_pi.sh` | Copy the files to the Pi over SSH and print its state: `sh gateway/deploy_to_pi.sh [host]` (default `raspberrypi.local`) |
| `rb_check.py` | RockBLOCK 9704 bench check (identity, SIM, signal). Sends nothing |
| `rb_provision.py` | Wait for the 9704's IMT provisioning (needs sky). Sends nothing |
| `rb_send_test.py` | Send one small test message over Iridium (costs airtime) |

Requirements on the Pi: Python ≥ 3.9 with `pyserial` and Ground Control's `rockblock9704` library in `~/pangomesh/venv`, the UART enabled (`/dev/serial0`), and a sudoers rule for `/usr/bin/date` and `/usr/sbin/shutdown` (field mode).

The scripts store their data under `~/pangomesh/` (`data/`, `outbox/`, `gateway_cycles.log`). Never copy a live database while a cycle runs; and after copying files to the Pi, run `sync` before it can lose power.

# Gateway Pi setup

This page sets up the Raspberry Pi 4 of the gateway: the operating system, the UART to the gateway radio (RAK3172), the Python environment for the RockBLOCK 9704, the systemd timer that runs one cycle per wake, and the control files.

Before you start, build and wire the gateway as described in [build/gateway.md](../build/gateway.md), and flash the gateway radio ([firmware/gateway-rak3172](../../firmware/gateway-rak3172/)). Iridium account steps are in [iridium.md](iridium.md).

The examples use the user name `pi`. Replace `pi` (and `/home/pi`) everywhere if your user differs, including in `pangomesh-gateway.service` (and the comment in `99-pangomesh-leds.rules`).

## What the Pi does

The Pi is off most of the time. The gateway radio switches its power on every `PERIOD` minutes (default 60). Each time, the Pi:

1. boots; systemd starts `run_cycle.sh` 15 s after boot;
2. asks the radio for its status (`ST`) and its buffered tag records (`DUMP`);
3. stores the records in SQLite, then tells the radio to forget them (`CLR`);
4. asks which relays the radio has heard (`RL`);
5. packs one uplink message ([uplink-format.md](../uplink-format.md)) and sends it with the RockBLOCK 9704, or writes it to `outbox/` in dry-run mode;
6. sends `BYE` to the radio and halts. The radio cuts the power 20 s after `BYE`, and in any case 5 min after the wake.

Files are in [`gateway/`](../../gateway/). The main script is [`pm_gateway.py`](../../gateway/pm_gateway.py); [`run_cycle.sh`](../../gateway/run_cycle.sh) chooses its options from the control files.

## Layout on the Pi

Everything lives in `~/pangomesh/` of user `pi`. The repository's `gateway/` files are copied there flat (no subfolders).

| Path | What |
|---|---|
| `~/pangomesh/*.py`, `run_cycle.sh` | scripts from `gateway/` (plus `pm_log.py` from `tools/`) |
| `~/pangomesh/venv/` | Python virtual environment (`pyserial`, `rockblock9704`) |
| `~/pangomesh/data/pangomesh.db` | SQLite database (created on the first cycle) |
| `~/pangomesh/outbox/uplink_NNNNN.bin` | every packed message, sent or not |
| `~/pangomesh/gateway_cycles.log` | one log for all cycles |
| `~/pangomesh/flash/` | firmware images and the RAK uploader, when you reflash the radio from the Pi |
| `~/pangomesh/IRIDIUM`, `FIELD_MODE`, `HOLD`, `PERIOD_MIN`, `RATE_MIN` | control files (see below) |

## 1. Operating system

Tested on Raspberry Pi OS based on Debian 13 ("trixie"), 64-bit, with Python 3.13. Raspberry Pi OS Lite is enough: the gateway needs no desktop. Any release with Python >= 3.9 and systemd should work, but only Debian 13 was tested.

1. Write the image with Raspberry Pi Imager. In its settings, create the user (`pi` in this guide), enable SSH, and set a host name (the deploy script defaults to `raspberrypi.local`).
2. For setup, power the Pi from its own USB-C supply (5 V, 3 A), not through the gateway's switched supply. The radio cuts the switched supply 5 min after it boots unless the Pi tells it to stay on.
3. Give the Pi internet access once (Ethernet or Wi-Fi) to install packages. In the field it has none.

Optional: set the time zone to UTC so the log times match the radio's UTC clock.

```sh
sudo timedatectl set-timezone UTC
```

## 2. UART to the gateway radio

The radio talks to the Pi on the GPIO UART (`/dev/serial0`, 115200 baud, 8N1). The pin table is in [build/gateway.md](../build/gateway.md).

```sh
sudo raspi-config
#   Interface Options -> Serial Port
#   "login shell over serial?"  -> No
#   "serial port hardware enabled?" -> Yes
sudo reboot
ls -l /dev/serial0          # must exist after the reboot
```

The same thing without menus: `sudo raspi-config nonint do_serial_cons 1 && sudo raspi-config nonint do_serial_hw 0`.

Check that your user is in the `dialout` and `gpio` groups (`groups`). Raspberry Pi OS adds the first user to both.

## 3. Packages and Python environment

```sh
sudo apt update
sudo apt install -y python3-venv python3-pip sqlite3
mkdir -p ~/pangomesh/data ~/pangomesh/outbox ~/pangomesh/flash
python3 -m venv ~/pangomesh/venv
~/pangomesh/venv/bin/pip install pyserial rockblock9704
~/pangomesh/venv/bin/python -c "import serial, rockblock9704; print('ok')"
```

`rockblock9704` is Ground Control's Python package for the RockBLOCK 9704. Version 1.1.2 was used in the tests. `sqlite3` (the command-line tool) is optional; it is handy for reading the database on site.

No internet on the Pi? Download the wheels on a machine with internet and the same Python version and CPU architecture (`pip download pyserial rockblock9704 -d wheels`), copy the `wheels/` folder to the Pi, then install with `pip install --no-index --find-links wheels pyserial rockblock9704`.

The 9704 appears as a USB serial port with an FTDI chip (`/dev/ttyUSB*`, and a name starting with `usb-FTDI` under `/dev/serial/by-id/`). `pm_gateway.py` finds it by that name at every start, so you do not configure a port.

## 4. Copy the gateway files

From a workstation with a clone of this repository:

```sh
sh gateway/deploy_to_pi.sh pi@raspberrypi.local     # or your host name
```

It copies the scripts, units, LED rule and `tools/pm_log.py` to `~/pangomesh/` by `scp`, keeps `data/`, `outbox/` and the log, and then reports the state of the venv, the timer, the sudo rule, the serial ports, the power supply and the record count. It flashes nothing and needs no sudo.

By hand, the same copy is:

```sh
scp gateway/*.py gateway/run_cycle.sh gateway/pangomesh-gateway.* \
    gateway/99-pangomesh-leds.rules gateway/install_leds.sh tools/pm_log.py \
    pi@raspberrypi.local:pangomesh/
ssh pi@raspberrypi.local sync
```

Always run `sync` on the Pi after copying files. The Pi's power can be cut at any moment (by the radio, or by a battery swap). Once, a power cut just after a copy left NUL bytes in `pm_gateway.py`, and every following cycle crashed.

Run the uplink format test on the Pi:

```sh
cd ~/pangomesh && venv/bin/python test_uplink.py
```

## 5. Sudo rule

The cycle needs two root commands without a password: `date` (to set the Pi clock from the radio's UTC clock; the Pi has no real-time clock and no internet in the field) and `shutdown` (to halt before the radio cuts the power). Allow only those two:

```sh
echo 'pi ALL=(root) NOPASSWD: /usr/bin/date, /usr/sbin/shutdown' | sudo tee /etc/sudoers.d/pangomesh
sudo chmod 440 /etc/sudoers.d/pangomesh
sudo visudo -c                      # must say "parsed OK"
sudo -n -l | grep -E 'date|shutdown'
```

Without the rule the cycle still runs, but the Pi clock is not set and the Pi is not halted cleanly before the power cut. The log then says `not allowed (no sudo rule), skipped`.

## 6. LED rule (installation check)

On the first cycle after the batteries are plugged in, the Pi shows the result of the installation check on its own LEDs (green ACT LED = Iridium result, red PWR LED = number of relays heard; see [operations/installation.md](../operations/installation.md)). The LED files belong to root, so a udev rule gives them to group `gpio`:

```sh
sudo sh ~/pangomesh/install_leds.sh
```

It installs [`99-pangomesh-leds.rules`](../../gateway/99-pangomesh-leds.rules) into `/etc/udev/rules.d/` and applies it at once. Without it the check still runs and sends, but leaves the LEDs alone (the log says `LED ... not writable`).

## 7. systemd timer and service

[`pangomesh-gateway.timer`](../../gateway/pangomesh-gateway.timer) starts [`pangomesh-gateway.service`](../../gateway/pangomesh-gateway.service) 15 s after boot and then every 30 min while the Pi stays up (that only happens in maintenance mode). The service runs `run_cycle.sh` once as user `pi`.

```sh
sudo cp ~/pangomesh/pangomesh-gateway.service ~/pangomesh/pangomesh-gateway.timer /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable pangomesh-gateway.timer     # enable the timer only: the service has no [Install]
systemctl list-timers pangomesh-gateway.timer
```

If your user is not `pi`, edit `User=` and the path in `ExecStart=` of the service first.

## 8. Control files

`run_cycle.sh` reads these files in `~/pangomesh/` at every cycle. A file "exists" test is used for the switches; the content matters only for the two numbers.

| File | Effect | Typical |
|---|---|---|
| `IRIDIUM` | Really send over Iridium. Without it: dry run, the message only goes to `outbox/`. | present in the field |
| `FIELD_MODE` | After the cycle, send `BYE` to the radio and halt the Pi (needs the sudo rule). Without it the Pi stays on after the cycle until the radio's 5 min cut. | present in the field |
| `HOLD` | Maintenance mode: no `BYE`, no halt, and the radio is told `PION` (keep the Pi powered, no timeout). | absent in the field |
| `PERIOD_MIN` | Minutes between wakes, sent to the radio every cycle (`PERIOD,<min>`, 1 to 1440). | `60` (tests: `6`) |
| `RATE_MIN` | At most one stored record per tag every N minutes (`RATE,<min>`, 0 = store every beacon). | `10` (tests: `1`) |

An Ethernet cable with a link on `eth0` also puts the Pi in maintenance mode, exactly like `HOLD`. `run_cycle.sh` waits up to 10 s after boot for the link to come up before it decides, because the link appears about 15 s after boot, the same moment the cycle starts. To run a normal field cycle with the cable plugged in, use `FORCE_FIELD=1 sh ~/pangomesh/run_cycle.sh`.

`PERIOD_MIN` and `RATE_MIN` are sent again every cycle, so they survive a radio reset (a battery swap).

Examples:

```sh
cd ~/pangomesh
echo 60 > PERIOD_MIN; echo 10 > RATE_MIN      # field settings
touch HOLD                                    # stay on for maintenance
rm -f HOLD                                    # back to normal
```

## 9. First dry run

Do this on the bench, Pi on its own supply, radio powered and wired, no `IRIDIUM` file.

```sh
cd ~/pangomesh
touch HOLD                      # keep the Pi powered while you work
rm -f IRIDIUM FIELD_MODE
sh run_cycle.sh
tail -n 20 gateway_cycles.log
```

A good run logs, in order:

```
... boot up=...s 0x0 clock_sync=... usb=/dev/ttyUSB0
... cycle maint=1 args=--set-clock --wait 240 --pion
... collect gateway=XXXX clock=... utc=0 dumped=N stored_new=N clr=...
... relays: XXXX hops=1 rssi=-60 age=12s            (or: none heard since the RAK booted)
... uplink #1: v3, covers N records, M B, KEPT (dry run), .../outbox/uplink_00001.bin
```

- `get_throttled` should be `0x0`. Anything else means the supply sagged (under-voltage).
- `RakSilent ... did not answer ST 3 times`: check the UART wiring (TX and RX cross), the radio's power, and the serial settings of step 2.
- `uplink: nothing new to send`: no tag has been heard. Switch on a tag (any device that sends the [PangoMesh beacon](../beacon-format.md)) and wait a minute.

To decode a packed message, from the repository on any computer: `python3 -c "import sys; sys.path.insert(0,'gateway'); import pm_uplink; print(pm_uplink.unpack(open('uplink_00001.bin','rb').read()))"`.

## 10. Enabling Iridium

Prerequisites: the 9704 is activated on a plan and provisioned ([iridium.md](iridium.md)), its antenna sees open sky, and `rb_check.py` shows signal.

Dry-run cycles leave their records marked unsent, so the first real message would carry the whole bench backlog (up to `--budget`, 5000 B: about $2). To drop the backlog before going live, mark it as "not to be sent":

```sh
sqlite3 ~/pangomesh/data/pangomesh.db "UPDATE records SET sent_msg=0 WHERE sent_msg IS NULL;"
```

Then:

```sh
cd ~/pangomesh
touch IRIDIUM
sh run_cycle.sh                 # still in HOLD: sends once, stays on
grep iridium gateway_cycles.log | tail
```

A sent message logs `iridium: N B handed to send_message_async`, then `uplink #K: ... SENT (status=1 ...)`. Check that it arrived on the server ([server.md](server.md)).

For the field: `touch FIELD_MODE`, remove `HOLD`, unplug any Ethernet cable, and move the Pi onto the switched supply.

## 11. Command-line options of pm_gateway.py

`run_cycle.sh` builds these from the control files. You can also run the script by hand (`~/pangomesh/venv/bin/python pm_gateway.py ...`), but never while a cycle is running: both would use `/dev/serial0` (`systemctl is-active pangomesh-gateway.service` must say `inactive`).

| Option | Meaning |
|---|---|
| `--rak PORT` | radio UART (default `/dev/serial0`) |
| `--rb PORT` | 9704 port (default `auto`: found by its FTDI name) |
| `--iridium` | really send (default: dry run) |
| `--wait S` | longest wait for the send (default 240 s; the cycle also caps it so `BYE` comes before the radio's 5 min cut) |
| `--handoff S` | stop waiting S s after the modem accepted the message (the 9704 must stay powered to finish) |
| `--format 1\|2` | uplink format (2 = compact; becomes v3 when the radio returns a relay list) |
| `--budget B` | most bytes per message (default 5000); what does not fit goes next time |
| `--time UNIX` | send `TIME,<unix>` to the radio first |
| `--bye` | send `BYE` at the end |
| `--pion` | tell the radio to keep the Pi on (no timeout) |
| `--period MIN`, `--rate MIN` | send `PERIOD` / `RATE` to the radio |
| `--set-clock` | set the Pi clock from the radio's UTC clock if they differ by more than 60 s |
| `--install-test` | run the installation check now (bench) |

## 12. Reflashing the gateway radio from the Pi

The gateway sketch answers `AT` and `AT+BOOT` on its UART, so RAK's YMODEM uploader can reflash it through `/dev/serial0`. You do not need to open the box or use a USB adapter.

**Only flash with the Pi on direct power** (its own USB-C supply), never through the switched supply. In the bootloader the radio's power-switch pin floats and the Pi can lose power in the middle of the upload. This happened twice.

1. Build the image on a workstation (see [firmware/gateway-rak3172](../../firmware/gateway-rak3172/)), for example:
   ```sh
   arduino-cli compile --fqbn rak_rui:stm32:WisDuoRAK3172EvaluationBoard \
       --build-path /tmp/gaterak firmware/gateway-rak3172/gate_rak3172
   ```
2. Get `uploader_ymodem.py` from RAK's RUI3 board package. Its location depends on the package version; find it with `find ~/.arduino15 ~/Library/Arduino15 -name 'uploader_ymodem*' 2>/dev/null` on the workstation.
3. Copy both to the Pi and sync:
   ```sh
   scp /tmp/gaterak/gate_rak3172.ino.bin path/to/uploader_ymodem.py pi@raspberrypi.local:pangomesh/flash/
   ssh pi@raspberrypi.local sync
   ```
4. On the Pi, with `HOLD` present and no cycle running:
   ```sh
   cd ~/pangomesh/flash
   setsid nohup ../venv/bin/python uploader_ymodem.py -f gate_rak3172.ino.bin -p /dev/serial0 > flash.log 2>&1 &
   tail -f flash.log          # wait for "Upgrade Complete"
   ```
   `setsid nohup` keeps the upload going if your SSH session drops.
5. Check the new firmware: `../venv/bin/python ../pm_log.py /dev/serial0 --seconds 5 --send ST`. Then set the clock (see [operations/maintenance.md](../operations/maintenance.md#radio-clock)), because a reflash resets it.

## 13. Logs and database

`gateway_cycles.log` gets one `boot` line from `run_cycle.sh` at every start (uptime, `get_throttled`, NTP state, USB serial ports), one `cycle` line with the chosen options, and then the lines of `pm_gateway.py`:

| Line starts with | Meaning |
|---|---|
| `collect gateway=... dumped=... stored_new=... clr=...` | records read from the radio, new ones stored, ring cleared up to that index |
| `relays: ...` | relays the radio heard since it booted, with hops, RSSI and age |
| `installation check: ...` | first cycle after a battery plug-in |
| `iridium: signal N, accepted=...` | every 30 s while sending (signal in bars, 0-5) |
| `uplink #K: vN, covers R records, B B, SENT / HANDED / KEPT (...)` | result of the cycle |
| `BYE sent: ...` | the radio cuts the power 20 s later |
| `ERROR ...` | the cycle stopped; records already in SQLite are kept and go next cycle |
| `cycle killed by the time backstop` | the script was still running at about 280 s after power-on and was killed |

SQLite tables in `~/pangomesh/data/pangomesh.db`:

| Table | One row per | Main columns |
|---|---|---|
| `records` | tag beacon stored by the radio | `gateway`, `tag`, `seq`, `lat`, `lon` (1e-7 deg), `alt` (dm), `vbat` (cV), `via` (`GATE` or the last relay), `rssi`, `snr`, `hops`, `heard_gw_clock`, `clock_is_utc`, `stored_pi_time`, `sent_msg` (uplink id; NULL = not sent yet, 0 = marked not to send) |
| `uplinks` | packed message | `created_pi_time`, `pack_time`, `n` records, `bytes`, `status` (`sent`, `handed`, `kept`, `pending`), `detail` |
| `relays_seen` | relay in each `RL` answer | `pi_time`, `gw_clock`, `relay`, `hops`, `rssi`, `age_s`, `n_bcn`, `n_data` |

The database keeps more than the Iridium message: relay path, RSSI, SNR and altitude stay on the Pi. Download it on site ([operations/maintenance.md](../operations/maintenance.md)).

Useful queries:

```sh
cd ~/pangomesh
sqlite3 data/pangomesh.db "SELECT COUNT(*), SUM(sent_msg IS NULL) FROM records;"
sqlite3 data/pangomesh.db "SELECT id, datetime(created_pi_time,'unixepoch'), n, bytes, status, detail FROM uplinks ORDER BY id DESC LIMIT 5;"
sqlite3 data/pangomesh.db "SELECT tag, via, COUNT(*) FROM records GROUP BY tag, via;"
```

## 14. Troubleshooting

| Symptom | Likely cause | What to do |
|---|---|---|
| `RakSilent` every cycle | UART wiring, radio unpowered, serial console still enabled | Check TX/RX crossing and the radio's batteries; redo step 2. |
| The Pi loses the radio right after power-on | Boot noise on the Pi's UART lines | The radio ignores its UART for 6 s after switching the Pi on; make sure it runs the current firmware. |
| Every cycle crashes with a Python syntax or NUL error | A file was corrupted by a power cut after a copy | Copy the files again and run `sync`. Compare `sha256sum` with the repository. |
| The Pi halts on the bench although a cable is plugged in | Ethernet link not up when the check ran | Current `run_cycle.sh` waits 10 s for the link; use `HOLD` for long bench sessions. |
| `no 9704 serial port` | 9704 not on USB, or its power is missing | `ls /dev/serial/by-id/`; check the USB cable and the 9704 supply. |
| `send_message_async refused` or `begin failed` | 9704 not ready, or another program holds its port | Stop other scripts; power-cycle the 9704. |
| Status `KEPT (timeout ...)` | No satellite in view during the wait | Records stay unsent and go in the next message. Improve the antenna's view of the sky. |
| `get_throttled` not `0x0` | Supply voltage drops | Check the 5 V converter setting (about 5.1-5.2 V) and the wiring; the 9704 draws current peaks when it transmits. |
| Times in the log are far off | The Pi has no RTC; its clock comes from the radio, which lost UTC | Set the radio's clock from a trusted clock ([maintenance](../operations/maintenance.md#radio-clock)). |
| The Pi never powers off | `HOLD` exists, a cable is in, or `FIELD_MODE` is missing | Check the control files; see [maintenance](../operations/maintenance.md#leaving-maintenance-mode). |

Never call `resync_service_config()` of the 9704 library inside a cycle. Once it made the 9704 restart and move from `ttyUSB0` to `ttyUSB1` in the middle of a session.

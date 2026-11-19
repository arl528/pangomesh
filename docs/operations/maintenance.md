# Maintenance

Routine visits: swap batteries, download the gateway database, change settings, check the clock. Setup details are in [setup/gateway-pi.md](../setup/gateway-pi.md).

## Maintenance mode

In the normal field cycle the Pi is on for at most 5 min per hour. To work on it, keep it on with **maintenance mode**. Either of these turns it on:

- an **Ethernet cable** with a link on the Pi's `eth0` (a laptop plugged in directly), or
- a **`HOLD` file** in `~/pangomesh/`.

In maintenance mode the cycle still collects and sends (if `IRIDIUM` exists), but it does not send `BYE` and does not halt the Pi. It tells the radio `PION`: keep the Pi powered with no timeout.

### Getting in

1. Wait for a wake (the radio switches the Pi on every `PERIOD` minutes), or force one by power-cycling the radio pack (unplug, 10 s, plug in; this resets the radio clock and starts an installation check, see below).
2. Plug the laptop's Ethernet cable into the Pi **before** the cycle starts (within about 15 s of the power-on). `run_cycle.sh` waits up to 10 s for the link.
3. Reach the Pi from the laptop. A direct cable needs an address on both sides: either share the laptop's network on that port (the Pi gets an address by DHCP), or give both a static address. Then `ssh pi@raspberrypi.local` (or the Pi's address).
4. `touch ~/pangomesh/HOLD` so that unplugging the cable does not end maintenance mode by surprise.

Check that no cycle is running before you use the radio's serial port yourself: `systemctl is-active pangomesh-gateway.service` must say `inactive`. While the Pi stays up, the timer runs a cycle every 30 min.

### Leaving maintenance mode

The radio is in `PION` (on without timeout) until it gets `BYE`. Do not just unplug the cable and walk away: end with one field cycle that sends `BYE` and halts.

```sh
cd ~/pangomesh
rm -f HOLD
ls IRIDIUM FIELD_MODE PERIOD_MIN RATE_MIN     # all four should exist
venv/bin/python pm_gateway.py --set-clock --iridium \
    --period "$(cat PERIOD_MIN)" --rate "$(cat RATE_MIN)" --bye
sync; sudo -n /usr/sbin/shutdown -h now
```

The radio cuts the power 20 s after `BYE`, so the shutdown must follow at once (the line above does that). Unplug the cable after the Pi has halted.

Avoid `FORCE_FIELD=1 sh run_cycle.sh` for this when the Pi has been up for a while: its time backstop then gives the script only 60 s, and a killed script does not send `BYE`. The halted Pi would then stay powered until the radio's next reset.

## Downloading the gateway database

The Pi's SQLite database holds every record with its full detail (relay path, RSSI, SNR, altitude, exact times). The Iridium messages carry only part of it. Download it at every visit.

From the laptop, in maintenance mode:

```sh
ssh pi@raspberrypi.local 'sqlite3 ~/pangomesh/data/pangomesh.db ".backup /tmp/pm.db"'
scp pi@raspberrypi.local:/tmp/pm.db "gateway-$(date -u +%Y%m%dT%H%M%SZ).db"
scp pi@raspberrypi.local:pangomesh/gateway_cycles.log .
scp -r pi@raspberrypi.local:pangomesh/outbox .
```

Do not delete anything on the Pi after the download. The database is small (one row per stored record), and the copy on the Pi is a second backup. Tables: [setup/gateway-pi.md, section 13](../setup/gateway-pi.md#13-logs-and-database).

## Batteries

Use fresh alkaline AA cells, all from one pack in a box. Never lithium AA (their higher voltage does not suit the direct-fed boards), never mixed old and new.

| Pack | Feeds | Expected life (field settings) | Notes |
|---|---|---|---|
| 32 AA (4 holders of 8) | Pi + 9704 through the 5 V converter | about 3 weeks | hourly wakes |
| 4 AA (2 holders of 2) | gateway radio (always on) and the coil of the power-switch relay | about 5 days | the relay coil draws ~110 mA while the Pi is on and is marginal below ~2.25 V. A MOSFET switch, or feeding the coil from the big pack, is needed to reach 3 weeks. |
| 6 AA (3 holders of 2) | one relay | see [power-budget.md](../power-budget.md) | relay battery voltage is not measured yet (reported as 0) |

These are estimates; [power-budget.md](../power-budget.md) has the calculation. Plan visits around the shortest pack: with the current power switch that is the gateway radio's 4 AA.

### Swapping the gateway packs

1. Take the fuse out (Pi side off).
2. Unplug the radio pack, swap its cells, plug it in.
3. Swap the 32 AA, check the voltage at the fuse holder input, put the fuse back.

The radio restarts when its pack is swapped. It then loses its UTC clock, switches the Pi on (installation check, with LED result) and runs a fast tree beacon for an hour. `PERIOD_MIN` and `RATE_MIN` are sent again by the next cycle, so no setting is lost. Records still in the radio's RAM ring are lost; the Pi collects them every hour, so at most one period of records (and only those not yet collected) can go.

### Swapping a relay pack

Unplug, swap, plug in. The relay restarts, rejoins the tree at the next beacon, and its LED shows the link for 1 h. Beacons it had queued but not yet delivered are lost.

## Changing the period and the rate

| Setting | File | Effect |
|---|---|---|
| Wake period | `~/pangomesh/PERIOD_MIN` | minutes between Pi wakes (1-1440). More wakes = more Iridium messages and more Pi energy. |
| Record rate | `~/pangomesh/RATE_MIN` | at most one stored record per tag every N minutes (0-1440; 0 = every beacon). Sets the data volume and so the Iridium cost ([costs.md](../costs.md)). |

```sh
echo 60 > ~/pangomesh/PERIOD_MIN
echo 10 > ~/pangomesh/RATE_MIN
sync
```

The new values reach the radio at the next cycle. `PERIOD` also restarts the wake countdown from that moment.

Settings used so far:

| Use | `PERIOD_MIN` | `RATE_MIN` |
|---|---|---|
| Field | 60 | 10 |
| Outdoor test (fast feedback) | 6 | 1 |

## Radio clock

The gateway radio keeps UTC only after it receives `TIME,<unix seconds>`, and it loses it at every reset (battery swap, reflash). The Pi has no real-time clock and, in the field, no internet: after a cold boot its clock is wrong, sometimes by many hours. **Never set the radio's clock from the Pi's clock after a cold boot.** This mistake put the radio hours off twice in our tests.

Without UTC the system still works: messages carry pack time 0, and the server uses the Cloudloop receive time minus each record's age. Setting the clock gives exact pack times and correct Pi log times.

Set it from a trusted clock: your laptop, or the Pi only when `timedatectl show -p NTPSynchronized --value` says `yes`. From the laptop, in maintenance mode, with no cycle running:

```sh
ssh pi@raspberrypi.local "cd pangomesh && venv/bin/python pm_log.py /dev/serial0 --seconds 4 --send TIME,$(date -u +%s) --send ST"
```

`$(date -u +%s)` is expanded on the laptop, before ssh runs. The answer `PM,TIME,<value>` and then `utc=1` in `PM,ST` confirm it. The next cycle (`--set-clock`) then sets the Pi clock from the radio.

At installation, set the clock only after the installation check: with UTC set, the Pi does not run the check.

## Reading logs

```sh
tail -n 50 ~/pangomesh/gateway_cycles.log
grep -E 'uplink #|ERROR|killed' ~/pangomesh/gateway_cycles.log | tail -n 20
journalctl -u pangomesh-gateway.service -b      # this boot only (the journal may not persist across power cuts)
```

Line types are listed in [setup/gateway-pi.md, section 13](../setup/gateway-pi.md#13-logs-and-database). The `boot` line shows `get_throttled` (`0x0` = clean power) and the USB serial ports present.

To watch the radio live (tags and relays heard), with no cycle running:

```sh
cd ~/pangomesh && venv/bin/python pm_log.py /dev/serial0 --seconds 120 --log radio.log
```

## Serial commands: gateway radio

The gateway radio (RAK3172) listens on its UART at 115200 baud, lines ending in CR LF. From the Pi: `pm_log.py /dev/serial0 --send CMD`. On the bench: any serial terminal on a USB-serial adapter.

| Command | Answer | Effect |
|---|---|---|
| `ST` | `PM,ST,gateway=XXXX,clock=...,utc=0/1,records=...,relays=...,period_min=...,rate_min=...,next_wake_s=...` | status (`relays` = heard in the last 5 min) |
| `DUMP` | `PM,TAG,<idx>,...` lines, then `PM,DUMPEND,<count>,<last idx>` | print every buffered record |
| `CLR,<idx>` | `PM,CLR,<idx>,left=N` | forget records up to `idx` (the Pi does this after storing them) |
| `RL` | `PM,RELAY,<id>,<hops>,<rssi>,<age_s>,<beacons>,<data frames>` lines, then `PM,RLEND,<n>` | relays heard since boot (up to 8) |
| `TIME,<unix>` | `PM,TIME,<unix>` | set the UTC clock (value must be > 1e9) |
| `RATE,<min>` | `PM,RATE,<min>` | at most one stored record per tag every `min` minutes (0-1440) |
| `PERIOD,<min>` | `PM,PERIOD,<min>` | Pi wake period (1-1440 min); restarts the countdown |
| `PION` | `PM,PI,ON,forced` | Pi power on, no timeout |
| `PIOFF` | `PM,PI,OFF,forced` | Pi power off now |
| `AUTO,0` / `AUTO,1` | `PM,AUTO,0/1` | stop / restart the wake schedule |
| `BYE` | `PM,PI,BYE,off_in=20` | Pi power off in 20 s |
| `DIRECT,0` / `DIRECT,1` | `PM,DIRECT,0/1` | ignore / accept tags heard directly (not through a relay); test aid |
| `LIVE,0` / `LIVE,1` | `PM,LIVE,0/1` | stop / start printing every packet as it arrives |
| `PWR,<dBm>` | `PM,PWR,<dBm>` | transmit power, 2-22 dBm (default 14); not kept across a reset |
| `AT`, `AT+BOOT` | `OK` | used by RAK's uploader; `AT+BOOT` enters the bootloader |

Unknown commands get `PM,?,<command>`. The radio ignores its UART and prints nothing for 6 s after it switches the Pi on.

## Serial commands: relay

The relay (Nucleo) has a USB serial port (the ST-LINK virtual COM port), 115200 baud. Opening it does not reset the board. On a laptop: `python3 tools/pm_log.py <port> --send ST`.

<a id="relay-commands"></a>

| Command | Answer | Effect |
|---|---|---|
| `ST` | `PM,ST,relay=XXXX,parent=YYYY,hops=...,queue=...,sent=...,acked=...,dropped=...,led=on/off` | status (`parent=...(lost)` when it has none) |
| `PWR,<dBm>` | `PM,PWR,<dBm>` | transmit power, -9 to 22 dBm (default 14) |
| `PARENT,<hex id>` | `PM,FORCE,<id>` | use only this node as parent (test aid) |
| `PARENT,AUTO` | `PM,FORCE,AUTO` | normal parent choice |
| `IGNORE,<hex id>` | `PM,IGNORE,<id>` | drop all mesh frames from that node, e.g. force a 2-hop path on a desk |
| `IGNORE,NONE` | `PM,IGNORE,NONE` | stop ignoring |
| `LED,<min>` | `PM,LED,<min>` | restart the siting LED for `min` minutes (0-240; 0 = off now) |

Settings changed by command are not stored: a power cycle restores the defaults.

## Known failure modes

| Problem | Cause | Fix in place |
|---|---|---|
| The Pi lost the radio right after power-on | The Pi's UART lines carry stray signals for 1-2 s while it boots | The radio ignores its UART for 6 s after switching the Pi on. |
| Every cycle crashed after a file update | Power cut just after a copy; the file had NUL bytes | Always `sync` after copying files to the Pi. Verify with `sha256sum`. |
| The Pi halted on the bench although a cable was plugged in | The Ethernet link came up at 15.2 s, the check ran at 15 s | `run_cycle.sh` waits up to 10 s for the link. Use `HOLD` for long sessions. |
| Times hours off after a reset | The radio lost UTC and was then set from the Pi's stale clock | Set `TIME` only from a trusted clock (section above). |
| The Pi cut during a radio reflash | The Pi was on the switched supply; in the bootloader the switch pin floats | Reflash only with the Pi on its own supply. |
| The 9704 changed port, the session hung | `resync_service_config()` restarted the modem | Never call it in the cycle; the port is found by name at each start. |
| A tag on the Pi's USB was taken for the 9704 | Port chosen as "first serial device" | Port matched by its FTDI name; `ttyACM*` is never used. |
| The radio's 2 AA pack ran hot and flat (early build) | The radio back-powered the switched-off Pi through its TX line | 1 kOhm resistor in series in the radio TX to Pi RX line ([build/gateway.md](../build/gateway.md)). |
| The Pi rebooted when the 9704 transmitted | Supply too weak | Clean 5 V supply rated 3 A or more; check `get_throttled`. |
| A send timed out | No satellite during the wait | Records stay unsent and go in the next message (no loss). Better sky view. |

# Field installation

This page is the procedure for putting a gateway and its relays in place. It assumes the boxes are built ([build/](../build/)), the firmware is flashed, the Pi is set up for the field ([setup/gateway-pi.md](../setup/gateway-pi.md)), and the server receives messages ([setup/server.md](../setup/server.md)).

No laptop is needed on site. The gateway and the relays show their state with LEDs during the first hour after power-on.

## Before you leave

| Check | How |
|---|---|
| Pi control files | `IRIDIUM` and `FIELD_MODE` present; `HOLD` absent; `PERIOD_MIN` = 60 and `RATE_MIN` = 10 (or your settings) |
| Pi files synced | the last copy was followed by `sync` |
| Sudo and LED rules | `deploy_to_pi.sh` reports the sudo rule; `install_leds.sh` was run |
| Pi backlog | bench records cleared or accepted ([gateway-pi.md, step 10](../setup/gateway-pi.md#10-enabling-iridium)) |
| Iridium | the modem is provisioned and one test message reached the server |
| Device IDs | written on a label on each box (see below) |
| Batteries | fresh alkaline AA cells, all from one pack per box; never lithium AA; never mix old and new |
| Server | you can log in to the team view |

### Device IDs

Each device has a 4-digit hex ID derived from its chip:

| Device | Where to read the ID |
|---|---|
| Gateway radio | `ST` answer: `PM,ST,gateway=XXXX,...`, or the boot line `PM,BOOT,gateway,XXXX,...`; also on the website after the first message |
| Relay | boot line `PM,BOOT,relay,XXXX,...` on its USB serial port, or `ST` |
| Tag | its beacon ID (`PM,TAG,...,XXXX,...` lines of the gateway; see your tag's documentation) |

Write each ID on a label on the box. You need them on site to record positions, and later to match the website to the field.

## Order of work

1. **Gateway first.** Its radio sends the tree beacon every 10 s during the first hour after power-on (then every 60 s). Relays use it for siting.
2. **Relays next**, within that hour, using their LED.
3. **Write down** positions and IDs.
4. **Check on the website** after the first hourly message.

The relays must be switched on for their LED to work: the relay LED runs for 1 h after the relay's power-on. Two ways work:

- **Relays on next to the gateway** (recommended): switch the relays on near the gateway (at least 1 m away, antennas on) right after the gateway, so the gateway's installation check also counts them. Then carry them out and site them within the hour.
- **Relays switched on at their site**: simpler on a long walk, but the gateway's installation check will show 0 relays. You confirm them later on the website.

## 1. Gateway

1. Mount the box and the Iridium antenna first ([build/enclosures.md](../build/enclosures.md)). The Iridium antenna must see open sky (a gap in the canopy or its edge), pointing up. Fix the LoRa antenna vertical, clear of metal.
2. Power up in the order of the build guide: Pi battery packs in, then the radio pack (the power switch clicks, the Pi gets power), then the fuse. Check your own build's order in [build/gateway.md](../build/gateway.md).
3. The radio boots, switches the Pi on and starts its fast tree beacon (every 10 s for 1 h).

### Installation check (automatic)

The first cycle after the batteries go in is an installation check. The Pi recognises it because the radio has no UTC clock and has been up less than 10 min.

| Time after power-on | What happens |
|---|---|
| 0 s | The radio boots and switches the Pi on. It ignores the Pi's UART for 6 s (boot noise). |
| ~15-30 s | The Pi has booted and starts the cycle. |
| until 75 s | The Pi waits until the radio has been up 75 s, so relays that are already on have answered the fast beacon twice. |
| ~75 s | The Pi reads the relay list. The **red PWR LED** starts flashing: one flash per relay heard in the last 5 min, then a 1.5 s pause, repeated. Off = no relay heard. |
| ~75 s on | The Pi sends a message, always (a "gateway alive" message with the relay list when no tag record is waiting). The **green ACT LED** blinks fast while it sends. |
| after the send | **Green solid** = Iridium confirmed the send. **Green slow blink** (1 s) = not sent; the data is kept for the next cycle. The result stays for up to 60 s. |
| by ~265 s | The Pi sends `BYE` and halts. The radio cuts the Pi's power 20 s later. Both LEDs go off. |

The whole check takes less than 5 min. Then the next wake is one `PERIOD` (60 min) after the radio's power-on.

| What you see | What to do |
|---|---|
| Green solid | Iridium works from this spot. |
| Green slow blink | No satellite during the short wait. Improve the antenna's sky view. To repeat the check, unplug the radio pack, wait 10 s, plug it in again (this also restarts the fast beacon hour). If it fails again, the data will still go at a later hourly cycle with better passes, but check the antenna. |
| No LED activity at all after ~1 min | The Pi did not get power or did not boot. Check the fuse, the packs and the power switch. |
| Red LED off, relays were on next to the gateway | The radio did not hear them. Check the relay antennas and that the relays are powered (their LED). |

Do not set the radio's clock (`TIME`) before this check. With a UTC clock set, the Pi does not treat the cycle as an installation check.

## 2. Relays: siting with the LED

Each relay has a red LED (on Nucleo pin PC8). For 1 h after the relay is switched on, it shows the signal quality of the last tree beacon it heard from its parent (the gateway, or the relay it routes through). The pattern repeats every 3 s:

| LED | Meaning (SNR of the parent's beacon) |
|---|---|
| 3 short flashes | good: SNR >= 0 dB |
| 2 short flashes | ok: SNR >= -8 dB |
| 1 short flash | weak: below -8 dB. Move closer. |
| 1 long flash (1 s) | no parent beacon heard lately. Move closer. |
| on for 2 s at power-on | self-test. Stays on if the radio failed to start. |

Procedure:

1. Switch the relay on (or carry it out after switching it on near the gateway).
2. Walk away from the gateway (or from the parent relay) towards the tag area. Watch the LED.
3. Place the relay where it still shows **2 flashes**: far enough to extend the range, with margin left. A place with 1 flash will work on good days and fail on bad ones.
4. While the gateway is in its first hour, the LED reacts within about 25 s to a new position. After that hour the gateway beacons every 60 s, and a lost link takes up to about 2.5 min to show as a long flash. Wait at each spot until the pattern is stable.
5. Mount the relay 3-5 m up a trunk if you can, antenna vertical, clear of the trunk and of metal ([build/enclosures.md](../build/enclosures.md)). Check the LED again once it is mounted: height and the trunk change the signal.

A relay further out can use another relay as its parent (multi-hop). Its LED then shows the beacon of that relay. Site the relays from the gateway outwards.

The LED switches off 1 h after power-on to save power. To get it back, power-cycle the relay (unplug its pack, wait 10 s, plug in), or send `LED,<minutes>` on its USB serial port ([maintenance.md](maintenance.md#relay-commands)).

## 3. Write down

For each device:

| Item | Example |
|---|---|
| Device type and ID | relay 1A2B |
| Position (GPS of your phone), height, antenna direction | lat/lon, 4 m, vertical |
| Power-on time (UTC) | 2026-01-01 09:30 |
| LED result | gateway green solid, red 2 flashes; relay 2 flashes |
| Battery pack | fresh, pack date |
| Photo | box in place, antenna |

Positions of gateways and relays are **entered by hand** on the website: log in to the team view and use "Place another device" (kind, ID, latitude, longitude, note). The system does not locate relays itself. Tags report their own GPS position.

Keep this record private: it reveals where the animals are.

## 4. Check on the website

- Within a few minutes of the installation check: a message from the gateway ID, with the relays it heard (if any were on).
- After about one hour (one `PERIOD`): the first regular message. The gateway card shows the time of the last message; the relay list shows every relay the gateway radio heard, with hops and RSSI.
- When a tag passes near a relay: its points appear, with the time they were heard.

The website shows when the gateway was last heard from. A gateway that stays silent for several hours needs a visit.

## Checklist

```
Gateway
[ ] box mounted, Iridium antenna up with open sky, LoRa antenna vertical
[ ] fresh batteries, powered in the right order
[ ] relays switched on next to it (optional, to be counted by the check)
[ ] green ACT LED solid (sent); red PWR LED flash count = relays on
[ ] ID, position, time, photo written down

Each relay (within 1 h of power-on)
[ ] sited where it shows 2 flashes
[ ] mounted high, antenna vertical; LED checked again after mounting
[ ] ID, position, height, time, photo written down

After
[ ] positions entered on the website (team view)
[ ] first hourly message received; all relays listed
```

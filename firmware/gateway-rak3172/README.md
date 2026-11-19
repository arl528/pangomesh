# Gateway radio firmware (RAK3172)

Sketch: [`gate_rak3172/gate_rak3172.ino`](gate_rak3172/gate_rak3172.ino) plus its copy of the protocol header [`gate_rak3172/pm_proto.h`](gate_rak3172/pm_proto.h) (must stay identical to [`../common/pm_proto.h`](../common/pm_proto.h)).

## What it does

The gateway radio is always on. It is the root of the mesh and the only thing that stays powered in the gateway box.

- Sends the tree beacon `0xB3` (hops 0, its clock). Every 10 s (+0 to 1 s) during the first hour after boot, so relays can be placed with their LED; then every 60 s (+0 to 2 s). See [docs/mesh-protocol.md](../../docs/mesh-protocol.md).
- Hears tag beacons directly and inside DATA frames from relays. ACKs DATA frames addressed to it 100 ms after reception.
- De-duplicates beacons by (tag ID, seq) over 10 min, then stores **at most one record per tag every `RATE` minutes** (default 10) in a RAM ring of 120 records. Beacons in between are counted (`rate_skipped`) and dropped. When the ring is full, the oldest record is overwritten (`overwritten`).
- Remembers up to 8 relays it heard (from their rebroadcast of its beacon or from their DATA frames). `RL` lists them.
- Switches the Raspberry Pi on and off through `PI_EN` (see below).

The gateway does **no listen-before-talk** before its beacons and ACKs. Relays do (CAD before each DATA frame).

## Hardware

| Item | Value |
|---|---|
| Module | RAKwireless RAK3172 (STM32WLE5) on a RAK3272S breakout. Tested with the RAK3172-E variant (factory RUI 4.0.6, reflashed with this sketch) |
| Antenna | 915 MHz antenna on the breakout's antenna connector (never transmit without one) |
| UART | UART2: PA2 = TX, PA3 = RX, 115200 8N1. This is `Serial` in the sketch |
| `PI_EN` | **PA4** (RAK3272S header J5 pin 4, labelled SPI_CS; SPI is unused). HIGH = Pi powered. PA8 is not on the VerC header |
| Power | Its own pack (4 × AA in the reference build), always on |

Wiring to the Pi, the power switch and the batteries: [docs/build/gateway.md](../../docs/build/gateway.md).

## Toolchain (exact versions used)

| Item | Version |
|---|---|
| Arduino IDE 2.x or `arduino-cli` 1.x | any recent |
| Board package | **RAKwireless RUI STM32 Boards 4.3.0** |
| Board | **WisDuo RAK3172 Evaluation Board** (FQBN `rak_rui:stm32:WisDuoRAK3172EvaluationBoard`) |

Add the RAKwireless board index URL in the IDE preferences (Additional boards manager URLs). The URL is given in RAKwireless' "RUI3 Arduino" install guide; at the time of writing it was
`https://raw.githubusercontent.com/RAKWireless/RAKwireless-Arduino-BSP-Index/main/package_rakwireless.com_rui_index.json`.
Then install "RAKwireless RUI STM32 Boards" version 4.3.0.

## Build

```sh
arduino-cli config add board_manager.additional_urls \
  https://raw.githubusercontent.com/RAKWireless/RAKwireless-Arduino-BSP-Index/main/package_rakwireless.com_rui_index.json
arduino-cli core update-index
arduino-cli core install rak_rui:stm32@4.3.0
arduino-cli compile --fqbn rak_rui:stm32:WisDuoRAK3172EvaluationBoard \
  --build-path firmware/gateway-rak3172/build firmware/gateway-rak3172/gate_rak3172
# -> build/gate_rak3172.ino.bin (about 170 kB)
```

`gateway/deploy_to_pi.sh` copies `firmware/gateway-rak3172/build/gate_rak3172.ino.bin` to the Pi if it exists. Build outputs are not committed (`.gitignore`).

## Flash

The RAK3272S has no USB port. Two ways work:

### A. From a computer, through a USB-serial adapter

Any 3.3 V USB-UART adapter works. A Nucleo board's ST-LINK can serve as one if its own STM32 is held in reset:

| Nucleo | RAK3272S |
|---|---|
| RESET (CN6) tied to GND (CN6) | (keeps the Nucleo's own chip off the serial lines) |
| 3V3 (CN6) | VDD |
| GND (CN6) | GND |
| PA2 (CN10 pin 35) | PA2 / UART2_TX |
| PA3 (CN10 pin 37) | PA3 / UART2_RX |

With the Nucleo, PA2 goes to PA2 and PA3 to PA3 (no crossing: the ST-LINK is already crossed onto those pins). With a plain USB-UART adapter, cross TX and RX as usual.

1. Antenna on. Arduino IDE: board and port as above, open `gate_rak3172.ino`, **Upload**. If it hangs at "Connecting", press the RAK3272S reset button.
2. Serial monitor at 115200, line ending "Both NL & CR". The first boot may print `PM,BOOT,switching to P2P mode, rebooting` once. Then:
   `PM,BOOT,gateway,XXXX,fw=pangomesh-step2,rui=...,cfg=ok,records=120`, `PM,CFG,freq=916000000,sf=10,...` and `PM,PI,ON,boot`.

### B. From the Raspberry Pi it is wired to

The sketch runs `Serial` in `RAK_CUSTOM_MODE` and answers `AT` and `AT+BOOT` itself, so RAK's YMODEM uploader (`uploader_ymodem.py`, plain Python + pyserial, shipped with RAK's RUI3 tools) can reflash it over the Pi's UART:

```sh
# on the Pi, with the gateway files in ~/pangomesh and the image in ~/pangomesh/flash
cd ~/pangomesh/flash && ../venv/bin/python uploader_ymodem.py -f gate_rak3172.ino.bin -p /dev/serial0
```

> **Power the Pi directly (USB-C supply) while flashing the RAK.** If the Pi is fed through the RAK-controlled switch, `PI_EN` floats while the RAK is in its bootloader and the Pi loses power in the middle of the upload. Then `sync` and reboot the Pi normally.

After any flash: send `TIME,<unix seconds>` from a trusted clock (the RAK has no battery-backed clock), then check `ST`.

## Serial interface

Lines (also documented at the top of the sketch):

| Line | Meaning |
|---|---|
| `PM,TAG,<idx>,<tag>,<seq>,<lat>,<lon>,<alt_dm>,<vbat_cV>,<via>,<rssi>,<snr>,<age_s>,<new\|dup>,<hops>` | A beacon. `idx` = record index (`-` for beacons not stored). `via` = `GATE` (heard directly) or the last-hop relay ID. `rssi`/`snr` at the first receiver. `age_s` = seconds since the first receiver heard it. `lat`/`lon` in degrees × 1e7 |
| `PM,LINK,<src>,<fseq>,<n>,<rssi>,<snr>,<src_vbat_cV>,<new\|dup>,<hops>` | A DATA frame from a relay |
| `PM,DUMPEND,<count>,<last idx>` | End of `DUMP` |
| `PM,RELAY,<id>,<hops>,<rssi>,<age_s>,<beacons>,<data frames>` … `PM,RLEND,<n>` | Answer to `RL` |
| `PM,ST,gateway=…,clock=…,utc=0\|1,records=…,…,relays=<n heard in last 5 min>` | Answer to `ST` |
| `PM,BCN,sent,root=<id>,clock=<s>` | Tree beacon sent (when `LIVE,1`) |
| `PM,PI,ON,<reason>` / `PM,PI,OFF,<reason>` / `PM,PI,BYE,off_in=20` | Pi power events |

Commands:

| Command | Effect |
|---|---|
| `ST` | Status line |
| `DUMP` | Print every stored record, then `PM,DUMPEND` |
| `CLR,<idx>` | Forget records up to and including `idx` (the Pi sends it after its database commit) |
| `RL` | List the relays heard since boot |
| `TIME,<unix s>` | Set UTC. Beacons then carry UTC instead of uptime |
| `RATE,<min>` | At most one stored record per tag every `min` minutes (0 = store every new beacon; max 1440) |
| `PERIOD,<min>` | Wake the Pi every `min` minutes (1 to 1440, default 60). Restarts the countdown: the Pi sends it each cycle about 20 s after waking, so the real period is about `PERIOD` + 20 s |
| `BYE` | The Pi is done: cut its power 20 s later |
| `PION` / `PIOFF` | Force the Pi on (no timeout) / off |
| `AUTO,0` / `AUTO,1` | Stop / restart the wake schedule |
| `DIRECT,0` / `DIRECT,1` | Ignore / accept beacons heard directly (bench test of relaying) |
| `LIVE,0` / `LIVE,1` | Stop / start printing live `TAG`, `LINK`, `BCN` lines |
| `PWR,<dBm>` | TX power, 2 to 22 dBm (default 14) |
| `AT`, `AT+BOOT` | Answered by the sketch; `AT+BOOT` enters the RUI3 bootloader for flashing |

## Pi power control

| Event | `PI_EN` |
|---|---|
| Boot | HIGH, with a 5 min timeout |
| Every `PERIOD` minutes, or when the ring is more than 75 % full (90 records) | HIGH, with a 5 min timeout |
| `BYE` from the Pi | LOW 20 s later (time for the Pi to halt) |
| No `BYE` within 5 min of a scheduled wake | LOW anyway |
| After any switch-off | The next wake is at least one full period away (a buffer wake waits at least 60 s) |

For 6 s after each off-to-on switch, the sketch ignores everything received on the UART and prints nothing. The Pi's UART lines carry noise while it boots, which once made the gateway lose the Pi.

## Limits and known issues

- RAM ring of 120 records (RUI3 leaves little RAM). With `RATE` 10 this holds 20 tag-hours.
- Relay table of 8 entries; a 9th relay replaces the one heard longest ago.
- The UTC clock is lost on every reset or battery change. Send `TIME` again (the Pi does not have a trustworthy clock after a cold boot in the field).
- No listen-before-talk on the gateway; no duty-cycle accounting (not needed at 916 MHz in the US, needed for EU 868: see [docs/regulatory.md](../../docs/regulatory.md)).

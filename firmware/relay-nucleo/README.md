# Relay firmware (Nucleo-L476RG + SX1262)

Source: [`src/main.cpp`](src/main.cpp), radio setup in [`../common/pm_nucleo_radio.h`](../common/pm_nucleo_radio.h), protocol in [`../common/pm_proto.h`](../common/pm_proto.h).

## What it does

- Hears tag beacons (magic 0xA7) and queues new ones (32 entries).
- Joins the mesh tree: picks a parent from the `0xB3` tree beacons (fewest hops to the gateway; equal hops: more than 3 dB stronger), rebroadcasts each beacon wave once with hops + 1 after a random 0.5 to 3 s delay, and drops a parent not heard for 190 s.
- Sends queued beacons to its parent in DATA frames (`0xB1`, up to 8 beacons per frame) after a short batching delay (1.5 s + 0 to 3 s jitter). Before each DATA frame it runs LoRa channel activity detection (CAD); if the channel is busy it waits 0.3 to 1.5 s.
- Retries a DATA frame until the parent ACKs it (`0xB2`): backoff 2, 4, 8, 16, 30 s (each ±50 %). Beacons stay queued while there is no parent. When the queue is full the oldest entry not in flight is dropped (`PM,DROP`).
- Accepts DATA frames addressed to it from child relays: ACKs them (also duplicates, in case the first ACK was lost), de-duplicates the beacons and queues them for its own parent (multi-hop).
- Drives an installation LED for 1 h after power-on (below).

Details: [docs/mesh-protocol.md](../../docs/mesh-protocol.md).

## Hardware

| Item | Part |
|---|---|
| MCU board | ST Nucleo-L476RG |
| Radio | Semtech SX1262 shield, SX126xMB2xAS family, 915 MHz-matched variant, on the Arduino header |
| Antenna | 915 MHz antenna on the shield's SMA |
| Install LED | Red LED + 270 Ω resistor from **PC8** (morpho header CN10 pin 2) to GND, active high. The on-board LD2 (PA5) cannot be used: PA5 is SPI SCK for the shield |

Shield pins (from `pm_nucleo_radio.h`, Semtech/Mbed pin map):

| Signal | Arduino pin |
|---|---|
| NSS | D7 |
| DIO1 | D5 |
| NRESET | A0 |
| BUSY | D3 |
| ANT_SW (powers the RF switch; DIO2 drives TX/RX) | D8 |
| FREQ_SEL (analog: below ~100/4095 = 915 MHz board) | A1 |
| DEVICE_SEL (analog: low = SX1262) | A2 |
| XTAL_SEL (low = TCXO, high = crystal) | A3 |

At boot the firmware reads these strap pins and prints them in `PM,BOOT,relay,...`. If radio start-up fails with the detected oscillator type it retries with the other one. Battery wiring and the enclosure: [docs/build/relay.md](../../docs/build/relay.md).

## Toolchain (exact versions used)

| Item | Version |
|---|---|
| PlatformIO Core | 6.x |
| Platform | `ststm32` 20.0.0 (framework-arduinoststm32 4.30000.0) |
| Library | `jgromes/RadioLib@7.8.1` (pinned in `platformio.ini`; 7.7.1 and older fail to compile with ststm32 20.x) |

## Build and flash

```sh
cd firmware/relay-nucleo
pio run                        # build: .pio/build/relay_nucleo_l476rg/firmware.bin (about 66 kB)
pio run -t upload              # flash over the Nucleo's ST-LINK USB
pio device monitor -b 115200   # serial console
```

With two Nucleos plugged in, upload one at a time or set `upload_port`. Without PlatformIO's uploader, copying `firmware.bin` onto the Nucleo's USB drive (`NOD_L476RG`) also flashes it; a `FAIL.TXT` on the drive afterwards means it did not work.

Opening the ST-LINK serial port does not reset the board. Each relay prints its ID at boot: `PM,BOOT,relay,XXXX,...`. Write it on the box.

## Installation LED

On for 2 s at boot (self-test; it stays on if the radio does not start). Then, for 1 h after power-on, every 3 s it shows the SNR of the last tree beacon received from its parent:

| LED | Meaning | Action |
|---|---|---|
| 3 short flashes | SNR ≥ 0 dB: good | Can go further |
| 2 short flashes | SNR ≥ −8 dB: OK | **Place it here** |
| 1 short flash | SNR below −8 dB: weak | Move it closer |
| One long flash (1 s) | No parent beacon heard in the last 2.5 beacon intervals | Move it closer, check the gateway is on |

The LED reacts within about 25 s while the gateway is in its first hour (beacons every 10 s). After the window it stays off to save power. `LED,<min>` restarts the window for up to 240 min (`LED,0` turns it off). Procedure: [docs/operations/installation.md](../../docs/operations/installation.md).

## Serial interface

Lines: `PM,BOOT`, `PM,CFG`, `PM,PARENT,<id>,hops=…,root=…,rssi=…,<why>` (or `PM,PARENT,NONE,<why>`), `PM,HEARD,<tag>,<seq>,<lat>,<lon>,<alt>,<vbat>,<rssi>,<snr>[,dup]`, `PM,FWD,<src>,<fseq>,n=…,hops=…,…,new|dup`, `PM,TX,…,to=<parent>,try=<n>,ok|err`, `PM,ACK,…`, `PM,RETRY,…,after=<ms>`, `PM,CAD,busy,…`, `PM,DROP,queue full,<n>`, `PM,BCN,from=…` / `PM,BCN,sent,hops=…`, `PM,ST,…`, `PM,LED,<min>`.

| Command | Effect |
|---|---|
| `ST` | Status: parent, hops, queue, counters, LED state |
| `PWR,<dBm>` | TX power, −9 to 22 dBm (default 14) |
| `PARENT,<hex id>` / `PARENT,AUTO` | Force a parent / back to automatic choice (bench) |
| `IGNORE,<hex id>` / `IGNORE,NONE` | Drop every mesh frame from that node (bench: force a 2-hop route) |
| `LED,<min>` | Restart the installation LED window (0 to 240 min) |

## Limits and known issues

- **Battery voltage is not measured.** DATA frames carry `vbat` = 0 for relays.
- The relay never sleeps (radio in continuous receive). See [docs/power-budget.md](../../docs/power-budget.md).
- Settings (power, forced parent) are not stored; they reset at power-up.
- Tree-beacon rebroadcasts and ACKs are sent without CAD.

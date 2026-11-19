# Firmware

| Folder | Runs on | Role | Toolchain |
|---|---|---|---|
| [`common/`](common/) | (shared headers) | `pm_proto.h`: beacon decode and mesh frames. `pm_nucleo_radio.h`: SX1262 shield setup for the Nucleo | header-only C/C++ |
| [`gateway-rak3172/`](gateway-rak3172/) | RAK3172 module on a RAK3272S breakout | Gateway radio: root of the mesh, record buffer, switches the Raspberry Pi on and off | Arduino IDE or `arduino-cli`, RAKwireless RUI3 4.3.0 |
| [`relay-nucleo/`](relay-nucleo/) | Nucleo-L476RG + Semtech SX1262 shield | Relay: hears tags, forwards their beacons towards the gateway | PlatformIO, RadioLib 7.8.1 |
| [`tag-example-gascap-lp/`](tag-example-gascap-lp/) | CMWX1ZZABZ (STM32L082 + SX1276) | One example tag. Any LoRa device that sends the [24-byte beacon](../docs/beacon-format.md) works | Arduino IDE, TleraCorp STM32L0 core 0.0.10 |

All nodes share one LoRa channel: 916.0 MHz, SF10, BW 125 kHz, CR 4/5, preamble 8, CRC on, sync word 0x3444 (the "public" LoRa sync word, 0x34 on SX127x). This is the US test setting. An EU 863-870 MHz setting is planned but not implemented: see [docs/regulatory.md](../docs/regulatory.md) and [docs/roadmap.md](../docs/roadmap.md).

## The shared protocol header

`common/pm_proto.h` is the single source of truth for every byte on the air. The Arduino IDE cannot include files from outside a sketch folder, so the gateway sketch keeps a byte-identical copy in `gateway-rak3172/gate_rak3172/pm_proto.h`. After editing the canonical copy:

```sh
cp firmware/common/pm_proto.h firmware/gateway-rak3172/gate_rak3172/pm_proto.h
sh tools/check_proto_copies.sh        # fails if a copy differs
sh tools/run_tests.sh                 # copy check + host C++ test of the protocol
```

The PlatformIO relay includes `common/` directly (`build_flags = -I../common`).

## Node IDs

Every node derives a 16-bit ID from its chip's unique ID, with the same CRC-16 as the beacon (CRC-16/CCITT-FALSE):

| Node | ID source | Printed as |
|---|---|---|
| Gateway (RAK3172) | CRC-16 of the RUI3 chip ID string (`api.system.chipId`) | `PM,BOOT,gateway,XXXX,...` |
| Relay (Nucleo) | CRC-16 of the 96-bit STM32 UID (3 words, little-endian) | `PM,BOOT,relay,XXXX,...` |
| Example tag | CRC-16 of the 96-bit STM32L0 UID | 4 hex digits on the beacon |

Write each ID on a label on the device. The website uses these IDs when the team enters positions by hand.

## Serial output conventions

All PangoMesh nodes talk 115200 baud, 8N1, lines ending in CR LF. Output lines start with `PM,`. Commands are one line each. Line formats are listed in each folder's README and at the top of each source file.

# Example tag: GasCap field tracker, low-power build

**You do not need this tag to use PangoMesh.** A PangoMesh tag is any LoRa device that sends the 24-byte beacon described in [docs/beacon-format.md](../../docs/beacon-format.md) on the PangoMesh channel. This folder holds the firmware of the tag used in our tests, as one working example.

Sketch: [`GasCap_FieldTracker_LP/GasCap_FieldTracker_LP.ino`](GasCap_FieldTracker_LP/GasCap_FieldTracker_LP.ino). It is copied unchanged from the tested build (firmware version `LP-1`). The sketch also contains an optional data-download mode used by another project; PangoMesh only uses the beacon.

## Hardware

| Item | Part |
|---|---|
| Module | Murata CMWX1ZZABZ (STM32L082 MCU + Semtech SX1276 radio, TCXO) on a GasCap asset-tracker board |
| Sensors | GNSS receiver (driven by the core's `GNSS` library), LIS2DW12 accelerometer, BME280 pressure/temperature/humidity |
| Storage | SPI NOR flash (log of all positions) |
| Battery | 2400 mAh Li-SOCl2 primary cell (about 2040 mAh usable in our budget) |

## What it sends (the part PangoMesh uses)

| Setting | Value |
|---|---|
| Beacon | 24-byte "Mode A" beacon, magic 0xA7 ([format](../../docs/beacon-format.md)) |
| Period | 60 s ± 10 s random jitter (jitter seeded from the tag ID) |
| TX power | 14 dBm |
| Radio | 916.0 MHz, SF10, BW 125 kHz, CR 4/5, preamble 8, CRC on, sync word 0x34 (SX127x) = 0x3444 (SX126x) |
| GNSS | One fix per hour at rest, every 2 min while the accelerometer reports motion. Beacons repeat the last fix. lat = lon = 0 means no fix yet |

In its optional awake mode (used by the other project) it beacons every 3 ± 1 s at 20 dBm; PangoMesh receivers accept these beacons too, and the gateway's `RATE` limit keeps the stored data small.

Note: the comment block at the top of the sketch calls the beacon layout "big-endian". That is not accurate: only the ID is big-endian on the air, the other fields are little-endian. [docs/beacon-format.md](../../docs/beacon-format.md) is correct.

Between beacons the tag listens for 300 ms every 2 s (for the other project's commands). The low-power ("LP") build puts the radio to sleep between these windows instead of standby. This roughly halves the daily charge: about 127 → 66 mAh/day, or about 16 → 31 days on the cell (an estimate from the power budget, not a long-term measurement). See [docs/power-budget.md](../../docs/power-budget.md).

## Toolchain (exact versions used)

| Item | Version |
|---|---|
| Arduino IDE 2.x or `arduino-cli` 1.x | any recent |
| Board package | **TleraCorp STM32L0 Boards 0.0.10** (GrumpyOldPizza's STM32L0 core) |
| Board | **Cricket-L082CZ** (FQBN `TleraCorp:stm32l0:Cricket-L082CZ`) |

The library files next to the sketch (`BME280`, `LIS2DW12`, `SPIFlash`, `I2Cdev`) are included in the folder; no other libraries are needed.

## Build

```sh
# board index of the STM32L0 core (check the core's README if this URL has moved)
arduino-cli config add board_manager.additional_urls \
  https://grumpyoldpizza.github.io/ArduinoCore-stm32l0/package_stm32l0_boards_index.json
arduino-cli core update-index && arduino-cli core install TleraCorp:stm32l0@0.0.10
arduino-cli compile --fqbn TleraCorp:stm32l0:Cricket-L082CZ \
  --build-path firmware/tag-example-gascap-lp/build \
  firmware/tag-example-gascap-lp/GasCap_FieldTracker_LP
# Sketch uses 101504 bytes (51%) of program storage space. Global variables use 7696 bytes (37%)
```

## Flash

Upload from the Arduino IDE over USB (the core uses the STM32 USB DFU bootloader), or put the board in DFU mode and use `dfu-util` 0.11 with the `.bin` from the build folder. After flashing, open the USB serial port (115200) and check the boot lines:

- `[init] firmware LP-1 ...`: the right build runs.
- `[init] upload pointer: page P rec R` and `[init] next flash page: N`: these must match the values before the flash. The flash log survives a reflash; a change means something went wrong.

## Licenses in this folder

The sketch header says "Public domain". The sensor and flash helper files carry their own notices from their authors (Tlera Corporation / Kris Winer, and an MIT-licensed SPI flash driver): keep those notices if you reuse them.

# Tag beacon format (for anyone building a tag)

A PangoMesh tag is **any LoRa device** that periodically transmits the 24-byte beacon below on the PangoMesh channel. Relays and gateways do not talk back to tags; a tag only transmits. The canonical definition is [`firmware/common/pm_proto.h`](../firmware/common/pm_proto.h) (`pm_tag_valid`, `pm_tag_decode`). A host-side encoder/decoder with a test vector is in [`tools/pm_beacon.py`](../tools/pm_beacon.py).

## Radio settings

| Parameter | Value |
|---|---|
| Frequency | 916.0 MHz (US tests). EU 863-870 MHz is planned, not implemented: [regulatory.md](regulatory.md) |
| Modulation | LoRa, SF10, BW 125 kHz, CR 4/5 |
| Preamble | 8 symbols |
| Header | explicit |
| Payload CRC | on |
| IQ | normal (not inverted) |
| Sync word | "public" LoRa sync word: 0x34 on SX127x, 0x3444 on SX126x / STM32WL |
| Low data rate optimisation | off (not required at SF10 / BW 125 kHz) |
| Time on air | 371 ms for 24 bytes |

Any power the local rules allow works. Our example tag uses 14 dBm.

## Layout (24 bytes)

| Offset | Size | Type | Field | Unit / encoding |
|---|---|---|---|---|
| 0 | 1 | u8 | magic | always **0xA7** |
| 1 | 2 | u16 **big-endian** | tag ID | byte 1 = high byte of the ID as printed (e.g. `12 34` = tag `1234`) |
| 3 | 1 | u8 | seq | +1 per beacon, wraps 255 → 0 |
| 4 | 4 | i32 LE | lat | degrees × 1e7. lat = lon = 0 means "no fix" |
| 8 | 4 | i32 LE | lon | degrees × 1e7 |
| 12 | 2 | i16 LE | alt | decimetres. −9999 marks a test (fake) position |
| 14 | 2 | u16 LE | press | pascal / 2 (0 if no sensor) |
| 16 | 2 | i16 LE | temp | °C × 100 (0 if no sensor) |
| 18 | 2 | u16 LE | hum | %RH × 100 (0 if no sensor) |
| 20 | 2 | u16 LE | vbat | battery voltage in centivolts (e.g. 365 = 3.65 V) |
| 22 | 2 | u16 LE | crc | CRC-16 of bytes 0..21 |

All multi-byte fields are little-endian **except the tag ID**. (Historical reason: the example tag sends a packed C struct from a little-endian MCU, but byte-swaps its ID first so the on-air bytes read as the printed ID.)

**CRC**: CRC-16/CCITT-FALSE: polynomial 0x1021, initial value 0xFFFF, no input or output reflection, no final XOR. Check value: CRC of the ASCII string `123456789` = 0x29B1.

```c
uint16_t crc16(const uint8_t *d, uint16_t n) {
  uint16_t crc = 0xFFFF;
  for (uint16_t i = 0; i < n; i++) {
    crc ^= (uint16_t)d[i] << 8;
    for (uint8_t b = 0; b < 8; b++)
      crc = (crc & 0x8000) ? (uint16_t)((crc << 1) ^ 0x1021) : (uint16_t)(crc << 1);
  }
  return crc;
}
```

## Test vector

Tag `1234`, seq 7, position 1.234567, −23.456789 (a synthetic point in the ocean), altitude 123.4 m, 101 300 Pa, 25.12 °C, 61 %RH, 3.65 V:

```
A7 12 34 07 46 61 BC 00 2E C7 04 F2 D2 04 DA C5 D0 09 D4 17 6D 01 A8 83
```

`python3 tools/pm_beacon.py` encodes this vector and checks it.

## Rules a tag must follow

| Rule | Why |
|---|---|
| Unique 16-bit ID per tag, never 0x0000 | Records are keyed by tag ID. The example tag uses the CRC-16 of its MCU's unique ID; check for collisions in a fleet |
| Increment `seq` on every beacon | Receivers drop a beacon whose (ID, seq) they saw in the last 10 min as a duplicate. So do not send faster than one beacon per ~2.4 s (256 beacons in 10 min) |
| Exactly 24 bytes, CRC correct | Anything else is ignored |
| Beacon every 1 to 2 min, with random jitter (e.g. 60 ± 10 s) | The gateway keeps at most one record per tag every 10 min by default (`RATE`), so faster beacons only add reception chances. Jitter avoids two tags colliding every time |
| Send lat = lon = 0 until the first GNSS fix | The website then shows "no GPS position yet" instead of a point at 0, 0 |

Beacons are not acknowledged. A tag that also logs positions locally (like the example tag) keeps a full history; PangoMesh delivers a sampled, near-real-time view.

## What happens to each field

| Field | Relays | Gateway radio | Pi database | Iridium message | Website |
|---|---|---|---|---|---|
| ID, seq | forwarded (raw beacon) | yes | yes | yes | yes |
| lat, lon | forwarded | yes | yes | yes, rounded to ~1.2 m / ~2.4 m ([uplink-format.md](uplink-format.md)) | team: exact; public: coarse cell |
| alt | forwarded | yes | yes | no | no |
| vbat | forwarded | yes | yes | yes, 10 mV steps, 2.00 to 4.55 V | yes |
| press, temp, hum | forwarded | kept in RAM, not printed | no | no | no |

Relays forward the raw 24 bytes unchanged inside their DATA frames, so the tag's CRC is checked again at the gateway (end-to-end integrity).

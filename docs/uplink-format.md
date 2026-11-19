# Iridium uplink format

The Raspberry Pi packs the records collected from the gateway radio into one binary message per wake-up and sends it over Iridium (RockBLOCK 9704, Iridium Messaging Transport, RAW topic). The web server decodes it with the same module. The canonical implementation is [`gateway/pm_uplink.py`](../gateway/pm_uplink.py) (`pack`, `unpack`), tested by [`gateway/test_uplink.py`](../gateway/test_uplink.py).

Everything is little-endian, no padding. Byte 0 is the magic **0x50** (ASCII `P`), byte 1 the version. The Pi sends **v3** when the gateway radio firmware answers `RL` (current), **v2** otherwise. v1 is still decoded.

## v2 (compact)

Header, 8 bytes:

| Offset | Size | Field |
|---|---|---|
| 0 | 1 | magic 0x50 |
| 1 | 1 | version 2 |
| 2 | 2 | gateway ID (u16) |
| 4 | 4 | pack time, unix UTC seconds (u32). 0 = the gateway had no UTC |

Then n records of 12 bytes, n = (length − 8) / 12:

| Offset | Size | Field | Encoding |
|---|---|---|---|
| 0 | 2 | tag ID | u16 |
| 2 | 1 | seq | low byte of the beacon seq |
| 3 | 3 | lat | i24, units of 180 / 2²⁴ degrees (~1.2 m). lat = lon = 0: no fix |
| 6 | 3 | lon | i24, units of 360 / 2²⁴ degrees (~2.4 m at the equator) |
| 9 | 2 | age | u16, minutes between first reception and pack time (65535 = older) |
| 11 | 1 | battery | u8, centivolts − 200: 0 = 2.00 V or less, 255 = 4.55 V or more |

## v3 (current): v2 plus the relays the gateway hears

| Part | Size | Content |
|---|---|---|
| Header | 8 B | as v2, version 3 |
| Relay count | 1 B | u8 (0 = no relay heard; still sent, e.g. at installation) |
| Relays | 5 B each | u16 relay ID, u8 hops to the gateway (1 = direct), i8 RSSI of the last frame the gateway heard from it (dBm), u8 minutes since the gateway last heard it (255 = 255 or more) |
| Records | 12 B each | exactly as v2. n = (length − 9 − 5 · relays) / 12 |

## v1 (full records, first version)

Header 10 B: magic, version 1, u16 gateway, u32 pack time, u16 n. Then n × 23 B: u16 tag, u8 seq, i32 lat × 1e7, i32 lon × 1e7, i16 alt dm, u16 vbat cV, u32 age s, u16 via (0xFFFF = heard by the gateway itself), i8 rssi, u8 hops. Use it with `pm_gateway.py --format 1` if you need the relay path and altitude over the air.

## Time of a record

heard time = pack time − age. When the pack time is 0 (gateway without UTC), the server uses the Iridium/Cloudloop receive time instead of the pack time. Ages are whole minutes in v2/v3, so the server treats the same tag + seq + fix state within 150 s as the same beacon (a record can be re-sent in a later message if a send was not confirmed).

## Which records go in a message

- Every record not yet reported, oldest first, up to the message budget (`--budget`, default 5000 B: 416 records in v2). What does not fit goes in the next message.
- A record is marked as sent only when the modem reports the message sent (or accepted, with `--handoff`). Otherwise it is retried next cycle: nothing is lost, it arrives later.
- The relay path, RSSI and altitude stay in the Pi's SQLite database (download on site).
- The first cycle after the batteries are plugged in always sends, even with no records: an 8 B (v2) or 9 B + 5 B per relay (v3) "gateway alive" message.

## Size examples

| Content | v2 | v3 (2 relays) |
|---|---|---|
| Nothing (installation check) | 8 B | 19 B |
| 1 record | 20 B | 31 B |
| 3 tags × 6 records (1 h at `RATE` 10) | 224 B | 235 B |

Iridium bills a minimum size per message; see [costs.md](costs.md).

## Example (synthetic)

`500285DEFD45FB6AE5BE40000000000000000083` (20 bytes) decodes as: v2, gateway `DE85`, pack time 1794852349 (2026-11-16 18:05:49 UTC), one record: tag `BEE5`, seq 64, no fix, age 0, 3.31 V.

```sh
cd gateway && python3 -c "import pm_uplink; print(pm_uplink.unpack(bytes.fromhex('500285DEFD45FB6AE5BE40000000000000000083')))"
```

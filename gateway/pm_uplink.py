"""PangoMesh Iridium uplink formats. Shared by the Pi gateway (pack) and the web server (unpack).

Little-endian, no padding. Byte 0 = magic 0x50 ('P'), byte 1 = version.

v2 (compact, default since 2026-11-16): 8 B header + 12 B per record (the Pi sends every unsent record)
  Header (8 B):  u8 magic, u8 version (2), u16 gateway id, u32 pack time (unix UTC s, 0 = unknown)
  Record (12 B):
    0  u16  tag id
    2  u8   tag beacon seq (low byte)
    3  i24  lat, units of 180/2^24 deg (~1.2 m); lat = lon = 0 means no fix
    6  i24  lon, units of 360/2^24 deg (~2.4 m at the equator)
    9  u16  age in minutes between first reception and pack time (65535 = older)
    11 u8   tag battery: cV - 200 (0 = 2.00 V or less, 255 = 4.55 V or more)
  n = (len - 8) / 12. A tag may appear several times (one record per stored beacon). Relay path, rssi, altitude stay in the gateway SQLite (download on site).

v3 (2026-11-19): v2 plus the relays the gateway radio hears, between the header and the records
  Header (8 B):  as v2, version 3
  u8 n_relays (0 = the gateway radio heard no relay; still useful at installation)
  Relay (5 B each):
    0  u16  relay id
    2  u8   relay hops to the gateway (1 = direct)
    3  i8   rssi of the last frame the gateway heard from it (dBm)
    4  u8   minutes since the gateway last heard it, at pack time (255 = 255 or more)
  then records exactly as v2 (12 B each). n_records = (len - 9 - 5 n_relays) / 12.

v1 (full records, 2026-10): header 10 B (magic, 1, u16 gw, u32 pack time, u16 n) + n x 23 B
  (u16 tag, u8 seq, i32 lat e7, i32 lon e7, i16 alt dm, u16 vbat cV, u32 age s, u16 via, i8 rssi, u8 hops).

The heard time of a record = pack time - age (or the Cloudloop receive time - age when pack time is 0).
"""
import struct

MAGIC = 0x50
VERSION = 2
MAX_BYTES = 100_000  # IMT limit

# v1
HDR1 = struct.Struct("<BBHIH")
REC1 = struct.Struct("<HBiihHIHbB")
VIA_GATEWAY = 0xFFFF
# v2
HDR2 = struct.Struct("<BBHI")
REC2_LEN = 12
# v3
RELAY3 = struct.Struct("<HBbB")
MAX_RELAYS3 = 255
LAT_UNIT = 180 / (1 << 24)
LON_UNIT = 360 / (1 << 24)

# kept for older callers
HDR, REC = HDR1, REC1


def _i24(v):
    v = max(-(1 << 23), min((1 << 23) - 1, int(round(v))))
    return (v & 0xFFFFFF).to_bytes(3, "little")


def _from_i24(b):
    v = int.from_bytes(b, "little")
    return v - (1 << 24) if v & 0x800000 else v


def pack(gateway_id, pack_time, records, version=VERSION, relays=None):
    """records: dicts with tag, seq, lat, lon (deg*1e7), vbat (cV), age (s); v1 also alt, via, rssi, hops.
    v3 also takes relays: dicts with id, hops, rssi (dBm), age_s (s since the gateway last heard it)."""
    if version == 1:
        return pack_v1(gateway_id, pack_time, records)
    body = bytearray()
    if version == 3:
        relays = list(relays or [])
        if len(relays) > MAX_RELAYS3:
            raise ValueError(f"{len(relays)} relays, at most {MAX_RELAYS3}")
        body.append(len(relays))
        for x in relays:
            body += RELAY3.pack(x["id"] & 0xFFFF, max(0, min(255, int(x["hops"]))),
                                max(-128, min(127, int(x["rssi"]))), max(0, min(255, int(x["age_s"]) // 60)))
    elif version != 2:
        raise ValueError(f"unknown version {version}")
    for r in records:
        lat_deg, lon_deg = r["lat"] / 1e7, r["lon"] / 1e7
        body += r["tag"].to_bytes(2, "little") + bytes([r["seq"] & 0xFF])
        body += _i24(lat_deg / LAT_UNIT) + _i24(lon_deg / LON_UNIT)
        body += min(0xFFFF, max(0, int(r["age"]) // 60)).to_bytes(2, "little")
        body += bytes([max(0, min(255, int(r["vbat"]) - 200))])
    msg = HDR2.pack(MAGIC, version, gateway_id, pack_time & 0xFFFFFFFF) + bytes(body)
    if len(msg) > MAX_BYTES:
        raise ValueError(f"message {len(msg)} B exceeds the IMT limit")
    return msg


def pack_v1(gateway_id, pack_time, records):
    body = bytearray()
    n = 0
    for r in records:
        via = VIA_GATEWAY if r.get("via") is None else r["via"]
        body += REC1.pack(r["tag"], r["seq"] & 0xFF, r["lat"], r["lon"], max(-32768, min(32767, r["alt"])),
                          r["vbat"] & 0xFFFF, max(0, min(0xFFFFFFFF, int(r["age"]))), via,
                          max(-128, min(127, r["rssi"])), r["hops"] & 0xFF)
        n += 1
    msg = HDR1.pack(MAGIC, 1, gateway_id, pack_time & 0xFFFFFFFF, n) + bytes(body)
    if len(msg) > MAX_BYTES:
        raise ValueError(f"message {len(msg)} B exceeds the IMT limit")
    return msg


def max_records(budget_bytes=MAX_BYTES, version=VERSION, n_relays=0):
    if version == 1:
        return (budget_bytes - HDR1.size) // REC1.size
    if version == 3:
        return max(0, (budget_bytes - HDR2.size - 1 - RELAY3.size * n_relays) // REC2_LEN)
    return (budget_bytes - HDR2.size) // REC2_LEN


def unpack(msg):
    if len(msg) < 2 or msg[0] != MAGIC or msg[1] not in (1, 2, 3):
        raise ValueError(f"not a PangoMesh message (bytes {msg[:2].hex()})")
    if msg[1] == 1:
        return unpack_v1(msg)
    if len(msg) < HDR2.size:
        raise ValueError(f"v{msg[1]} message of {len(msg)} B is shorter than its header")
    _, ver, gw, t = HDR2.unpack_from(msg, 0)
    start, relays = HDR2.size, []
    if ver == 3:
        if len(msg) < HDR2.size + 1:
            raise ValueError("v3 message without its relay count")
        n_rel = msg[HDR2.size]
        start = HDR2.size + 1 + RELAY3.size * n_rel
        if len(msg) < start:
            raise ValueError(f"v3 length {len(msg)} too short for {n_rel} relays")
        for i in range(n_rel):
            rid, hops, rssi, age_min = RELAY3.unpack_from(msg, HDR2.size + 1 + RELAY3.size * i)
            relays.append(dict(id=rid, hops=hops, rssi=rssi, age_s=age_min * 60,
                               heard_utc=(t - age_min * 60) if t else None))
    if (len(msg) - start) % REC2_LEN:
        raise ValueError(f"v{ver} length {len(msg)}: records part is not a multiple of 12")
    recs = []
    for off in range(start, len(msg), REC2_LEN):
        b = msg[off:off + REC2_LEN]
        lat = _from_i24(b[3:6]) * LAT_UNIT
        lon = _from_i24(b[6:9]) * LON_UNIT
        age_min = int.from_bytes(b[9:11], "little")
        recs.append(dict(tag=int.from_bytes(b[0:2], "little"), seq=b[2],
                         lat=round(lat, 6), lon=round(lon, 6), fix=bool(lat or lon),
                         age_s=age_min * 60, vbat=(b[11] + 200) / 100,
                         heard_utc=(t - age_min * 60) if t else None))
    out = dict(version=ver, gateway=gw, pack_time=t, records=recs)
    if ver == 3:
        out["relays"] = relays
    return out


def unpack_v1(msg):
    magic, ver, gw, t, n = HDR1.unpack_from(msg, 0)
    if len(msg) != HDR1.size + n * REC1.size:
        raise ValueError(f"length {len(msg)} does not match {n} records")
    recs = []
    for i in range(n):
        tag, seq, lat, lon, alt, vbat, age, via, rssi, hops = REC1.unpack_from(msg, HDR1.size + i * REC1.size)
        recs.append(dict(tag=tag, seq=seq, lat=lat, lon=lon, alt=alt, vbat=vbat, age=age,
                         via=None if via == VIA_GATEWAY else via, rssi=rssi, hops=hops,
                         heard_utc=(t - age) if t else None))
    return dict(version=1, gateway=gw, pack_time=t, records=recs)

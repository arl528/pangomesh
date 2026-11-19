#!/usr/bin/env python3
"""Encode and decode the 24-byte PangoMesh tag beacon (magic 0xA7). Reference for people building a tag.

  python3 tools/pm_beacon.py                  # self-test with the example vector of docs/beacon-format.md
  python3 tools/pm_beacon.py A7123407...      # decode a beacon given as hex (spaces allowed)

The canonical definition is firmware/common/pm_proto.h; this file mirrors it for host-side use.
"""
import struct
import sys

MAGIC = 0xA7
LEN = 24
_BODY = struct.Struct("<iihHhHH")   # lat, lon, alt, press, temp, hum, vbat (little-endian)


def crc16(data):
    """CRC-16/CCITT-FALSE: poly 0x1021, init 0xFFFF, no reflection, no final XOR."""
    crc = 0xFFFF
    for b in data:
        crc ^= b << 8
        for _ in range(8):
            crc = ((crc << 1) ^ 0x1021) & 0xFFFF if crc & 0x8000 else (crc << 1) & 0xFFFF
    return crc


def encode(tag_id, seq, lat_e7=0, lon_e7=0, alt_dm=0, press_pa2=0, temp_c100=0, hum_c100=0, vbat_cv=0):
    """Returns the 24 bytes to transmit. lat/lon in degrees x 1e7 (0, 0 = no fix)."""
    b = bytes([MAGIC, (tag_id >> 8) & 0xFF, tag_id & 0xFF, seq & 0xFF])     # tag id: big-endian
    b += _BODY.pack(lat_e7, lon_e7, alt_dm, press_pa2, temp_c100, hum_c100, vbat_cv)
    return b + struct.pack("<H", crc16(b))                                 # CRC: little-endian


def decode(b):
    """Returns a dict, or raises ValueError for anything that is not a valid beacon."""
    b = bytes(b)
    if len(b) != LEN or b[0] != MAGIC:
        raise ValueError("not a PangoMesh beacon (length or magic)")
    if crc16(b[:22]) != struct.unpack_from("<H", b, 22)[0]:
        raise ValueError("CRC mismatch")
    lat, lon, alt, press, temp, hum, vbat = _BODY.unpack_from(b, 4)
    return dict(id=(b[1] << 8) | b[2], seq=b[3], lat=lat / 1e7, lon=lon / 1e7, fix=bool(lat or lon),
                alt_m=alt / 10, press_pa=press * 2, temp_c=temp / 100, hum_pct=hum / 100, vbat_v=vbat / 100)


EXAMPLE_HEX = "A7 12 34 07 46 61 BC 00 2E C7 04 F2 D2 04 DA C5 D0 09 D4 17 6D 01 A8 83"


def _selftest():
    assert crc16(b"123456789") == 0x29B1                      # standard check value of CRC-16/CCITT-FALSE
    ex = encode(0x1234, 7, 12345670, -234567890, 1234, 50650, 2512, 6100, 365)
    assert ex == bytes.fromhex(EXAMPLE_HEX), ex.hex(" ").upper()
    d = decode(ex)
    assert (d["id"], d["seq"], d["lat"], d["lon"], d["fix"], d["vbat_v"]) == (0x1234, 7, 1.234567, -23.456789, True, 3.65)
    for bad in (ex[:-1], b"\xA6" + ex[1:], ex[:-1] + bytes([ex[-1] ^ 1])):
        try:
            decode(bad)
            raise SystemExit("bad beacon accepted")
        except ValueError:
            pass
    assert decode(encode(0xFFFF, 255))["fix"] is False
    print("beacon tests passed:", EXAMPLE_HEX)


if __name__ == "__main__":
    if len(sys.argv) > 1:
        print(decode(bytes.fromhex("".join(sys.argv[1:]))))
    else:
        _selftest()

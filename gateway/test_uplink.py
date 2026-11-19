#!/usr/bin/env python3
"""Round-trip tests of the uplink formats:  python3 test_uplink.py"""
import pm_uplink

recs = [dict(tag=0x0AEA, seq=55, lat=-123456700, lon=987654300, alt=-9999, vbat=363, age=125, via=None, rssi=-74, hops=0),
        dict(tag=0x34D6, seq=255, lat=0, lon=0, alt=0, vbat=371, age=1067, via=0xD242, rssi=-62, hops=2)]
T = 1792093757

# v1 (full records)
msg = pm_uplink.pack(0xDE85, T, recs, 1)
assert len(msg) == 10 + 2 * 23, len(msg)
out = pm_uplink.unpack(msg)
assert out["version"] == 1 and out["gateway"] == 0xDE85 and out["pack_time"] == T
for a, b in zip(recs, out["records"]):
    for k in a:
        assert a[k] == b[k], (k, a[k], b[k])
assert out["records"][1]["heard_utc"] == T - 1067
assert pm_uplink.unpack(pm_uplink.pack(1, 0, [], 1))["records"] == []
assert pm_uplink.unpack(pm_uplink.pack(1, 0, recs, 1))["records"][0]["heard_utc"] is None
try:
    pm_uplink.unpack(msg[:-1]); raise SystemExit("truncated v1 message accepted")
except ValueError:
    pass

# v2 (compact, the default)
m2 = pm_uplink.pack(0xDE85, T, recs)
assert m2[1] == 2 and len(m2) == 8 + 2 * 12, len(m2)
d2 = pm_uplink.unpack(m2)
assert d2["version"] == 2 and "relays" not in d2 and len(d2["records"]) == 2
assert d2["records"][0]["tag"] == 0x0AEA and abs(d2["records"][0]["lat"] - (-12.34567)) < 1e-4 and d2["records"][0]["fix"]
assert d2["records"][1]["fix"] is False and d2["records"][1]["age_s"] == 1067 // 60 * 60
assert len(pm_uplink.pack(0xDE85, 0, [])) == 8 and pm_uplink.unpack(pm_uplink.pack(0xDE85, 0, []))["records"] == []

# v3 (v2 + relays heard by the gateway radio)
rel = [dict(id=0xD242, hops=1, rssi=-81, age_s=125), dict(id=0x22D6, hops=2, rssi=-200, age_s=10 ** 6)]
m3 = pm_uplink.pack(0xDE85, T, recs, 3, rel)
assert m3[1] == 3 and len(m3) == 8 + 1 + 2 * 5 + 2 * 12, len(m3)
d3 = pm_uplink.unpack(m3)
assert d3["version"] == 3 and len(d3["records"]) == 2
assert d3["records"] == d2["records"], "v3 records must decode exactly like v2"
r0, r1 = d3["relays"]
assert (r0["id"], r0["hops"], r0["rssi"], r0["age_s"], r0["heard_utc"]) == (0xD242, 1, -81, 120, T - 120)
assert (r1["id"], r1["hops"], r1["rssi"], r1["age_s"]) == (0x22D6, 2, -128, 255 * 60)   # clamped
e3 = pm_uplink.pack(0xDE85, 0, [], 3, [])                     # installation, nothing heard yet
assert len(e3) == 9 and pm_uplink.unpack(e3) == dict(version=3, gateway=0xDE85, pack_time=0, records=[], relays=[])
only_rel = pm_uplink.unpack(pm_uplink.pack(0xDE85, 0, [], 3, rel[:1]))
assert only_rel["records"] == [] and only_rel["relays"][0]["heard_utc"] is None
for bad in (m3[:-1], m3[:8], m3[:12], m3 + b"\0"):
    try:
        pm_uplink.unpack(bad); raise SystemExit(f"bad v3 message of {len(bad)} B accepted")
    except ValueError:
        pass
try:
    pm_uplink.pack(1, 0, [], 4); raise SystemExit("unknown version packed")
except ValueError:
    pass
assert pm_uplink.max_records(5000, 3, 2) == (5000 - 8 - 1 - 10) // 12
print(f"uplink tests passed (v1 {len(msg)} B, v2 {len(m2)} B, v3 {len(m3)} B for 2 records; "
      f"{pm_uplink.max_records(5000)} v2 records fit in 5 kB)")

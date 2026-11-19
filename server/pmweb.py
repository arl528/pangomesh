"""PangoMesh tracking app core: SQLite store, ingestion, queries, public coarsening, team login.

Stdlib only (Python >= 3.9). The message format is decoded by gateway/pm_uplink.py (not re-implemented).
"""
import base64
import hashlib
import hmac
import json
import math
import os
import secrets
import sqlite3
import sys
import time
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "gateway"))
import pm_uplink  # noqa: E402

# Live data lives OUTSIDE the repository (never commit or file-sync a live SQLite file or secrets).
DATA_DIR = os.environ.get("PMWEB_DATA", os.path.expanduser("~/.local/share/pangomesh-web"))
DEFAULT_DB = os.path.join(DATA_DIR, "tracking.db")

# Public (anti-poaching) rule: coarsen + delay, never show gateways/relays. Adjust per species and site (SECURITY.md).
PUBLIC_GRID_DEG = float(os.environ.get("PMWEB_PUBLIC_GRID_DEG", "0.05"))   # ~5.5 km at the equator
PUBLIC_DELAY_S = int(float(os.environ.get("PMWEB_PUBLIC_DELAY_H", "48")) * 3600)
SESSION_DAYS = 14
# v2 ages are whole minutes and pack times differ by seconds between messages, so a re-sent beacon's heard time
# can move by up to ~1 min. Same tag + seq (u8) + fix state within this window = same beacon.
DUP_WINDOW_S = 150

SCHEMA = """
CREATE TABLE IF NOT EXISTS messages (
  id INTEGER PRIMARY KEY,
  payload_sha256 TEXT NOT NULL UNIQUE,       -- idempotency key: same bytes = same message
  payload BLOB NOT NULL,                      -- raw Iridium payload, always kept
  received_utc INTEGER,                       -- Cloudloop receive time (unix s), if known
  ingested_utc INTEGER NOT NULL,
  source TEXT NOT NULL,                       -- webhook | poll | import | fake
  cloudloop_id TEXT,                          -- Cloudloop message / record id, if known
  thing_id TEXT,
  meta_json TEXT,                             -- the delivery envelope (Lingo JSON), minus the payload
  version INTEGER, gateway INTEGER, pack_time INTEGER,
  decode_error TEXT
);
CREATE TABLE IF NOT EXISTS records (
  id INTEGER PRIMARY KEY,
  message_id INTEGER NOT NULL REFERENCES messages(id),
  gateway INTEGER NOT NULL,
  tag INTEGER NOT NULL,
  seq INTEGER NOT NULL,
  heard_utc INTEGER NOT NULL,
  fix INTEGER NOT NULL,
  lat REAL, lon REAL,
  vbat REAL,
  fake INTEGER NOT NULL DEFAULT 0
);  -- a beacon re-sent in a later message is stored once: same tag, seq, fix and heard time within DUP_WINDOW_S
CREATE INDEX IF NOT EXISTS records_tag_time ON records(tag, heard_utc);
CREATE TABLE IF NOT EXISTS relay_reports (    -- v3: one row per relay the gateway radio heard, per message
  id INTEGER PRIMARY KEY,
  message_id INTEGER NOT NULL REFERENCES messages(id),
  gateway INTEGER NOT NULL,
  relay INTEGER NOT NULL,
  hops INTEGER,
  rssi INTEGER,
  heard_utc INTEGER NOT NULL,
  fake INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS relay_reports_gw_relay ON relay_reports(gateway, relay);
CREATE INDEX IF NOT EXISTS relay_reports_msg ON relay_reports(message_id);
CREATE TABLE IF NOT EXISTS sites (           -- positions typed or clicked in by the team (gateways, relays)
  kind TEXT NOT NULL CHECK (kind IN ('gateway', 'relay')),
  id INTEGER NOT NULL,
  lat REAL NOT NULL, lon REAL NOT NULL,
  note TEXT,
  set_by TEXT, set_utc INTEGER NOT NULL,
  PRIMARY KEY (kind, id)
);
CREATE TABLE IF NOT EXISTS users (
  name TEXT PRIMARY KEY, pw_hash TEXT NOT NULL, created_utc INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS sessions (
  token_sha256 TEXT PRIMARY KEY, user TEXT NOT NULL, expires_utc INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS kv (k TEXT PRIMARY KEY, v TEXT);
"""


def connect(path=None):
    path = path or os.environ.get("PMWEB_DB", DEFAULT_DB)
    if path != ":memory:":
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    con = sqlite3.connect(path, timeout=10, check_same_thread=False)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA journal_mode=WAL") if path != ":memory:" else None
    con.execute("PRAGMA foreign_keys=ON")
    con.executescript(SCHEMA)
    return con


def now():
    return int(time.time())


def iso(t):
    return None if t is None else datetime.fromtimestamp(t, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_time(v):
    """ISO-8601 string, unix seconds, or a Cloudloop receivedAt dict -> unix s (or None)."""
    if v is None or v == "":
        return None
    if isinstance(v, (int, float)):
        return int(v / 1000) if v > 1e11 else int(v)
    if isinstance(v, dict):
        d = {k.lower(): int(x) for k, x in v.items() if str(x).lstrip("-").isdigit()}
        if "year" in d:
            return int(datetime(d["year"], d.get("month", 1), d.get("day", 1), d.get("hour", 0),
                                d.get("minute", 0), d.get("second", 0), tzinfo=timezone.utc).timestamp())
        return None
    s = str(v).strip()
    if s.isdigit():
        return parse_time(int(s))
    s = s.replace("Z", "+00:00")
    dt = datetime.fromisoformat(s)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return int(dt.timestamp())


# ---------------------------------------------------------------- ingestion

def ingest(con, payload, source, received_utc=None, cloudloop_id=None, thing_id=None, meta=None, fake=False):
    """Store one Iridium payload, its decoded records and (v3) relay reports. Idempotent. Returns (message_id, new: bool)."""
    payload = bytes(payload)
    sha = hashlib.sha256(payload).hexdigest()
    row = con.execute("SELECT id, cloudloop_id, received_utc FROM messages WHERE payload_sha256=?", (sha,)).fetchone()
    if row:
        # Fill in what an earlier delivery path did not know (e.g. import first, then the poller/webhook).
        con.execute("UPDATE messages SET cloudloop_id=COALESCE(cloudloop_id, ?), received_utc=COALESCE(received_utc, ?),"
                    " thing_id=COALESCE(thing_id, ?) WHERE id=?", (cloudloop_id, received_utc, thing_id, row["id"]))
        con.commit()
        return row["id"], False
    try:
        d = pm_uplink.unpack(payload)
        err = None
    except Exception as e:  # keep undecodable payloads: they are still Iridium airtime we paid for
        d, err = None, f"{type(e).__name__}: {e}"
    cur = con.execute(
        "INSERT INTO messages(payload_sha256,payload,received_utc,ingested_utc,source,cloudloop_id,thing_id,meta_json,"
        "version,gateway,pack_time,decode_error) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
        (sha, payload, received_utc, now(), source, cloudloop_id, thing_id,
         json.dumps(meta, sort_keys=True) if meta is not None else None,
         d and d["version"], d and d["gateway"], d and d["pack_time"], err))
    mid = cur.lastrowid
    if d:
        for r in d["records"]:
            heard = r["heard_utc"]
            if d["version"] == 1:
                age = r["age"]
                lat, lon = r["lat"] / 1e7, r["lon"] / 1e7
                fix = bool(r["lat"] or r["lon"])
                vbat = r["vbat"] / 100
            else:
                age = r["age_s"]
                lat, lon, fix, vbat = r["lat"], r["lon"], r["fix"], r["vbat"]
            if heard is None:  # pack time unknown: use the Cloudloop receive time
                heard = (received_utc or now()) - age
            if con.execute("SELECT 1 FROM records WHERE tag=? AND seq=? AND fix=? AND abs(heard_utc-?)<=?",
                           (r["tag"], r["seq"], int(fix), heard, DUP_WINDOW_S)).fetchone():
                continue
            con.execute("INSERT INTO records(message_id,gateway,tag,seq,heard_utc,fix,lat,lon,vbat,fake)"
                        " VALUES (?,?,?,?,?,?,?,?,?,?)",
                        (mid, d["gateway"], r["tag"], r["seq"], heard, int(fix),
                         lat if fix else None, lon if fix else None, vbat, int(fake)))
        for x in d.get("relays", ()):  # v3 only; an empty list (no relay heard) is recorded by the message itself
            heard = x["heard_utc"]
            if heard is None:  # pack time unknown: same rule as records
                heard = (received_utc or now()) - x["age_s"]
            con.execute("INSERT INTO relay_reports(message_id,gateway,relay,hops,rssi,heard_utc,fake)"
                        " VALUES (?,?,?,?,?,?,?)", (mid, d["gateway"], x["id"], x["hops"], x["rssi"], heard, int(fake)))
    con.commit()
    return mid, True


def decode_payload_field(v):
    """Cloudloop gives the payload base64 (inferred from the docs examples). Accept hex too."""
    s = "".join(str(v).split())
    if s and len(s) % 2 == 0 and all(c in "0123456789abcdefABCDEF" for c in s):
        b = bytes.fromhex(s)
        if b[:1] == bytes([pm_uplink.MAGIC]):
            return b
    return base64.b64decode(s + "=" * (-len(s) % 4), validate=False)


def _find(obj, *names):
    """First value found for any of the keys (case-insensitive), searched depth-first."""
    want = {n.lower() for n in names}
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k.lower() in want and v not in (None, ""):
                return v
        for v in obj.values():
            r = _find(v, *names)
            if r is not None:
                return r
    elif isinstance(obj, list):
        for v in obj:
            r = _find(v, *names)
            if r is not None:
                return r
    return None


def parse_lingo(body):
    """Cloudloop Lingo MO JSON (webhook body or Data/GetLingoMo result) -> dict for ingest().

    Documented fields (knowledge.cloudloop.com/docs/destinations/http, /docs/api/get-message): id, receivedAt,
    identity{thingId,...}, message (payload), imt{cmid,topic,messageId,size}. Field names are matched loosely
    because the IMT example in the docs is incomplete; check the first real delivery.
    """
    if isinstance(body, (bytes, str)):
        body = json.loads(body)
    msg = body.get("message") if isinstance(body.get("message"), str) else _find(body, "message", "payload", "data")
    if msg is None:
        raise ValueError("no payload field (message/payload/data) in the Lingo JSON")
    payload = decode_payload_field(msg)
    meta = json.loads(json.dumps(body))
    meta.pop("message", None)
    return dict(payload=payload,
                received_utc=parse_time(_find(body, "receivedAt", "received", "at", "timestamp")),
                cloudloop_id=str(_find(body, "id", "messageId", "cmid") or "") or None,
                thing_id=_find(body, "thingId", "thing"),
                meta=meta)


# ---------------------------------------------------------------- queries

def coarsen(lat, lon, grid=PUBLIC_GRID_DEG):
    """Centre of the grid cell (public view)."""
    f = lambda v: (math.floor(v / grid) + 0.5) * grid
    return round(f(lat), 4), round(f(lon), 4)


# ---------------------------------------------------------------- manual positions (gateways, relays)

SITE_KINDS = ("gateway", "relay")


def parse_site(kind, sid, lat=None, lon=None, note=None, need_pos=True):
    """Validated (kind, id int, lat, lon, note) or ValueError with a message for the user."""
    if kind not in SITE_KINDS:
        raise ValueError("kind must be gateway or relay")
    s = str(sid).strip().upper()
    if not (1 <= len(s) <= 4) or any(c not in "0123456789ABCDEF" for c in s) or int(s, 16) == 0:
        raise ValueError("ID must be 1 to 4 hex digits, e.g. DE85")
    if not need_pos:
        return kind, int(s, 16), None, None, None
    try:
        la, lo = float(lat), float(lon)
    except (TypeError, ValueError):
        raise ValueError("latitude and longitude must be numbers")
    if not (math.isfinite(la) and math.isfinite(lo) and -90 <= la <= 90 and -180 <= lo <= 180):
        raise ValueError("latitude must be -90..90 and longitude -180..180")
    if la == 0 and lo == 0:
        raise ValueError("0, 0 is not a real position")
    note = None if note is None else str(note).strip()[:80] or None
    return kind, int(s, 16), round(la, 6), round(lo, 6), note


def set_site(con, kind, sid, lat, lon, note=None, user=None):
    kind, sid, lat, lon, note = parse_site(kind, sid, lat, lon, note)
    con.execute("INSERT INTO sites(kind,id,lat,lon,note,set_by,set_utc) VALUES (?,?,?,?,?,?,?)"
                " ON CONFLICT(kind,id) DO UPDATE SET lat=excluded.lat, lon=excluded.lon, note=excluded.note,"
                " set_by=excluded.set_by, set_utc=excluded.set_utc", (kind, sid, lat, lon, note, user, now()))
    con.commit()
    return dict(kind=kind, id=sid, hex=f"{sid:04X}", lat=lat, lon=lon, note=note)


def clear_site(con, kind, sid):
    kind, sid, *_ = parse_site(kind, sid, need_pos=False)
    n = con.execute("DELETE FROM sites WHERE kind=? AND id=?", (kind, sid)).rowcount
    con.commit()
    return n


def sites(con):
    return [dict(kind=r["kind"], id=r["id"], hex=f"{r['id']:04X}", lat=r["lat"], lon=r["lon"], note=r["note"],
                 set_by=r["set_by"], set_utc=r["set_utc"])
            for r in con.execute("SELECT * FROM sites ORDER BY kind, id")]


def state(con, team, t_now=None, include_fake=True):
    """Everything the map needs. team=False applies the public rule."""
    t_now = t_now or now()
    cutoff = t_now if team else t_now - PUBLIC_DELAY_S
    fk = "" if include_fake else " AND fake=0"
    tags = []
    for (tag,) in con.execute(f"SELECT DISTINCT tag FROM records WHERE heard_utc<=?{fk} ORDER BY tag", (cutoff,)):
        last = con.execute(f"SELECT * FROM records WHERE tag=? AND heard_utc<=?{fk} ORDER BY heard_utc DESC, id DESC"
                           " LIMIT 1", (tag, cutoff)).fetchone()
        fixr = con.execute(f"SELECT * FROM records WHERE tag=? AND fix=1 AND heard_utc<=?{fk}"
                           " ORDER BY heard_utc DESC LIMIT 1", (tag, cutoff)).fetchone()
        t = dict(id=tag, hex=f"{tag:04X}", last_heard_utc=last["heard_utc"], last_seq=last["seq"],
                 vbat=last["vbat"], has_fix_now=bool(last["fix"]), fake=bool(last["fake"]))
        if fixr:
            if team:
                t.update(lat=fixr["lat"], lon=fixr["lon"], fix_utc=fixr["heard_utc"], gateway=fixr["gateway"])
            else:
                t["lat"], t["lon"] = coarsen(fixr["lat"], fixr["lon"])
                t["fix_utc"] = fixr["heard_utc"] // 86400 * 86400  # day only
                t["coarse_grid_deg"] = PUBLIC_GRID_DEG
        if not team:
            t["last_heard_utc"] = last["heard_utc"] // 3600 * 3600
            t.pop("last_seq")
        tags.append(t)
    out = dict(mode="team" if team else "public", now_utc=t_now, tags=tags,
               public_rule=dict(grid_deg=PUBLIC_GRID_DEG, delay_h=PUBLIC_DELAY_S / 3600, confirmed=False))
    if team:
        gws = []
        for r in con.execute("SELECT gateway, COUNT(*) n, MAX(COALESCE(received_utc, pack_time)) last_rx,"
                             " MAX(pack_time) last_pack FROM messages WHERE gateway IS NOT NULL GROUP BY gateway"):
            gws.append(dict(id=r["gateway"], hex=f"{r['gateway']:04X}", messages=r["n"],
                            last_message_utc=r["last_rx"], last_pack_utc=r["last_pack"]))
        # Fake = generated by manage.py fake (source 'fake' / fake rows); hidden like fake records when asked.
        mk = "" if include_fake else (" AND m.source!='fake' AND NOT EXISTS (SELECT 1 FROM relay_reports x"
                                      " WHERE x.message_id=m.id AND x.fake=1)")
        for g in gws:
            last3 = con.execute(f"SELECT m.id FROM messages m WHERE m.gateway=? AND m.version=3{mk}"
                                " ORDER BY COALESCE(m.received_utc, NULLIF(m.pack_time, 0), m.ingested_utc) DESC,"
                                " m.id DESC LIMIT 1", (g["id"],)).fetchone()
            # None = this gateway never sent v3; [] = its latest v3 message reported no relay
            g["relays_in_last_report"] = None if last3 is None else [
                f"{r['relay']:04X}" for r in con.execute("SELECT relay FROM relay_reports WHERE message_id=?"
                                                         " ORDER BY relay", (last3["id"],))]
        out["gateways"] = gws
        rk = "" if include_fake else " AND rr.fake=0"
        rel = []
        for r in con.execute(
                "SELECT rr.*, m.version, COALESCE(m.received_utc, NULLIF(m.pack_time, 0)) report_utc,"
                " m.pack_time, COUNT(*) OVER w reports,"
                " ROW_NUMBER() OVER (PARTITION BY rr.gateway, rr.relay ORDER BY COALESCE(m.received_utc,"
                " NULLIF(m.pack_time, 0), m.ingested_utc) DESC, rr.id DESC) rn"
                f" FROM relay_reports rr JOIN messages m ON m.id=rr.message_id WHERE 1=1{rk}"
                " WINDOW w AS (PARTITION BY rr.gateway, rr.relay) ORDER BY rr.gateway, rr.relay"):
            if r["rn"] != 1:
                continue
            ref = r["pack_time"] or r["report_utc"]
            rel.append(dict(id=r["relay"], hex=f"{r['relay']:04X}", gateway=f"{r['gateway']:04X}", hops=r["hops"],
                            rssi=r["rssi"], last_heard_utc=r["heard_utc"], last_report_utc=r["report_utc"],
                            reports=r["reports"], fake=bool(r["fake"]),
                            # v3 ages saturate at 255 min: the relay was heard at or before last_heard_utc
                            age_capped=ref is not None and ref - r["heard_utc"] >= 255 * 60))
        out["relays"] = rel
        out["sites"] = sites(con)          # team only: gateway / relay positions set by the team
        out["messages"] = [dict(id=r["id"], received_utc=r["received_utc"], pack_time=r["pack_time"],
                                size=r["size"], source=r["source"], gateway=r["gateway"], n=r["n"],
                                n_relays=r["n_relays"] if r["version"] == 3 else None,
                                decode_error=r["decode_error"], hex=r["hex"])
                           for r in con.execute("SELECT m.id, m.received_utc, m.pack_time, length(m.payload) size,"
                                                " m.source, m.gateway, m.decode_error, hex(m.payload) hex, m.version,"
                                                " (SELECT COUNT(*) FROM relay_reports x WHERE x.message_id=m.id) n_relays,"
                                                " (SELECT COUNT(*) FROM records r WHERE r.message_id=m.id) n"
                                                " FROM messages m ORDER BY COALESCE(m.received_utc, m.pack_time,"
                                                " m.ingested_utc) DESC LIMIT 50")]
    return out


def track(con, tag, team, since_utc=None, t_now=None, include_fake=True):
    t_now = t_now or now()
    cutoff = t_now if team else t_now - PUBLIC_DELAY_S
    fk = "" if include_fake else " AND fake=0"
    rows = con.execute(f"SELECT heard_utc, lat, lon, vbat FROM records WHERE tag=? AND fix=1 AND heard_utc<=?"
                       f" AND heard_utc>=?{fk} ORDER BY heard_utc", (tag, cutoff, since_utc or 0)).fetchall()
    if team:
        return [dict(t=r["heard_utc"], lat=r["lat"], lon=r["lon"], vbat=r["vbat"]) for r in rows]
    # Public: one point per (day, cell), consecutive duplicates merged.
    pts = []
    for r in rows:
        lat, lon = coarsen(r["lat"], r["lon"])
        day = r["heard_utc"] // 86400 * 86400
        if not pts or (pts[-1]["lat"], pts[-1]["lon"]) != (lat, lon):
            pts.append(dict(t=day, lat=lat, lon=lon))
    return pts


# ---------------------------------------------------------------- team login

def hash_pw(pw, salt=None):
    salt = salt or secrets.token_bytes(16)
    h = hashlib.scrypt(pw.encode(), salt=salt, n=2 ** 14, r=8, p=1, dklen=32)
    return f"scrypt$16384$8$1${salt.hex()}${h.hex()}"


def check_pw(pw, stored):
    try:
        _, n, r, p, salt, h = stored.split("$")
        got = hashlib.scrypt(pw.encode(), salt=bytes.fromhex(salt), n=int(n), r=int(r), p=int(p), dklen=32)
        return hmac.compare_digest(got.hex(), h)
    except Exception:
        return False


def add_user(con, name, pw):
    if len(pw) < 10:
        raise ValueError("password must be at least 10 characters")
    con.execute("INSERT OR REPLACE INTO users(name,pw_hash,created_utc) VALUES (?,?,?)", (name, hash_pw(pw), now()))
    con.commit()


def login(con, name, pw):
    row = con.execute("SELECT pw_hash FROM users WHERE name=?", (name,)).fetchone()
    if not row or not check_pw(pw, row["pw_hash"]):
        hash_pw(pw)  # same cost whether the user exists or not
        return None
    tok = secrets.token_urlsafe(32)
    con.execute("DELETE FROM sessions WHERE expires_utc<?", (now(),))
    con.execute("INSERT INTO sessions VALUES (?,?,?)",
                (hashlib.sha256(tok.encode()).hexdigest(), name, now() + SESSION_DAYS * 86400))
    con.commit()
    return tok


def session_user(con, tok):
    if not tok:
        return None
    row = con.execute("SELECT user FROM sessions WHERE token_sha256=? AND expires_utc>=?",
                      (hashlib.sha256(tok.encode()).hexdigest(), now())).fetchone()
    return row["user"] if row else None


def logout(con, tok):
    if tok:
        con.execute("DELETE FROM sessions WHERE token_sha256=?", (hashlib.sha256(tok.encode()).hexdigest(),))
        con.commit()

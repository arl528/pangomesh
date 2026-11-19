#!/usr/bin/env python3
"""Admin tool for the tracking app database.

  python3 manage.py adduser NAME                 # asks for the password (min 10 chars)
  python3 manage.py deluser NAME
  python3 manage.py import-fixtures              # 2 synthetic example messages (fixtures/example_messages.json)
  python3 manage.py import-hex HEX [--received 2026-11-16T21:12:08Z] [--id CLOUDLOOP_ID]
  python3 manage.py import-lingo FILE.json       # a saved Cloudloop Lingo JSON (webhook body / GetLingoMo)
  python3 manage.py fake [--tags 4] [--hours 72] [--center LAT,LON]   # fake messages (marked fake; default centre in the open ocean)
  python3 manage.py purge-fake                   # remove fake data again
  python3 manage.py list                         # messages + decoded records
All commands take --db PATH (default $PMWEB_DB or ~/.local/share/pangomesh-web/tracking.db).
"""
import argparse
import getpass
import json
import os
import random
import sys

import pmweb
from pmweb import pm_uplink


def import_fixtures(con, path=None):
    path = path or os.path.join(pmweb.HERE, "fixtures", "example_messages.json")
    out = []
    with open(path) as fh:
        fixtures = json.load(fh)
    for f in fixtures:
        out.append(pmweb.ingest(con, bytes.fromhex(f["hex"]), "import", pmweb.parse_time(f["received_utc"]),
                                meta={"note": f.get("note")}))
    return out


def fake(con, tags=4, hours=72, center=(1.0, -23.0), gateway=0xFA4E, end=None, seed=1):
    """Hourly v2 messages from a fake gateway; tags random-walk, some beacons without a fix."""
    rnd = random.Random(seed)
    end = end or pmweb.now()
    ids = [0xF000 + i for i in range(tags)]
    pos = {t: [center[0] + rnd.uniform(-0.01, 0.01), center[1] + rnd.uniform(-0.01, 0.01)] for t in ids}
    seq = {t: rnd.randrange(256) for t in ids}
    vb = {t: rnd.uniform(3.5, 3.9) for t in ids}
    n = 0
    for h in range(hours, 0, -1):
        pack_time = end - h * 3600 + rnd.randrange(60)
        recs = []
        for t in ids:
            if rnd.random() < 0.1:
                continue  # not heard this hour
            pos[t][0] += rnd.gauss(0, 0.0015)
            pos[t][1] += rnd.gauss(0, 0.0015)
            seq[t] = (seq[t] + rnd.randint(4, 12)) & 0xFF
            vb[t] -= 0.002
            fix = rnd.random() > 0.2
            recs.append(dict(tag=t, seq=seq[t], lat=int(pos[t][0] * 1e7) if fix else 0,
                             lon=int(pos[t][1] * 1e7) if fix else 0, vbat=int(vb[t] * 100),
                             age=rnd.randrange(0, 3000)))
        pmweb.ingest(con, pm_uplink.pack(gateway, pack_time, recs), "fake", pack_time + 20, fake=True)
        n += 1
    return n


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--db")
    sp = ap.add_subparsers(dest="cmd", required=True)
    sp.add_parser("adduser").add_argument("name")
    sp.add_parser("deluser").add_argument("name")
    sp.add_parser("import-fixtures").add_argument("file", nargs="?")
    p = sp.add_parser("import-hex"); p.add_argument("hex"); p.add_argument("--received"); p.add_argument("--id")
    sp.add_parser("import-lingo").add_argument("file")
    p = sp.add_parser("fake"); p.add_argument("--tags", type=int, default=4); p.add_argument("--hours", type=int, default=72)
    p.add_argument("--center", default="1.0,-23.0"); p.add_argument("--seed", type=int, default=1)
    sp.add_parser("purge-fake")
    sp.add_parser("list")
    a = ap.parse_args()
    con = pmweb.connect(a.db)

    if a.cmd == "adduser":
        pw = getpass.getpass("password: ")
        if pw != getpass.getpass("again: "):
            sys.exit("passwords differ")
        pmweb.add_user(con, a.name, pw)
        print("ok")
    elif a.cmd == "deluser":
        con.execute("DELETE FROM users WHERE name=?", (a.name,))
        con.execute("DELETE FROM sessions WHERE user=?", (a.name,))
        con.commit()
    elif a.cmd == "import-fixtures":
        for mid, new in import_fixtures(con, a.file):
            print(f"message {mid}: {'new' if new else 'already there'}")
    elif a.cmd == "import-hex":
        mid, new = pmweb.ingest(con, bytes.fromhex(a.hex), "import", pmweb.parse_time(a.received), a.id)
        print(f"message {mid}: {'new' if new else 'already there'}")
    elif a.cmd == "import-lingo":
        m = pmweb.parse_lingo(open(a.file, "rb").read())
        mid, new = pmweb.ingest(con, m["payload"], "import", m["received_utc"], m["cloudloop_id"], m["thing_id"], m["meta"])
        print(f"message {mid}: {'new' if new else 'already there'}")
    elif a.cmd == "fake":
        lat, lon = map(float, a.center.split(","))
        print(f"{fake(con, a.tags, a.hours, (lat, lon), seed=a.seed)} fake messages added")
    elif a.cmd == "purge-fake":
        ids = [r[0] for r in con.execute("SELECT id FROM messages WHERE source='fake'")]
        con.execute("DELETE FROM records WHERE fake=1")
        con.execute("DELETE FROM relay_reports WHERE fake=1")
        con.executemany("DELETE FROM relay_reports WHERE message_id=?", [(i,) for i in ids])
        con.executemany("DELETE FROM messages WHERE id=?", [(i,) for i in ids])
        con.commit()
        print(f"{len(ids)} fake messages removed")
    elif a.cmd == "list":
        for m in con.execute("SELECT * FROM messages ORDER BY COALESCE(received_utc, pack_time)"):
            print(f"#{m['id']} {m['source']:7} rx {pmweb.iso(m['received_utc'])} pack {pmweb.iso(m['pack_time'])} "
                  f"gw {m['gateway'] and format(m['gateway'], '04X')} {len(m['payload'])} B {m['decode_error'] or ''}")
            for r in con.execute("SELECT * FROM records WHERE message_id=?", (m["id"],)):
                print(f"    tag {r['tag']:04X} seq {r['seq']:3} heard {pmweb.iso(r['heard_utc'])} "
                      f"{'fix %.6f,%.6f' % (r['lat'], r['lon']) if r['fix'] else 'no fix'} {r['vbat']:.2f} V")
            for r in con.execute("SELECT * FROM relay_reports WHERE message_id=?", (m["id"],)):
                print(f"    relay {r['relay']:04X} hops {r['hops']} rssi {r['rssi']} dBm heard {pmweb.iso(r['heard_utc'])}")


if __name__ == "__main__":
    main()

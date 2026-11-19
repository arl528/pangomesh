#!/usr/bin/env python3
"""Pull new IMT messages from the Cloudloop Data API (option 2; the webhook is option 1).

  python3 cloudloop_poll.py --once            # one pass (e.g. from a systemd timer)
  python3 cloudloop_poll.py --interval 300    # loop
  python3 cloudloop_poll.py --once --dry-run  # print what would be ingested

Needs, in the environment (systemd: ~/.config/pangomesh-web/env, NEVER in the repository):
  PMWEB_CLOUDLOOP_TOKEN   API token (from Ground Control; the user generates it)
  PMWEB_CLOUDLOOP_THING   Thing id as the API expects it (the UI shows a short code; check with the first call)

API (knowledge.cloudloop.com/docs/api/get-message, fetched 2026-11-16): base https://api.cloudloop.com, token as a
query parameter, Data/GetMessageRecordsForThing?thing=&from=&to= (ISO-8601) -> messageRecords[] {id, at, size,
type, direction, ...}; Data/GetLingoMo?messageRecord=<id> -> the Lingo MO JSON with the payload.
UNTESTED against the real API (no token yet). Field names are handled loosely; check the first run with --dry-run.
"""
import argparse
import json
import os
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

import pmweb

BASE = os.environ.get("PMWEB_CLOUDLOOP_BASE", "https://api.cloudloop.com")


def call(path, **params):
    params["token"] = os.environ["PMWEB_CLOUDLOOP_TOKEN"]
    url = f"{BASE}/{path}?{urllib.parse.urlencode(params)}"
    req = urllib.request.Request(url, headers={"Accept": "application/json", "User-Agent": "pangomesh-web"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read())


def iso(dt):
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def poll_once(con, thing, dry_run=False, lookback_h=72):
    last = con.execute("SELECT v FROM kv WHERE k='cloudloop_poll_from'").fetchone()
    start = datetime.fromisoformat(last[0]) if last else datetime.now(timezone.utc) - timedelta(hours=lookback_h)
    end = datetime.now(timezone.utc)
    recs = call("Data/GetMessageRecordsForThing", thing=thing, **{"from": iso(start - timedelta(minutes=10)), "to": iso(end)})
    items = recs.get("messageRecords", []) if isinstance(recs, dict) else recs
    n_new = 0
    for it in items:
        if str(it.get("direction", "MO")).upper() not in ("MO", "MOBILE_ORIGINATED"):
            continue
        rid = str(it.get("id"))
        if con.execute("SELECT 1 FROM messages WHERE cloudloop_id=?", (rid,)).fetchone():
            continue
        lingo = call("Data/GetLingoMo", messageRecord=rid)
        m = pmweb.parse_lingo(lingo)
        m["cloudloop_id"] = rid
        m["received_utc"] = m["received_utc"] or pmweb.parse_time(it.get("at"))
        if dry_run:
            print(rid, m["received_utc"] and pmweb.iso(m["received_utc"]), m["payload"].hex())
            continue
        _, new = pmweb.ingest(con, m["payload"], "poll", m["received_utc"], rid, m["thing_id"] or thing, m["meta"])
        n_new += new
    if not dry_run:
        con.execute("INSERT OR REPLACE INTO kv VALUES ('cloudloop_poll_from', ?)", (end.isoformat(),))
        con.commit()
    return len(items), n_new


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--db")
    ap.add_argument("--once", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--interval", type=int, default=300)
    a = ap.parse_args()
    if not os.environ.get("PMWEB_CLOUDLOOP_TOKEN") or not os.environ.get("PMWEB_CLOUDLOOP_THING"):
        sys.exit("PMWEB_CLOUDLOOP_TOKEN and PMWEB_CLOUDLOOP_THING must be set (env file outside the repository)")
    con = pmweb.connect(a.db)
    while True:
        try:
            seen, new = poll_once(con, os.environ["PMWEB_CLOUDLOOP_THING"], a.dry_run)
            print(f"{pmweb.iso(pmweb.now())} poll: {seen} records, {new} new", flush=True)
        except Exception as e:  # the token is in the URL: never print the URL
            print(f"{pmweb.iso(pmweb.now())} poll failed: {type(e).__name__}: {getattr(e, 'code', '')} "
                  f"{getattr(e, 'reason', '')}", flush=True)
            if a.once:
                sys.exit(1)
        if a.once:
            return
        time.sleep(a.interval)


if __name__ == "__main__":
    main()

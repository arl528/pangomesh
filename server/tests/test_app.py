"""python3 -m unittest discover -s tests   (from pangomesh/web)"""
import base64
import json
import os
import sys
import threading
import unittest
import urllib.error
import urllib.request

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import pmweb  # noqa: E402
import manage  # noqa: E402

MSG1 = "500285DEFD45FB6AE5BE40000000000000000083"  # synthetic (fixtures/example_messages.json)
MSG2 = "500285DE9C71FB6AE5BEF70000000000000C0084EA0A027EC101D251EF00009E"
T_MSG2 = 1794863516  # pack time of MSG2, 2026-11-16 21:11:56 UTC
LAT, LON = 1.234567, -23.456798  # synthetic position of tag 0AEA in MSG2 (open ocean)


class Fixtures(unittest.TestCase):
    def test_decode_msg1(self):
        d = pmweb.pm_uplink.unpack(bytes.fromhex(MSG1))
        self.assertEqual((d["version"], d["gateway"], d["pack_time"]), (2, 0xDE85, 1794852349))
        self.assertEqual(len(d["records"]), 1)
        r = d["records"][0]
        self.assertEqual((r["tag"], r["seq"], r["fix"], r["vbat"], r["age_s"]), (0xBEE5, 64, False, 3.31, 0))

    def test_decode_msg2(self):
        d = pmweb.pm_uplink.unpack(bytes.fromhex(MSG2))
        self.assertEqual((d["gateway"], d["pack_time"]), (0xDE85, T_MSG2))
        a, b = d["records"]
        self.assertEqual((a["tag"], a["seq"], a["fix"], a["age_s"], a["vbat"]), (0xBEE5, 247, False, 720, 3.32))
        self.assertEqual((b["tag"], b["seq"], b["fix"], b["vbat"]), (0x0AEA, 2, True, 3.58))
        self.assertAlmostEqual(b["lat"], LAT, places=5)
        self.assertAlmostEqual(b["lon"], LON, places=5)
        self.assertEqual(a["heard_utc"], T_MSG2 - 720)


class Store(unittest.TestCase):
    def setUp(self):
        self.con = pmweb.connect(":memory:")

    def test_import_idempotent(self):
        res = manage.import_fixtures(self.con)
        self.assertEqual([n for _, n in res], [True, True])
        res = manage.import_fixtures(self.con)
        self.assertEqual([n for _, n in res], [False, False])
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM messages").fetchone()[0], 2)
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM records").fetchone()[0], 3)

    def test_resent_beacon_stored_once(self):
        P = pmweb.pm_uplink
        r = dict(tag=0x0AEA, seq=9, lat=12345670, lon=-234567890, vbat=358, age=0)
        pmweb.ingest(self.con, P.pack(1, 1_000_000, [r]), "import")
        r2 = dict(r, age=3600 + 37)  # same beacon re-sent one hour (+37 s) later
        pmweb.ingest(self.con, P.pack(1, 1_000_000 + 3600 + 50, [r2]), "import")
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM records").fetchone()[0], 1)

    def test_bad_payload_kept(self):
        mid, new = pmweb.ingest(self.con, b"hello", "webhook")
        row = self.con.execute("SELECT * FROM messages WHERE id=?", (mid,)).fetchone()
        self.assertTrue(new)
        self.assertIn("not a PangoMesh", row["decode_error"])

    def test_lingo_base64_and_hex(self):
        body = {"id": "abc123", "receivedAt": {"year": 2026, "month": 11, "day": 16, "hour": 21, "minute": 12,
                                               "second": 8},
                "identity": {"thingId": 42, "identifier": "ABC123"},
                "imt": {"topic": "IMT_TOPIC_RAW", "size": 32},
                "message": base64.b64encode(bytes.fromhex(MSG2)).decode()}
        m = pmweb.parse_lingo(json.dumps(body))
        self.assertEqual(m["payload"].hex().upper(), MSG2)
        self.assertEqual(m["received_utc"], 1794863528)
        self.assertEqual((m["cloudloop_id"], m["thing_id"]), ("abc123", 42))
        self.assertNotIn("message", m["meta"])
        body["message"] = MSG2.lower()
        self.assertEqual(pmweb.parse_lingo(json.dumps(body))["payload"].hex().upper(), MSG2)

    def test_import_then_webhook_is_one_message(self):
        manage.import_fixtures(self.con)
        _, new = pmweb.ingest(self.con, bytes.fromhex(MSG2), "webhook", cloudloop_id="xyz")
        self.assertFalse(new)
        self.assertEqual(self.con.execute("SELECT cloudloop_id FROM messages WHERE hex(payload)=?",
                                          (MSG2,)).fetchone()[0], "xyz")


class Views(unittest.TestCase):
    def setUp(self):
        self.con = pmweb.connect(":memory:")
        manage.import_fixtures(self.con)

    def test_team_view(self):
        st = pmweb.state(self.con, team=True, t_now=T_MSG2 + 60)
        tags = {t["hex"]: t for t in st["tags"]}
        self.assertEqual(set(tags), {"0AEA", "BEE5"})
        self.assertAlmostEqual(tags["0AEA"]["lat"], LAT, places=5)
        self.assertNotIn("lat", tags["BEE5"])  # never had a fix
        self.assertEqual(tags["BEE5"]["last_heard_utc"], T_MSG2 - 720)
        self.assertEqual(st["gateways"][0]["hex"], "DE85")
        self.assertEqual(st["gateways"][0]["messages"], 2)

    def test_public_view_delayed(self):
        st = pmweb.state(self.con, team=False, t_now=T_MSG2 + 3600)
        self.assertEqual(st["tags"], [])
        self.assertNotIn("gateways", st)
        self.assertNotIn("messages", st)

    def test_public_view_coarse(self):
        st = pmweb.state(self.con, team=False, t_now=T_MSG2 + 49 * 3600)
        t = {t["hex"]: t for t in st["tags"]}["0AEA"]
        g = pmweb.PUBLIC_GRID_DEG
        self.assertNotAlmostEqual(t["lat"], LAT, places=3)
        self.assertLessEqual(abs(t["lat"] - LAT), g / 2 + 1e-9)
        self.assertLessEqual(abs(t["lon"] - LON), g / 2 + 1e-9)
        self.assertEqual(t["fix_utc"] % 86400, 0)
        self.assertNotIn("gateway", t)
        self.assertNotIn("last_seq", t)
        pts = pmweb.track(self.con, 0x0AEA, team=False, t_now=T_MSG2 + 49 * 3600)
        self.assertEqual(pts, [dict(t=t["fix_utc"], lat=t["lat"], lon=t["lon"])])

    def test_fake_generator(self):
        n = manage.fake(self.con, tags=3, hours=10, end=T_MSG2)
        self.assertEqual(n, 10)
        st = pmweb.state(self.con, team=True, t_now=T_MSG2)
        self.assertEqual(len(st["tags"]), 5)
        st = pmweb.state(self.con, team=True, t_now=T_MSG2, include_fake=False)
        self.assertEqual(len(st["tags"]), 2)


class Relays(unittest.TestCase):
    """v3 messages: relay reports stored per message, shown in the team view only."""
    P = pmweb.pm_uplink
    GW = 0xDE85
    REC = dict(tag=0x0AEA, seq=5, lat=12345670, lon=-234567890, vbat=358, age=0)

    def setUp(self):
        self.con = pmweb.connect(":memory:")

    def v3(self, t, relays, records=(), gw=GW):
        return self.P.pack(gw, t, list(records), 3, relays)

    def rows(self):
        return [dict(r) for r in self.con.execute("SELECT * FROM relay_reports ORDER BY id")]

    def test_v3_relays_stored(self):
        t = 1_800_000_000
        msg = self.v3(t, [dict(id=0x1234, hops=1, rssi=-97, age_s=120), dict(id=0xBEEF, hops=3, rssi=-120, age_s=0)],
                      [self.REC])
        mid, new = pmweb.ingest(self.con, msg, "webhook", t + 30)
        self.assertTrue(new)
        rows = self.rows()
        self.assertEqual([(r["relay"], r["hops"], r["rssi"], r["heard_utc"], r["gateway"], r["message_id"], r["fake"])
                          for r in rows],
                         [(0x1234, 1, -97, t - 120, self.GW, mid, 0), (0xBEEF, 3, -120, t, self.GW, mid, 0)])
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM records").fetchone()[0], 1)

    def test_heard_time_without_pack_time(self):
        msg = self.v3(0, [dict(id=7, hops=2, rssi=-100, age_s=600)])
        self.assertIsNone(self.P.unpack(msg)["relays"][0]["heard_utc"])
        pmweb.ingest(self.con, msg, "webhook", received_utc=1_800_000_000)
        self.assertEqual(self.rows()[0]["heard_utc"], 1_800_000_000 - 600)
        before = pmweb.now()
        pmweb.ingest(self.con, self.v3(0, [dict(id=8, hops=1, rssi=-90, age_s=300)]), "import")  # no receive time
        self.assertTrue(before - 300 <= self.rows()[1]["heard_utc"] <= pmweb.now() - 300)

    def test_zero_relays_and_duplicate(self):
        t = 1_800_000_000
        st = pmweb.state(self.con, team=True, t_now=t)
        self.assertEqual(st["relays"], [])
        pmweb.ingest(self.con, pmweb.pm_uplink.pack(self.GW, t - 7200, [self.REC]), "import", t - 7190)  # v2
        self.assertIsNone(pmweb.state(self.con, team=True, t_now=t)["gateways"][0]["relays_in_last_report"])
        m1 = self.v3(t - 3600, [dict(id=0x1234, hops=1, rssi=-97, age_s=60)])
        pmweb.ingest(self.con, m1, "webhook", t - 3590)
        self.assertEqual(pmweb.state(self.con, team=True, t_now=t)["gateways"][0]["relays_in_last_report"], ["1234"])
        m2 = self.v3(t, [], [self.REC])  # installation case: gateway heard no relay
        self.assertEqual(self.P.unpack(m2)["relays"], [])
        _, new = pmweb.ingest(self.con, m2, "webhook", t + 10)
        self.assertTrue(new)
        _, new = pmweb.ingest(self.con, m1, "poll", t - 3590)  # same bytes again
        self.assertFalse(new)
        self.assertEqual(len(self.rows()), 1)
        st = pmweb.state(self.con, team=True, t_now=t + 60)
        self.assertEqual(st["gateways"][0]["relays_in_last_report"], [])
        r, = st["relays"]
        self.assertEqual((r["hex"], r["gateway"], r["hops"], r["rssi"], r["reports"]), ("1234", "DE85", 1, -97, 1))
        self.assertEqual((r["last_heard_utc"], r["last_report_utc"]), (t - 3660, t - 3590))
        self.assertEqual({m["n_relays"] for m in st["messages"]}, {None, 0, 1})

    def test_latest_report_per_relay(self):
        t = 1_800_000_000
        pmweb.ingest(self.con, self.v3(t - 3600, [dict(id=1, hops=2, rssi=-110, age_s=0)]), "webhook", t - 3550)
        pmweb.ingest(self.con, self.v3(t, [dict(id=1, hops=1, rssi=-95, age_s=60), dict(id=2, hops=1, rssi=-80, age_s=0)]),
                     "webhook", t + 50)
        pmweb.ingest(self.con, self.v3(t, [dict(id=1, hops=4, rssi=-120, age_s=0)], gw=0x0001), "webhook", t + 50)
        st = pmweb.state(self.con, team=True, t_now=t + 100)
        rel = {(r["gateway"], r["hex"]): r for r in st["relays"]}
        self.assertEqual(set(rel), {("DE85", "0001"), ("DE85", "0002"), ("0001", "0001")})
        a = rel[("DE85", "0001")]
        self.assertEqual((a["hops"], a["rssi"], a["last_heard_utc"], a["reports"], a["last_report_utc"]),
                         (1, -95, t - 60, 2, t + 50))
        self.assertFalse(a["age_capped"])
        gws = {g["hex"]: g["relays_in_last_report"] for g in st["gateways"]}
        self.assertEqual(gws, {"DE85": ["0001", "0002"], "0001": ["0001"]})

    def test_age_capped(self):
        t = 1_800_000_000
        pmweb.ingest(self.con, self.v3(t, [dict(id=1, hops=1, rssi=-95, age_s=10 * 3600)]), "webhook", t + 50)
        r, = pmweb.state(self.con, team=True, t_now=t)["relays"]
        self.assertEqual(r["last_heard_utc"], t - 255 * 60)
        self.assertTrue(r["age_capped"])

    def test_public_has_no_relays(self):
        t = 1_800_000_000
        pmweb.ingest(self.con, self.v3(t, [dict(id=1, hops=1, rssi=-95, age_s=0)], [self.REC]), "webhook", t + 50)
        st = pmweb.state(self.con, team=False, t_now=t + 49 * 3600)
        self.assertEqual(len(st["tags"]), 1)
        for k in ("relays", "gateways", "messages"):
            self.assertNotIn(k, st)
        self.assertNotIn("relay", json.dumps(st).replace("relays are not", ""))

    def test_fake_relays(self):
        t = 1_800_000_000
        pmweb.ingest(self.con, self.v3(t - 60, [dict(id=1, hops=1, rssi=-95, age_s=0)]), "webhook", t)
        pmweb.ingest(self.con, self.v3(t, [dict(id=2, hops=1, rssi=-90, age_s=0)]), "fake", t + 20, fake=True)
        st = pmweb.state(self.con, team=True, t_now=t + 60)
        self.assertEqual({r["hex"] for r in st["relays"]}, {"0001", "0002"})
        self.assertEqual(st["gateways"][0]["relays_in_last_report"], ["0002"])
        st = pmweb.state(self.con, team=True, t_now=t + 60, include_fake=False)
        self.assertEqual([r["hex"] for r in st["relays"]], ["0001"])
        self.assertEqual(st["gateways"][0]["relays_in_last_report"], ["0001"])

    def test_v1_v2_unchanged(self):
        manage.import_fixtures(self.con)
        rec1 = dict(self.REC, alt=100, via=None, rssi=-90, hops=1)
        m1 = self.P.pack(2, 1_800_000_000, [rec1], 1)
        d = self.P.unpack(m1)
        self.assertEqual(d["version"], 1)
        self.assertNotIn("relays", d)
        self.assertNotIn("relays", self.P.unpack(bytes.fromhex(MSG2)))
        pmweb.ingest(self.con, m1, "import", 1_800_000_010)
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM records").fetchone()[0], 4)
        self.assertEqual(self.rows(), [])
        st = pmweb.state(self.con, team=True, t_now=1_800_000_100)
        self.assertEqual(st["relays"], [])
        self.assertTrue(all(g["relays_in_last_report"] is None for g in st["gateways"]))
        self.assertTrue(all(m["n_relays"] is None for m in st["messages"]))

    def test_schema_added_to_existing_db(self):
        import sqlite3
        import tempfile
        path = os.path.join(tempfile.mkdtemp(), "old.db")
        old = sqlite3.connect(path)
        old.executescript(pmweb.SCHEMA.split("CREATE TABLE IF NOT EXISTS relay_reports")[0])
        old.close()
        con = pmweb.connect(path)
        self.assertIsNotNone(con.execute("SELECT name FROM sqlite_master WHERE name='relay_reports'").fetchone())


class Auth(unittest.TestCase):
    def test_login(self):
        con = pmweb.connect(":memory:")
        with self.assertRaises(ValueError):
            pmweb.add_user(con, "a", "short")
        pmweb.add_user(con, "a", "correct horse battery")
        self.assertIsNone(pmweb.login(con, "a", "wrong password!"))
        self.assertIsNone(pmweb.login(con, "nobody", "correct horse battery"))
        tok = pmweb.login(con, "a", "correct horse battery")
        self.assertEqual(pmweb.session_user(con, tok), "a")
        pmweb.logout(con, tok)
        self.assertIsNone(pmweb.session_user(con, tok))


class HTTP(unittest.TestCase):
    """End to end through the real server on 127.0.0.1 (random port)."""

    @classmethod
    def setUpClass(cls):
        import tempfile
        import server
        cls.tmp = tempfile.mkdtemp()
        os.environ["PMWEB_WEBHOOK_TOKEN"] = "t0ken-for-tests"
        os.environ["PMWEB_WEBHOOK_IPS"] = "127.0.0.1"
        server.Handler.app = server.App(os.path.join(cls.tmp, "t.db"))
        pmweb.add_user(server.Handler.app.con, "team", "correct horse battery")
        cls.srv = server.ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        cls.base = f"http://127.0.0.1:{cls.srv.server_address[1]}"
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        for k in ("PMWEB_WEBHOOK_TOKEN", "PMWEB_WEBHOOK_IPS"):
            os.environ.pop(k, None)

    def req(self, path, data=None, cookie=None, ctype="application/json"):
        h = {"Content-Type": ctype}
        if cookie:
            h["Cookie"] = cookie
        r = urllib.request.Request(self.base + path, data=data, headers=h, method="POST" if data is not None else "GET")
        try:
            with urllib.request.urlopen(r) as resp:
                return resp.status, json.loads(resp.read() or b"{}"), resp.headers
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read() or b"{}"), e.headers

    def test_flow(self):
        # Same records as MSG2 but packed one minute ago, so the public 48 h delay always hides them
        # (a fixed 2026 message made this test fail once it was more than 48 h old).
        t = pmweb.now() - 60
        recent = pmweb.pm_uplink.pack(0xDE85, t, [
            dict(tag=0xBEE5, seq=247, lat=0, lon=0, vbat=332, age=720),
            dict(tag=0x0AEA, seq=2, lat=12345670, lon=-234567890, vbat=358, age=0)])
        body = json.dumps({"id": "cl-1", "receivedAt": pmweb.iso(t + 12),
                           "message": base64.b64encode(recent).decode()}).encode()
        self.assertEqual(self.req("/ingest/cloudloop/wrong", body)[0], 404)
        code, j, _ = self.req("/ingest/cloudloop/t0ken-for-tests", body)
        self.assertEqual((code, j["new"]), (200, True))
        self.assertEqual(self.req("/ingest/cloudloop/t0ken-for-tests", body)[1]["new"], False)
        # anonymous = public view: nothing (delay), no gateways
        code, st, _ = self.req("/api/state")
        self.assertEqual((st["mode"], st["tags"]), ("public", []))
        self.assertNotIn("gateways", st)
        self.assertEqual(self.req("/api/login", b'{"user":"team","password":"nope nope nope"}')[0], 401)
        self.assertEqual(self.req("/api/login", b"user=team", ctype="application/x-www-form-urlencoded")[0], 415)
        code, _, hdr = self.req("/api/login", b'{"user":"team","password":"correct horse battery"}')
        self.assertEqual(code, 200)
        ck = hdr["Set-Cookie"].split(";")[0]
        self.assertIn("HttpOnly", hdr["Set-Cookie"])
        code, st, _ = self.req("/api/state", cookie=ck)
        self.assertEqual(st["mode"], "team")
        self.assertEqual({t["hex"] for t in st["tags"]}, {"0AEA", "BEE5"})
        code, tr, _ = self.req("/api/track/0AEA", cookie=ck)
        self.assertAlmostEqual(tr["points"][0]["lat"], LAT, places=5)
        self.assertEqual(self.req("/api/state?view=public", cookie=ck)[1]["mode"], "public")
        self.assertEqual(self.req("/../server.py")[0], 404)

    def test_sites_api(self):
        site = json.dumps({"kind": "relay", "id": "d242", "lat": 1.1234567, "lon": -23.5, "note": " tree "}).encode()
        self.assertEqual(self.req("/api/site", site)[0], 401)                      # login required
        self.assertEqual(self.req("/api/site/clear", b'{"kind":"relay","id":"D242"}')[0], 401)
        code, _, hdr = self.req("/api/login", b'{"user":"team","password":"correct horse battery"}')
        ck = hdr["Set-Cookie"].split(";")[0]
        self.assertEqual(self.req("/api/site", site, cookie=ck, ctype="text/plain")[0], 415)
        code, j, _ = self.req("/api/site", site, cookie=ck)
        self.assertEqual(code, 200)
        self.assertEqual((j["site"]["hex"], j["site"]["lat"], j["site"]["note"]), ("D242", 1.123457, "tree"))
        for bad in ({"kind": "tag", "id": "D242", "lat": 1, "lon": 1}, {"kind": "relay", "id": "XYZ", "lat": 1, "lon": 1},
                    {"kind": "relay", "id": "12345", "lat": 1, "lon": 1}, {"kind": "relay", "id": "0", "lat": 1, "lon": 1},
                    {"kind": "relay", "id": "D242", "lat": 91, "lon": 1}, {"kind": "relay", "id": "D242", "lat": "x", "lon": 1},
                    {"kind": "relay", "id": "D242", "lat": 0, "lon": 0}, {"kind": "relay", "id": "D242", "lat": "nan", "lon": 1}):
            code, j, _ = self.req("/api/site", json.dumps(bad).encode(), cookie=ck)
            self.assertEqual(code, 400, bad)
            self.assertTrue(j["error"])
        self.assertEqual(self.req("/api/site", b"[1,2]", cookie=ck)[0], 400)
        self.assertEqual(self.req("/api/site", b"not json", cookie=ck)[0], 400)
        st = self.req("/api/state", cookie=ck)[1]
        self.assertEqual([(s["kind"], s["hex"], s["set_by"]) for s in st["sites"]], [("relay", "D242", "team")])
        self.assertNotIn("sites", self.req("/api/state")[1])                       # public: never
        self.assertNotIn("sites", self.req("/api/state?view=public", cookie=ck)[1])
        # move (upsert), then remove
        self.req("/api/site", json.dumps({"kind": "relay", "id": "D242", "lat": 1.2, "lon": -23.6}).encode(), cookie=ck)
        st = self.req("/api/state", cookie=ck)[1]
        self.assertEqual([(s["lat"], s["note"]) for s in st["sites"]], [(1.2, None)])
        self.assertEqual(self.req("/api/site/clear", b'{"kind":"relay","id":"D242"}', cookie=ck)[1]["removed"], 1)
        self.assertEqual(self.req("/api/state", cookie=ck)[1]["sites"], [])


class Sites(unittest.TestCase):
    def test_store(self):
        con = pmweb.connect(":memory:")
        pmweb.set_site(con, "gateway", "DE85", 1.05, -23.49, "roof", "team")
        pmweb.set_site(con, "relay", "22d6", -1.5, 179.9)
        self.assertEqual([(s["kind"], s["hex"]) for s in pmweb.sites(con)], [("gateway", "DE85"), ("relay", "22D6")])
        self.assertEqual(pmweb.state(con, True)["sites"][0]["note"], "roof")
        self.assertNotIn("sites", pmweb.state(con, False))
        self.assertEqual(pmweb.clear_site(con, "relay", "22D6"), 1)
        self.assertEqual(pmweb.clear_site(con, "relay", "22D6"), 0)
        with self.assertRaises(ValueError):
            pmweb.set_site(con, "relay", "", 1, 1)


if __name__ == "__main__":
    unittest.main()

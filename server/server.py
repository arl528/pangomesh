#!/usr/bin/env python3
"""PangoMesh tracking web server (stdlib only).

  python3 server.py [--host 127.0.0.1] [--port 8780] [--db PATH]

Config comes from the environment (systemd loads ~/.config/pangomesh-web/env, outside the repository):
  PMWEB_DB                  SQLite path (default ~/.local/share/pangomesh-web/tracking.db)
  PMWEB_WEBHOOK_TOKEN       secret path part of the Cloudloop webhook URL; unset = webhook disabled
  PMWEB_WEBHOOK_IPS         comma list of allowed sender IPs (take them from Cloudloop's HTTP destination docs); empty = any
  PMWEB_TRUST_PROXY=1       take the client IP from X-Forwarded-For (only behind our own reverse proxy)
  PMWEB_SECURE_COOKIE=1     mark the session cookie Secure (set once served over HTTPS)
  PMWEB_PUBLIC_GRID_DEG, PMWEB_PUBLIC_DELAY_H   public rule (defaults 0.05 deg, 48 h)
  PMWEB_REQUIRE_LOGIN=1     no anonymous (public) view: map data only after login (shared password)
  PMWEB_HOST, PMWEB_PORT    listen address (defaults 127.0.0.1, 8780)
  PMWEB_DATA                data folder (default ~/.local/share/pangomesh-web; pmweb.py)
  PMWEB_CLOUDLOOP_TOKEN, PMWEB_CLOUDLOOP_THING, PMWEB_CLOUDLOOP_BASE   only for cloudloop_poll.py
"""
import argparse
import hmac
import json
import mimetypes
import os
import threading
import time
from http import cookies
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

import pmweb

STATIC = os.path.join(pmweb.HERE, "static")
COOKIE = "pm_session"
MAX_BODY = 256 * 1024
CSP = ("default-src 'self'; img-src 'self' data: https://tile.openstreetmap.org https://*.tile.openstreetmap.org; style-src 'self'; "
       "script-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")


class App:
    def __init__(self, db_path=None):
        self.con = pmweb.connect(db_path)
        self.lock = threading.Lock()
        self.webhook_token = os.environ.get("PMWEB_WEBHOOK_TOKEN", "")
        self.webhook_ips = {s.strip() for s in os.environ.get("PMWEB_WEBHOOK_IPS", "").split(",") if s.strip()}
        self.trust_proxy = os.environ.get("PMWEB_TRUST_PROXY") == "1"
        self.secure_cookie = os.environ.get("PMWEB_SECURE_COOKIE") == "1"
        self.require_login = os.environ.get("PMWEB_REQUIRE_LOGIN") == "1"
        self.fails = {}  # ip -> [count, first_time]


class Handler(BaseHTTPRequestHandler):
    server_version = "pangomesh-web"
    sys_version = ""
    app: App = None

    # ---------------------------------------------------------- helpers
    def log_message(self, fmt, *args):
        path = self.path.split("?")[0]
        if path.startswith("/ingest/"):
            path = "/ingest/cloudloop/<token>"  # never log the secret
        print(f"{self.client_ip()} {self.command} {path} {args[1] if len(args) > 1 else ''}", flush=True)

    def client_ip(self):
        if self.app.trust_proxy and self.headers.get("X-Forwarded-For"):
            return self.headers["X-Forwarded-For"].split(",")[-1].strip()
        return self.client_address[0]

    def send(self, code, body=b"", ctype="application/json", extra=None):
        if isinstance(body, (dict, list)):
            body = json.dumps(body, separators=(",", ":")).encode()
        elif isinstance(body, str):
            body = body.encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Content-Security-Policy", CSP)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "strict-origin-when-cross-origin")  # OSM tiles require a Referer
        self.send_header("Cache-Control", "no-store")
        for k, v in (extra or []):
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def body(self):
        n = int(self.headers.get("Content-Length") or 0)
        if n > MAX_BODY:
            raise ValueError("body too large")
        return self.rfile.read(n) if n else b""

    def session_token(self):
        c = cookies.SimpleCookie(self.headers.get("Cookie", ""))
        return c[COOKIE].value if COOKIE in c else None

    def user(self):
        with self.app.lock:
            return pmweb.session_user(self.app.con, self.session_token())

    def cookie_header(self, value, max_age):
        sec = "; Secure" if self.app.secure_cookie else ""
        return ("Set-Cookie", f"{COOKIE}={value}; Path=/; HttpOnly; SameSite=Strict; Max-Age={max_age}{sec}")

    # ---------------------------------------------------------- routes
    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        u = urlparse(self.path)
        q = parse_qs(u.query)
        if u.path == "/healthz":
            return self.send(200, {"ok": True})
        if u.path == "/api/me":
            return self.send(200, {"user": self.user()})
        if (u.path == "/api/state" or u.path.startswith("/api/track/")) and self.app.require_login \
                and not self.user():
            return self.send(401, {"error": "login required"})
        if u.path == "/api/state":
            user = self.user()
            team = bool(user) and q.get("view", ["team"])[0] != "public"
            with self.app.lock:
                st = pmweb.state(self.app.con, team, include_fake=bool(user) and q.get("fake", ["1"])[0] == "1")
            st["user"] = user
            return self.send(200, st)
        if u.path.startswith("/api/track/"):
            try:
                tag = int(u.path.rsplit("/", 1)[1], 16)
                since = int(q.get("since", ["0"])[0])
            except ValueError:
                return self.send(400, {"error": "bad tag id"})
            user = self.user()
            team = bool(user) and q.get("view", ["team"])[0] != "public"
            with self.app.lock:
                pts = pmweb.track(self.app.con, tag, team, since_utc=since,
                                  include_fake=bool(user) and q.get("fake", ["1"])[0] == "1")
            return self.send(200, {"tag": f"{tag:04X}", "mode": "team" if team else "public", "points": pts})
        return self.static(u.path)

    def static(self, path):
        if path == "/":
            path = "/index.html"
        full = os.path.realpath(os.path.join(STATIC, path.lstrip("/")))
        if not full.startswith(os.path.realpath(STATIC) + os.sep) or not os.path.isfile(full):
            return self.send(404, {"error": "not found"})
        ctype = mimetypes.guess_type(full)[0] or "application/octet-stream"
        with open(full, "rb") as f:
            self.send(200, f.read(), ctype)

    def do_POST(self):
        u = urlparse(self.path)
        try:
            raw = self.body()
        except ValueError:
            return self.send(413, {"error": "too large"})
        if u.path.startswith("/ingest/cloudloop/"):
            return self.webhook(u.path.rsplit("/", 1)[1], raw)
        if self.headers.get("Content-Type", "").split(";")[0] != "application/json":
            return self.send(415, {"error": "JSON only"})  # with SameSite=Strict, also blocks cross-site forms
        if u.path == "/api/login":
            return self.login(raw)
        if u.path in ("/api/site", "/api/site/clear"):
            user = self.user()
            if not user:
                return self.send(401, {"error": "login required"})
            try:
                d = json.loads(raw)
                with self.app.lock:
                    if u.path == "/api/site":
                        site = pmweb.set_site(self.app.con, d.get("kind"), d.get("id"), d.get("lat"), d.get("lon"),
                                              d.get("note"), user)
                        return self.send(200, {"ok": True, "site": site})
                    n = pmweb.clear_site(self.app.con, d.get("kind"), d.get("id"))
                    return self.send(200, {"ok": True, "removed": n})
            except (ValueError, AttributeError, TypeError) as e:
                return self.send(400, {"error": str(e) if isinstance(e, ValueError) else "bad request"})
        if u.path == "/api/logout":
            with self.app.lock:
                pmweb.logout(self.app.con, self.session_token())
            return self.send(200, {"ok": True}, extra=[self.cookie_header("", 0)])
        return self.send(404, {"error": "not found"})

    def login(self, raw):
        ip = self.client_ip()
        f = self.app.fails.get(ip)
        if f and time.time() - f[1] > 900:
            self.app.fails.pop(ip, None)
            f = None
        if f and f[0] >= 10:
            return self.send(429, {"error": "too many attempts, wait 15 min"})
        try:
            d = json.loads(raw)
            name, pw = str(d["user"]), str(d["password"])
        except Exception:
            return self.send(400, {"error": "user and password required"})
        with self.app.lock:
            tok = pmweb.login(self.app.con, name, pw)
        if not tok:
            self.app.fails.setdefault(ip, [0, time.time()])[0] += 1
            return self.send(401, {"error": "wrong user or password"})
        self.app.fails.pop(ip, None)
        return self.send(200, {"user": name}, extra=[self.cookie_header(tok, pmweb.SESSION_DAYS * 86400)])

    def webhook(self, token, raw):
        a = self.app
        if not a.webhook_token or not hmac.compare_digest(token, a.webhook_token):
            return self.send(404, {"error": "not found"})
        if a.webhook_ips and self.client_ip() not in a.webhook_ips:
            return self.send(403, {"error": "sender not allowed"})
        try:
            m = pmweb.parse_lingo(raw)
        except Exception as e:
            # Keep what we could not parse for inspection; answer 200 so Cloudloop does not retry for 12 h.
            dump = os.path.join(os.path.dirname(os.path.abspath(pmweb.DEFAULT_DB)), "rejected")
            os.makedirs(dump, exist_ok=True)
            with open(os.path.join(dump, f"{int(time.time() * 1000)}.json"), "wb") as fh:
                fh.write(raw)
            print(f"webhook: unparsed body kept ({e})", flush=True)
            return self.send(200, {"ok": False, "error": "unparsed, kept"})
        with a.lock:
            mid, new = pmweb.ingest(a.con, m["payload"], "webhook", m["received_utc"], m["cloudloop_id"],
                                    m["thing_id"], m["meta"])
        return self.send(200, {"ok": True, "message": mid, "new": new})


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default=os.environ.get("PMWEB_HOST", "127.0.0.1"))
    ap.add_argument("--port", type=int, default=int(os.environ.get("PMWEB_PORT", "8780")))
    ap.add_argument("--db")
    a = ap.parse_args()
    Handler.app = App(a.db)
    srv = ThreadingHTTPServer((a.host, a.port), Handler)
    srv.daemon_threads = True
    print(f"pangomesh-web on http://{a.host}:{a.port}  db={a.db or os.environ.get('PMWEB_DB', pmweb.DEFAULT_DB)}"
          f"  webhook={'on' if Handler.app.webhook_token else 'off'}", flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()

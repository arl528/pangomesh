# Server setup (tracking website)

The server receives the gateway's Iridium messages from Cloudloop, decodes them, stores them in SQLite and shows the tags on a map. It is plain Python (standard library only, Python >= 3.9), SQLite, and a static page with Leaflet 1.9.4 (vendored in `server/static/vendor/`). Map tiles come from OpenStreetMap.

Code: [`server/`](../../server/). It decodes messages with [`gateway/pm_uplink.py`](../../gateway/pm_uplink.py), so keep the whole repository together: `server/` imports from `../gateway`.

## What it does

- **Ingest.** Every payload is stored raw (`messages`), even if it does not decode. Decoded beacons go to `records`, v3 relay lists to `relay_reports`. Ingestion is idempotent: the same payload bytes are stored once, whichever path delivered them (webhook, poller, import), and a beacon repeated in a later message is stored once.
- **Heard time** = pack time - age. If the pack time is 0 (the gateway radio had no UTC clock), the Cloudloop receive time is used instead.
- **Team view** (after login): exact positions and tracks, last-heard time, battery, gateway health, the relays each gateway reported, the last 50 raw messages, and gateway/relay positions entered by hand.
- **Public view** (anonymous, unless disabled): positions only as the centre of a coarse grid cell (default 0.05 deg, about 5.5 km), only after a delay (default 48 h), dates as the day only. Gateways, relays, raw messages and sequence numbers are never shown. This is the anti-poaching rule; see [SECURITY.md](../../SECURITY.md).
- **Login**: local users with scrypt password hashes, HttpOnly SameSite=Strict session cookies (14 days), JSON-only POST requests, and a 15 min lockout after 10 failed logins from one IP.

## 1. Install

Any Linux machine with Python >= 3.9 and systemd. No packages to install.

```sh
git clone https://github.com/arl528/pangomesh.git ~/pangomesh
cd ~/pangomesh/server
python3 -m unittest discover -s tests          # the server tests
python3 ../gateway/test_uplink.py              # the uplink format tests
```

Data and secrets live **outside** the repository:

| What | Default path | Override |
|---|---|---|
| Config and secrets | `~/.config/pangomesh-web/env` (mode 600) | path in the systemd unit |
| Data folder | `~/.local/share/pangomesh-web/` | `PMWEB_DATA` |
| Database | `<data folder>/tracking.db` | `PMWEB_DB` or `--db` |
| Webhook bodies that failed to parse | `<data folder>/rejected/` | follows the data folder |

Never put the database or the env file inside the repository or in a synced folder.

## 2. Try it locally

```sh
cd ~/pangomesh/server
python3 manage.py --db /tmp/pm-dev.db import-fixtures            # synthetic example messages
python3 manage.py --db /tmp/pm-dev.db fake --tags 4 --hours 72    # fake tags (flagged as fake)
python3 manage.py --db /tmp/pm-dev.db adduser demo                # asks for a password (10+ characters)
python3 server.py --host 127.0.0.1 --port 8781 --db /tmp/pm-dev.db
# open http://127.0.0.1:8781/ and log in
```

`fake` takes `--center LAT,LON` to place the fake tags. Keep fake data out of a live database (use a separate `--db`). `manage.py purge-fake` removes it again.

## 3. Configuration

Put the settings in `~/.config/pangomesh-web/env`, one `NAME=value` per line:

```sh
mkdir -p ~/.config/pangomesh-web && chmod 700 ~/.config/pangomesh-web
touch ~/.config/pangomesh-web/env && chmod 600 ~/.config/pangomesh-web/env
```

| Variable | Default | Meaning |
|---|---|---|
| `PMWEB_HOST` | `127.0.0.1` | address to bind. Keep `127.0.0.1` behind a reverse proxy. |
| `PMWEB_PORT` | `8780` | port |
| `PMWEB_DATA` | `~/.local/share/pangomesh-web` | data folder |
| `PMWEB_DB` | `<data>/tracking.db` | database file |
| `PMWEB_WEBHOOK_TOKEN` | empty (webhook off) | secret last part of the webhook URL |
| `PMWEB_WEBHOOK_IPS` | empty (any sender) | comma-separated sender IPs allowed to post to the webhook |
| `PMWEB_TRUST_PROXY` | off | `1`: take the client IP from the last `X-Forwarded-For` entry. Only behind your own proxy. |
| `PMWEB_SECURE_COOKIE` | off | `1`: mark the session cookie `Secure`. Set it once the site is served over HTTPS. |
| `PMWEB_PUBLIC_GRID_DEG` | `0.05` | public grid cell size in degrees |
| `PMWEB_PUBLIC_DELAY_H` | `48` | public delay in hours |
| `PMWEB_REQUIRE_LOGIN` | off | `1`: no public view at all; map data only after login |
| `PMWEB_CLOUDLOOP_TOKEN` | none | API token for the poller (only if you use it) |
| `PMWEB_CLOUDLOOP_THING` | none | the modem's Thing id, as the Cloudloop API expects it |
| `PMWEB_CLOUDLOOP_BASE` | `https://api.cloudloop.com` | API base URL |

Example (placeholders, not real values):

```
PMWEB_HOST=127.0.0.1
PMWEB_PORT=8780
PMWEB_WEBHOOK_TOKEN=<long random string>
PMWEB_WEBHOOK_IPS=<sender IPs from the Cloudloop documentation>
PMWEB_TRUST_PROXY=1
PMWEB_SECURE_COOKIE=1
PMWEB_REQUIRE_LOGIN=1
```

The public rule (grid and delay) is a proposal. Decide it with your partners before you open a public view; until then, set `PMWEB_REQUIRE_LOGIN=1`.

## 4. Run as a systemd user service

The units in [`server/deploy/`](../../server/deploy/) are **user** units: they run as your user, with `WorkingDirectory=%h/pangomesh/server` and the env file above. Adjust the paths if you cloned elsewhere.

```sh
mkdir -p ~/.config/systemd/user
cp ~/pangomesh/server/deploy/pangomesh-web.service ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now pangomesh-web
loginctl enable-linger "$USER"          # keep user services running without a login session
systemctl --user status pangomesh-web
journalctl --user -u pangomesh-web -f   # logs (the webhook token is never logged)
curl -s http://127.0.0.1:8780/healthz   # {"ok":true}
```

After a code update: `git pull`, run the tests, `systemctl --user restart pangomesh-web`. Back up the database first (section 9).

## 5. Users

The team logs in with local accounts:

```sh
cd ~/pangomesh/server
python3 manage.py adduser NAME        # asks twice for the password (at least 10 characters); also changes it
python3 manage.py deluser NAME        # removes the user and their sessions
```

`manage.py` uses the same `PMWEB_DB` / `PMWEB_DATA` as the server. If those are set only in the env file, load it first (`set -a; . ~/.config/pangomesh-web/env; set +a`) or pass `--db`.

Logged-in users can set the position of a gateway or relay by hand on the map ("Place another device"). Positions are stored in the `sites` table and shown only in the team view.

## 6. Receiving messages: Cloudloop webhook

This is the path used in the tests: all 17 messages of the November 2026 outdoor test arrived by webhook.

Cloudloop (Ground Control's data platform) can forward every message from a modem to an HTTP destination. It posts a JSON document ("Lingo" format) with the payload and some metadata. The server accepts it at:

```
POST https://<your domain>/ingest/cloudloop/<PMWEB_WEBHOOK_TOKEN>
```

Cloudloop documents no request signature, so the server protects the endpoint in two ways:

1. **Secret path.** The last part of the URL must equal `PMWEB_WEBHOOK_TOKEN` (compared in constant time). A wrong or missing token gets `404`, as if the endpoint did not exist. Generate a long random token:
   ```sh
   python3 -c "import secrets; print(secrets.token_urlsafe(32))"
   ```
   Treat the full URL as a password. The server never writes the token to its log.
2. **Sender IP allowlist (optional, recommended).** Cloudloop's HTTP destination documentation lists the IP addresses its webhooks come from. Put them in `PMWEB_WEBHOOK_IPS`. Other senders get `403`. Check the list in the current Cloudloop documentation; it can change. Behind a reverse proxy, set `PMWEB_TRUST_PROXY=1` so the server sees the real sender IP.

The endpoint answers `200` at once. A body that cannot be parsed is saved in `<data folder>/rejected/` and still answered with `200`, so Cloudloop does not retry it for hours. Cloudloop retries failed deliveries for about 12 h, so a short server outage loses nothing.

Set up the destination in Cloudloop (menu names may differ):

1. Create an HTTP (webhook) destination with the URL above.
2. Route the modem's messages (the Thing that holds your RockBLOCK 9704) to that destination.
3. Send one test message from the gateway ([iridium.md](iridium.md)) and check `journalctl --user -u pangomesh-web` and `python3 manage.py list`.

The payload field is assumed to be base64 (the parser also accepts hex). If a real delivery ends up in `rejected/`, inspect it and import it by hand with `python3 manage.py import-lingo FILE.json`.

The webhook needs a public HTTPS URL, so the server must be reachable from the internet (section 8).

## 7. Receiving messages: Cloudloop API poller (untested)

[`cloudloop_poll.py`](../../server/cloudloop_poll.py) pulls new messages from the Cloudloop Data API instead. It needs nothing public, only an API token from Ground Control. **It has not been tested against the real API.** Field names are handled loosely; run it in dry-run mode first.

```sh
# in ~/.config/pangomesh-web/env: PMWEB_CLOUDLOOP_TOKEN=<token>, PMWEB_CLOUDLOOP_THING=<thing id>
set -a; . ~/.config/pangomesh-web/env; set +a
cd ~/pangomesh/server
python3 cloudloop_poll.py --once --dry-run      # prints what it would ingest
python3 cloudloop_poll.py --once                # one real pass
```

To run it every 5 min, install `deploy/pangomesh-poll.service` and `deploy/pangomesh-poll.timer` as user units and `systemctl --user enable --now pangomesh-poll.timer`. The webhook and the poller can run together: ingestion is deduplicated. The token goes in the request URL, so the poller never prints URLs.

## 8. Going public: reverse proxy with TLS

Do not expose the Python server directly. Put a reverse proxy with TLS in front, for example [Caddy](https://caddyserver.com/), which gets certificates automatically:

```
# /etc/caddy/Caddyfile
tracking.example.org {
    reverse_proxy 127.0.0.1:8780
}
```

Then in the env file: `PMWEB_HOST=127.0.0.1`, `PMWEB_TRUST_PROXY=1`, `PMWEB_SECURE_COOKIE=1`, and restart the service. Open only ports 80 and 443 in the firewall (80 is used for certificate renewal and redirects). The proxy must overwrite or append `X-Forwarded-For`; the server takes its last entry, which is the address the proxy saw. Caddy does this by default.

Check after going public:

```sh
curl -sI https://tracking.example.org/ | head -1                     # 200
curl -s  https://tracking.example.org/api/state                       # 401 if PMWEB_REQUIRE_LOGIN=1
curl -s -o /dev/null -w '%{http_code}\n' -X POST https://tracking.example.org/ingest/cloudloop/wrong   # 404
```

## 9. Backups

The database is a single SQLite file in WAL mode. Copy it safely while the server runs with SQLite's online backup:

```sh
sqlite3 ~/.local/share/pangomesh-web/tracking.db ".backup '$HOME/pm-backup-$(date -u +%Y%m%dT%H%M%SZ).db'"
```

Or stop the service, copy `tracking.db` (and any `-wal` / `-shm` files next to it), and start it again. Back up before every update and before any manual change to the data. Raw payloads are always kept in `messages`, so the decoded tables can be rebuilt from a backup.

Keep backups as private as the live database: the team view data contains exact animal positions.

## 10. Admin commands

Run in `server/`. All take `--db PATH`.

| Command | What it does |
|---|---|
| `manage.py list` | messages and their decoded records and relays |
| `manage.py import-fixtures [FILE]` | import the synthetic examples in `fixtures/` |
| `manage.py import-hex HEX [--received ISO] [--id ID]` | import one payload given as hex |
| `manage.py import-lingo FILE.json` | import a saved Cloudloop JSON (webhook body or API result) |
| `manage.py adduser NAME` / `deluser NAME` | team accounts |
| `manage.py fake [--tags N] [--hours H] [--center LAT,LON]` | fake data for demos (flagged) |
| `manage.py purge-fake` | remove fake data |

## 11. HTTP endpoints

| Method and path | Access | Purpose |
|---|---|---|
| `GET /healthz` | anyone | liveness check |
| `GET /api/me` | anyone | current user or null |
| `GET /api/state` | public rule, or full for team; `401` with `PMWEB_REQUIRE_LOGIN=1` and no login | everything the map needs |
| `GET /api/track/<tag hex>?since=<unix>` | same | track of one tag |
| `POST /api/login`, `/api/logout` | JSON | session |
| `POST /api/site`, `/api/site/clear` | team | set or clear a gateway/relay position |
| `POST /ingest/cloudloop/<token>` | Cloudloop | webhook |

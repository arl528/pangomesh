# Web server and map

Receives the Iridium messages (Cloudloop webhook or API poller), stores them in SQLite, and shows the tags on a Leaflet map. Python standard library only (Python ≥ 3.9, SQLite ≥ 3.25), no build step. It decodes messages with [`../gateway/pm_uplink.py`](../gateway/pm_uplink.py), so keep the repository layout (`server/` next to `gateway/`).

Deployment, configuration and the webhook: [docs/setup/server.md](../docs/setup/server.md). Data protection and the public view: [SECURITY.md](../SECURITY.md).

| File | Role |
|---|---|
| `server.py` | HTTP server: map page, JSON API, login, webhook `/ingest/cloudloop/<token>`. Configuration by environment variables (listed at the top of the file) |
| `pmweb.py` | Storage, idempotent ingestion, team and public views, manual gateway/relay positions, users and sessions |
| `manage.py` | Admin: `adduser`, `deluser`, `import-fixtures`, `import-hex`, `import-lingo`, `fake`, `purge-fake`, `list` (`--db PATH` on every command) |
| `cloudloop_poll.py` | Optional poller for the Cloudloop Data API (written, not yet tested against the real API) |
| `static/` | Map page (`index.html`, `app.js`, `style.css`) and vendored Leaflet 1.9.4 (BSD-2-Clause) |
| `deploy/` | systemd **user** units: `pangomesh-web.service`, and the optional poller `pangomesh-poll.service` + `.timer` |
| `fixtures/example_messages.json` | Two **synthetic** example messages (positions in the open ocean) |
| `tests/test_app.py` | Unit and end-to-end HTTP tests: `python3 -m unittest discover -s tests` |

Local demo:

```sh
python3 manage.py --db /tmp/pm-demo.db import-fixtures
python3 manage.py --db /tmp/pm-demo.db fake --tags 4 --hours 48
python3 manage.py --db /tmp/pm-demo.db adduser demo
python3 server.py --db /tmp/pm-demo.db --host 127.0.0.1 --port 8780
```

Map tiles are loaded from OpenStreetMap by the browser; respect the [OSM tile usage policy](https://operations.osmfoundation.org/policies/tiles/) for anything beyond light use.

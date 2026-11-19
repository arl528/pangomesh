# Security and data protection

PangoMesh tracks animals that are targets of poaching and trafficking. A leaked position can kill an animal. Please treat location data, and anything that reveals where tags, relays or gateways are, as sensitive.

## Reporting a vulnerability

Please do **not** open a public issue for a security problem. Use GitHub's private reporting for this repository (Security tab, "Report a vulnerability"). We aim to answer within two weeks. Include the affected component (firmware, gateway, server), a description, and how to reproduce it.

## What the system protects, and what it does not

| Layer | Protection | Not protected |
|---|---|---|
| LoRa radio (tags, relays, gateway) | CRC only, against corruption | **No encryption, no authentication.** Anyone with a LoRa receiver on the channel can read tag IDs and positions, and can inject well-formed frames. Relays and gateways reveal their presence by their tree beacons |
| Iridium (RockBLOCK 9704 → Cloudloop) | Transported by the satellite operator and its data service | Payloads are not encrypted end to end by PangoMesh |
| Webhook (Cloudloop → server) | Secret URL path (`PMWEB_WEBHOOK_TOKEN`), optional sender IP allowlist (`PMWEB_WEBHOOK_IPS`), HTTPS when behind a TLS reverse proxy | Cloudloop documents no request signature; whoever learns the secret URL (and passes the IP allowlist, if set) can post fake messages. Keep the token long and random, and rotate it if it may have leaked |
| Web server | Login with scrypt-hashed passwords, HttpOnly SameSite=Strict session cookies, JSON-only POST, lock-out after 10 failed logins per IP for 15 min, strict Content-Security-Policy | Single shared team role (no per-user permissions yet) |

## Anti-poaching rules for the public view

The server can show a public, anonymous map. It is designed to be useless for finding an animal:

- positions only as the centre of a 0.05° grid cell (about 5.5 km), never the exact point;
- only data older than 48 h; dates rounded to the day, last-heard times to the hour;
- no gateways, no relays, no raw messages, no sequence numbers, no signal data.

Settings: `PMWEB_PUBLIC_GRID_DEG` and `PMWEB_PUBLIC_DELAY_H`. To switch the public view off completely, set `PMWEB_REQUIRE_LOGIN=1` (then every map request needs a login). Think about your species and site before enabling it: for a small, well-known population even a 5 km cell can be too precise. When in doubt, keep it off.

## Rules for operators and contributors

- Never commit or post real positions, tracks, screenshots of the team map, device IMEIs, Cloudloop account or Thing identifiers, webhook URLs, tokens or passwords. Use synthetic coordinates in tests and examples (this repository uses points in the open ocean).
- Keep the server's database and its environment file (`~/.config/pangomesh-web/env`, mode 600) outside any repository or file-sync folder.
- Give team accounts only to people who need exact positions. Remove accounts when people leave (`manage.py deluser`).
- Field notes with relay and gateway positions are as sensitive as tag positions.
- Report a lost or stolen gateway: its SD card holds every record it collected. Consider full-disk encryption of the Pi's data partition for deployments where this matters (not part of the current setup).

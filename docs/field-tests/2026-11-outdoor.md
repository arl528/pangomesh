# Outdoor end-to-end test, 18-19 November 2026

First test of the whole chain outdoors, from tag to website: tag, relay, gateway radio, Pi, RockBLOCK 9704, Iridium, Cloudloop, webhook, map. Location: Cambridge, Massachusetts (USA), urban area. 916 MHz (US ISM band).

Positions, maps and the track are not published (see [SECURITY.md](../../SECURITY.md)). Only aggregate numbers are given.

## Goal

1. The full data path works without a laptop in the loop: messages arrive on the website by webhook.
2. Relays carry tag beacons to the gateway while a tag moves.
3. Iridium sends complete within the Pi's power window, and nothing is lost when a send fails.

## Setup

| Part | Configuration |
|---|---|
| Gateway | Bench gateway placed outdoors: Raspberry Pi 4 + RAK3172 gateway radio + RockBLOCK 9704, Iridium antenna with a view of the sky. Current firmware with the relay list (`RL`) and the fast siting beacon; Pi software with uplink v3 and the installation check. |
| Relays | Nucleo-L476RG + SX1262 shield. Relay `D242` ran the current firmware (siting LED, CAD before DATA). |
| Tag | A tag sending the 24-byte PangoMesh beacon, carried on foot. |
| Server | The tracking website ([setup/server.md](../setup/server.md)) with the Cloudloop webhook. Its data was cleared before the test. |
| Radio | 916 MHz, SF10, BW125, CR 4/5, 14 dBm |

## Settings

| Phase | `PERIOD_MIN` (wake) | `RATE_MIN` (records per tag) | Why |
|---|---|---|---|
| Test | 6 | 1 | fast feedback: a message every ~6 min, one point per tag per minute |
| Field | 60 | 10 | the planned field settings: hourly message, one point per tag per 10 min |

The test settings produce about ten times more data per hour than the field settings. The costs below are therefore not representative of field operation; see [costs.md](../costs.md) for that.

## Results

| Measure | Result |
|---|---|
| Iridium messages sent | 17 |
| Messages delivered to the website (webhook) | 17 of 17 |
| Total payload | 1,422 B (84 B per message on average) |
| Iridium data cost | about $0.65 |
| Messages with test settings | 13, from 21:24 to 22:35 UTC, about every 6 min |
| Send time (start of send to "complete") | 10-17 s for most messages |
| Sends that timed out | 2; their records went in the next message |
| Records lost | none found |
| Tag points on the website | 117 |
| Points that arrived through relay `D242` | 65 of 117 |
| Tag tracked over | about 800 m |

## What went well

- **The whole chain worked unattended.** The gateway woke on schedule, collected, sent and powered down; every message reached the website by webhook without manual steps.
- **No data loss on failed sends.** The two timeouts left their records marked unsent in the gateway database; the next message carried them. This is the designed behaviour, now confirmed outdoors.
- **Fast sends.** With a reasonable sky, most sends completed in 10-17 s, far inside the Pi's 5 min power window.
- **The relay mattered.** More than half of the points (65 of 117) reached the gateway through relay `D242`.
- **Relay reporting.** The v3 messages carried the list of relays the gateway heard, so relay health was visible on the website without visiting the site.

## Issues and limits

- **Short test, urban setting.** One evening, one gateway, a walked tag. It says nothing yet about range under forest canopy, long-term battery life, or behaviour over weeks.
- **Bench gateway, not the field box.** The gateway was the bench assembly placed outdoors, not the closed enclosure on battery packs.
- **Two send timeouts** in 17. Harmless for data, but each costs a full wait of Pi energy. A better sky view reduces them.
- **Costs at test settings** are not field costs (see Settings).
- Earlier bench sessions in the days before the test found and fixed several gateway problems (UART noise at Pi power-on, a corrupted script after a power cut, an Ethernet link race, a lost radio clock). They are listed in [operations/maintenance.md](../operations/maintenance.md#known-failure-modes).

## Conclusions

- The end-to-end path (tag to website by Iridium) works, with all messages delivered by webhook.
- Retrying unsent records in the next message is enough to cope with occasional failed sends; no separate retry logic is needed.
- At field settings (hourly wake, one point per tag per 10 min) the expected cost is about $1 per tag per day ([costs.md](../costs.md)).
- Next tests: the closed field enclosures on their battery packs, several relays in a multi-hop chain, a forest site, and a multi-week run to measure battery life ([roadmap.md](../roadmap.md)).

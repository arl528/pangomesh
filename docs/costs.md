# Running costs (Iridium)

The main running cost of PangoMesh is Iridium data. This page gives the cost model, worked examples and the numbers from the November 2026 outdoor test. Hardware costs are in [hardware/bom.md](hardware/bom.md).

**All prices are approximate, in US dollars without tax, from Ground Control's prepaid IMT offer as seen in November 2026. Check current prices before you plan a budget.**

## Prices (November 2026, to verify)

| Item | Price |
|---|---|
| Monthly line fee | about $15 per modem per month |
| Smallest prepaid data pack | 64,000 B for $29, about **$0.45 per 1,000 B**, valid 12 months, shared by the modems of an account |
| Larger packs | about $0.41 per 1,000 B (512 KB pack) and $0.37 per 1,000 B (2 MB pack) |
| Minimum per message | **25 B**: a smaller message is billed as 25 B |

Billing counts the payload bytes exactly (a 37 B test message took 37 B off the balance), with the 25 B minimum. A plan may also have a minimum contract length.

## Message size

The gateway sends one message per wake, only if it has something new. Formats are defined in [uplink-format.md](uplink-format.md).

| Format | Size in bytes |
|---|---|
| v2 | `8 + 12 × records` |
| v3 (v2 + relay list; the default when the gateway radio reports relays) | `8 + 1 + 5 × relays + 12 × records` |
| "gateway alive" (installation check, no record) | `9 + 5 × relays` (billed as 25 B when smaller) |

Records per message: the gateway radio stores **at most one record per tag every `RATE` minutes** (default 10). Tags beacon every 1-2 min, so a tag in range gives about `60 / RATE` records per hour, whatever the wake period. With hourly wakes and `RATE` = 10: about 6 records per tag per message.

## Cost formula

```
bytes per message  B = 9 + 5 R + 12 T (60 / RATE) (PERIOD / 60)      (v3; at least 25)
bytes per day      D = B × (24 × 60 / PERIOD)
cost per day         = D × price per byte          (about $0.45 / 1,000 B)
cost per month       = 30 × cost per day + line fee
```

`T` = tags in range, `R` = relays reported, `RATE` and `PERIOD` in minutes. Tags that are not heard send nothing, and a wake with nothing new sends nothing.

Simplified, for hourly wakes: each tag costs `12 × 60 / RATE` bytes per hour. At `RATE` = 10 that is 72 B/h, 1,728 B/day, about **$0.78 per tag per day**. With the header and two relays, one tag costs about **$1 per day**. This is the figure we use for planning: **about $1 per tag per day at field settings**.

## Examples

Hourly wakes, 2 relays, price $0.453 per 1,000 B, line fee not included:

| `RATE` (min) | Tags | Bytes per message | Data per day | Cost per day | Cost per 30 days | Per tag per day |
|---|---|---|---|---|---|---|
| 10 | 1 | 91 | 2,184 B | $0.99 | $30 | $0.99 |
| 10 | 5 | 379 | 9,096 B | $4.12 | $124 | $0.82 |
| 10 | 10 | 739 | 17,736 B | $8.03 | $241 | $0.80 |
| 10 | 20 | 1,459 | 35,016 B | $15.86 | $476 | $0.79 |
| 30 | 5 | 139 | 3,336 B | $1.51 | $45 | $0.30 |
| 30 | 10 | 259 | 6,216 B | $2.82 | $85 | $0.28 |
| 60 | 5 | 79 | 1,896 B | $0.86 | $26 | $0.17 |
| 60 | 10 | 139 | 3,336 B | $1.51 | $45 | $0.15 |

Add about $15 per gateway per month for the line.

What changes the cost:

- **`RATE`** sets the data volume. Going from 10 to 30 min cuts the cost per tag by about two thirds; the track gets coarser. The full detail stays in the gateway's database for download on site.
- **`PERIOD`** changes how fresh the data is, and the overhead (9 B header + 5 B per relay per message), but hardly the volume of records. Fewer wakes also save gateway energy.
- **Tags out of range** cost nothing.
- **Failed sends** cost nothing extra: the records go in the next message.
- A larger data pack lowers the price per byte by up to about 20 %.

The message size is capped by `--budget` (default 5,000 B, about $2.30). Records that do not fit wait for the next message.

## Outdoor test, November 2026

Measured on the 18-19 November 2026 outdoor test ([field-tests/2026-11-outdoor.md](field-tests/2026-11-outdoor.md)):

| Item | Value |
|---|---|
| Messages sent and delivered | 17 |
| Total payload | 1,422 B (84 B per message on average) |
| Data cost | about $0.65 (1,422 B × $0.45 / 1,000 B) |
| Settings for most of the test | wake every 6 min, one record per tag per minute (test settings, much more data per hour than the field settings) |

## Hardware cost

See [hardware/bom.md](hardware/bom.md) for parts, quantities and approximate prices. Batteries are a recurring cost too: see [operations/maintenance.md](operations/maintenance.md#batteries) for pack life.

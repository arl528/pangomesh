# Mesh protocol (protocol version 1)

Relays and the gateway radio form a tree rooted at the gateway. Every frame uses the same LoRa channel as the tags ([beacon-format.md](beacon-format.md)): 916.0 MHz, SF10, BW 125 kHz, CR 4/5, preamble 8, sync word 0x3444. The canonical definitions are in [`firmware/common/pm_proto.h`](../firmware/common/pm_proto.h); the host test [`tools/test_proto.cpp`](../tools/test_proto.cpp) exercises every builder and parser.

## Frame types

Every mesh frame starts with a binary magic byte and the protocol version (1). All multi-byte fields are little-endian. Every frame ends with the same CRC-16/CCITT-FALSE as the tag beacon, computed over all bytes before it and stored little-endian.

| Magic | Name | Direction | Length | Time on air (SF10) |
|---|---|---|---|---|
| 0xA7 | Tag beacon | tag → anyone | 24 B | 371 ms |
| 0xB1 | DATA | child → parent (one hop) | 11 + 28·n + 2 B (n = 1..8) | 535 ms (n = 1) to 2.13 s (n = 8) |
| 0xB2 | ACK | parent → child | 9 B | 248 ms |
| 0xB3 | Tree beacon | gateway, then flooded by relays | 13 B | 289 ms |

### DATA (0xB1)

| Offset | Size | Field |
|---|---|---|
| 0 | 1 | 0xB1 |
| 1 | 1 | version (1) |
| 2 | 2 | src: sender of this hop |
| 4 | 2 | dst: the next hop (the sender's parent) |
| 6 | 1 | frame seq (per sender) |
| 7 | 1 | hops travelled so far, this hop included (1 = first hop) |
| 8 | 2 | sender battery in cV (relays send 0: not measured yet) |
| 10 | 1 | n: number of entries (1..8) |
| 11 | 28·n | entries |
| end | 2 | CRC-16 |

Each entry (28 B): the raw 24-byte tag beacon as first heard (its own CRC included), then `rssi` (i8, dBm) and `snr` (i8, dB) at the first receiver, then `age_s` (u16): seconds since the first receiver heard it, refreshed at each hop.

### ACK (0xB2)

`[0] 0xB2  [1] version  [2..3] acker ID  [4..5] dst (the child)  [6] frame seq being acknowledged  [7..8] CRC-16`

### Tree beacon (0xB3)

`[0] 0xB3  [1] version  [2..3] sender ID  [4..5] root (gateway) ID  [6] sender's hops to the root (gateway = 0)  [7..10] root clock (s)  [11..12] CRC-16`

The root clock is UTC (seconds since 1970) once the gateway was given the time (`TIME`), otherwise its uptime. Each new root beacon has a new clock value, so the clock also numbers the "wave".

## How the tree forms

```mermaid
sequenceDiagram
    participant G as Gateway radio (root)
    participant R1 as Relay 1 (hops 1)
    participant R2 as Relay 2 (hops 2)
    G->>R1: 0xB3 hops=0, clock=t
    Note over R1: parent = G
    R1->>R2: 0xB3 hops=1, clock=t (after 0.5-3 s)
    Note over R2: parent = R1
    R2->>R2: rebroadcast hops=2 (once per wave)
```

1. The gateway sends a tree beacon every 10 s (+0 to 1 s) during the first hour after boot (for relay siting), then every 60 s (+0 to 2 s).
2. A relay that hears a tree beacon considers its sender as parent (`pm_parent_consider`):
   - beacons from itself, about itself as root, or with hops ≥ 8 are ignored;
   - a beacon from the current parent always refreshes it;
   - another node wins if the relay has no live parent, or it has fewer hops, or equal hops and an RSSI more than 3 dB higher;
   - a node other than the current parent is only accepted if its root clock is at least as fresh as the last wave accepted. An old wave echoed back by a child can therefore never become the parent (no loops).
3. When it accepts or refreshes a parent, the relay rebroadcasts that wave once, with its own ID and hops + 1, after a random delay of 0.5 to 3 s.
4. A parent not heard for 190 s (about 3 missed beacons at the normal rate) is dropped. The relay keeps queueing beacons until it finds a parent again.

## How a beacon travels

```mermaid
sequenceDiagram
    participant T as Tag
    participant R2 as Relay 2
    participant R1 as Relay 1
    participant G as Gateway radio
    T->>R2: 0xA7 beacon (24 B)
    Note over R2: queue, wait 1.5 s + 0-3 s, CAD
    R2->>R1: 0xB1 DATA src=R2 dst=R1 hops=1
    R1->>R2: 0xB2 ACK (after 100 ms)
    Note over R1: de-duplicate, queue, CAD
    R1->>G: 0xB1 DATA src=R1 dst=G hops=2
    G->>R1: 0xB2 ACK (after 100 ms)
    Note over G: de-duplicate, rate limit, store record
```

- A relay queues each new beacon (32 entries). The first entry starts a batching timer of 1.5 s plus 0 to 3 s jitter (two relays hearing the same beacon then rarely collide).
- Before each DATA frame the relay runs LoRa channel activity detection (CAD, about 16 ms). If the channel is busy it retries in 0.3 to 1.5 s without counting an attempt.
- If no ACK arrives within 1.5 s, the relay resends the same frame after 2, 4, 8, 16, then 30 s (each ±50 %), indefinitely. If its parent changed meanwhile, the frame's `dst` is updated.
- A node receiving a DATA frame addressed to it ACKs it, also when it is a duplicate (the first ACK may have been lost), and processes it only once (de-duplication by (src, frame seq) over 10 min).
- Beacons are de-duplicated by (tag ID, seq) over 10 min at every relay and at the gateway, so a beacon heard by several relays is stored once.
- A rebooted relay starts its frame seq at a random value, so its new frames are not mistaken for old ones.
- The gateway also hears tags directly (`via` = `GATE`, hops 0).

## Gateway record rules

The gateway radio stores at most one record per tag every `RATE` minutes (default 10). A new beacon from the same tag inside that interval is counted and dropped; the tag keeps its own full log if it has one. Records sit in a RAM ring of 120 entries until the Pi collects them (`DUMP`, then `CLR`). See [firmware/gateway-rak3172/README.md](../firmware/gateway-rak3172/README.md).

## Timing constants

| Constant | Value | Where |
|---|---|---|
| Tree beacon period | 60 s (10 s in the gateway's first hour) | `PM_BEACON_PERIOD_MS`, `BEACON_FAST_MS` |
| Parent timeout | 190 s | `PM_PARENT_TIMEOUT_MS` |
| De-duplication window | 10 min | `PM_DEDUP_WINDOW_MS` |
| Max hops | 8 | `PM_MAX_HOPS` |
| Relay queue | 32 beacons | `QUEUE_N` |
| Beacons per DATA frame | up to 8 | `PM_DATA_MAX_N` |
| ACK delay | 100 ms | `ACK_DELAY_MS` |
| ACK wait | 1.5 s after the end of TX | relay `sendFrame()` |

## Known limits

- No listen-before-talk on the gateway, and none on relay ACKs and tree-beacon rebroadcasts (only relay DATA frames use CAD).
- No encryption or authentication. Any receiver on the channel can read tag positions; anyone can inject frames with a valid CRC. See [SECURITY.md](../SECURITY.md).
- A single channel and spreading factor for everything. Capacity was tested with a handful of tags and two relays only.
- Relay battery voltage is not measured (sent as 0).
- One gateway (root) per network. Several gateways in range of each other would each build their own tree; relays would pick by hops and RSSI.
- Duty cycle is not limited in firmware (fine for the 916 MHz US tests; required for EU 868: [regulatory.md](regulatory.md)).

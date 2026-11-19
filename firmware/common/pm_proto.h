// PangoMesh protocol: GasCap Mode A decode + mesh frames (header-only, no Arduino deps).
//
// Canonical copy: firmware/common/pm_proto.h. The RAK3172 sketch keeps an
// identical copy next to its .ino (Arduino IDE cannot include outside the
// sketch folder); tools/check_proto_copies.sh fails if they differ.
//
// All mesh frames share the tag channel (916 MHz SF10/BW125 CR4/5, preamble 8,
// sync 0x3444). They start with a binary magic byte (0xB1..0xB3), so other
// receivers on the channel (that decode 0xA7 beacons and parse ASCII commands)
// and the tags (ASCII commands only) ignore them.
//
// Version 1 (step 2): DATA carries a destination (next hop), and the root
// (gateway) floods a tree beacon 0xB3 that relays use to pick a parent.
#pragma once
#include <stdint.h>
#include <string.h>

// ---------------- Radio (must match GasCap_FieldTracker) ----------------
#define PM_FREQ_HZ        916000000UL
#define PM_SF             10
#define PM_BW_KHZ         125
#define PM_CR_DENOM       5          // 4/5
#define PM_PREAMBLE       8
#define PM_SYNC_SX126X    0x3444     // public LoRa sync word (SX127x 0x34)

// ---------------- Frame magics ----------------
#define PM_MAGIC_TAG      0xA7       // GasCap / Heltec Mode A beacon (24 B)
#define PM_MAGIC_DATA     0xB1       // child -> parent: relayed tag beacons
#define PM_MAGIC_ACK      0xB2       // parent -> child: DATA received
#define PM_MAGIC_BEACON   0xB3       // tree beacon, flooded from the root
#define PM_VERSION        1

#define PM_TAG_LEN        24
#define PM_DATA_HDR       11
#define PM_DATA_ENTRY     28         // 24 B raw tag beacon + rssi + snr + age_s u16
#define PM_DATA_MAX_N     8
#define PM_ACK_LEN        9
#define PM_BEACON_LEN     13
#define PM_ID_NONE        0x0000
#define PM_MAX_HOPS       8

// ---------------- Tree timing (bench values) ----------------
#define PM_BEACON_PERIOD_MS   60000UL          // root sends 0xB3 this often
#define PM_PARENT_TIMEOUT_MS  190000UL         // ~3 missed beacons -> parent lost
#define PM_DEDUP_WINDOW_MS    600000UL

// CRC16-CCITT-FALSE (poly 0x1021, init 0xFFFF), same as the tags and the RAK master.
static inline uint16_t pm_crc16(const uint8_t *d, uint16_t n)
{
  uint16_t crc = 0xFFFF;
  for (uint16_t i = 0; i < n; i++) {
    crc ^= (uint16_t)d[i] << 8;
    for (uint8_t b = 0; b < 8; b++)
      crc = (crc & 0x8000) ? (uint16_t)((crc << 1) ^ 0x1021) : (uint16_t)(crc << 1);
  }
  return crc;
}

static inline uint16_t pm_rd16le(const uint8_t *p) { return (uint16_t)(p[0] | ((uint16_t)p[1] << 8)); }
static inline uint32_t pm_rd32le(const uint8_t *p)
{
  return (uint32_t)p[0] | (uint32_t)p[1] << 8 | (uint32_t)p[2] << 16 | (uint32_t)p[3] << 24;
}
static inline void pm_wr16le(uint8_t *p, uint16_t v) { p[0] = (uint8_t)v; p[1] = (uint8_t)(v >> 8); }
static inline void pm_wr32le(uint8_t *p, uint32_t v)
{
  p[0] = (uint8_t)v; p[1] = (uint8_t)(v >> 8); p[2] = (uint8_t)(v >> 16); p[3] = (uint8_t)(v >> 24);
}

// ---------------- Mode A tag beacon ----------------
// GasCap memcpy's a packed struct: every field little-endian EXCEPT the id,
// which radioId() byte-swaps, so it is big-endian on air (docs/beacon-format.md).
typedef struct {
  uint16_t id;
  uint8_t  seq;
  int32_t  lat;    // deg * 1e7 (0 = no fix)
  int32_t  lon;
  int16_t  alt;    // dm (-9999 = test/fake position, see docs/beacon-format.md)
  uint16_t press;  // Pa / 2
  int16_t  temp;   // degC * 100
  uint16_t hum;    // %RH * 100
  uint16_t vbat;   // cV
} pm_tag_t;

static inline bool pm_tag_valid(const uint8_t *b, uint16_t n)
{
  return n == PM_TAG_LEN && b[0] == PM_MAGIC_TAG && pm_crc16(b, 22) == pm_rd16le(b + 22);
}

static inline void pm_tag_decode(const uint8_t *b, pm_tag_t *t)
{
  t->id    = (uint16_t)(b[1] << 8 | b[2]);
  t->seq   = b[3];
  t->lat   = (int32_t)pm_rd32le(b + 4);
  t->lon   = (int32_t)pm_rd32le(b + 8);
  t->alt   = (int16_t)pm_rd16le(b + 12);
  t->press = pm_rd16le(b + 14);
  t->temp  = (int16_t)pm_rd16le(b + 16);
  t->hum   = pm_rd16le(b + 18);
  t->vbat  = pm_rd16le(b + 20);
}

// ---------------- DATA frame (child -> parent, one hop) ----------------
// [0] 0xB1  [1] version  [2..3] src (sender of this hop, LE)  [4..5] dst (next hop, LE)
// [6] frame seq (per src)  [7] hops travelled so far, this hop included (1 = first hop)
// [8..9] src vbat cV (LE)  [10] n entries
// n x { [0..23] raw tag beacon as first heard (CRC included, checked end to end)
//       [24] rssi dBm (int8)  [25] snr dB (int8)    (at the first receiver)
//       [26..27] age s (LE): time since the first receiver heard it }
// [last 2] crc16 over everything before it (LE)
static inline uint16_t pm_data_len(uint8_t n) { return PM_DATA_HDR + (uint16_t)n * PM_DATA_ENTRY + 2; }

static inline void pm_data_header(uint8_t *f, uint16_t src, uint16_t dst, uint8_t fseq, uint8_t hops,
                                  uint16_t vbat_cv)
{
  f[0] = PM_MAGIC_DATA; f[1] = PM_VERSION;
  pm_wr16le(f + 2, src); pm_wr16le(f + 4, dst);
  f[6] = fseq; f[7] = hops;
  pm_wr16le(f + 8, vbat_cv); f[10] = 0;
}

static inline uint16_t pm_data_src(const uint8_t *f)  { return pm_rd16le(f + 2); }
static inline uint16_t pm_data_dst(const uint8_t *f)  { return pm_rd16le(f + 4); }
static inline uint8_t  pm_data_fseq(const uint8_t *f) { return f[6]; }
static inline uint8_t  pm_data_hops(const uint8_t *f) { return f[7]; }
static inline uint16_t pm_data_vbat(const uint8_t *f) { return pm_rd16le(f + 8); }
static inline uint8_t  pm_data_n(const uint8_t *f)    { return f[10]; }
static inline const uint8_t *pm_data_entry(const uint8_t *f, uint8_t i)
{
  return f + PM_DATA_HDR + (uint16_t)i * PM_DATA_ENTRY;
}

// Appends one beacon; returns false when the frame is full.
static inline bool pm_data_add(uint8_t *f, const uint8_t *tag24, int8_t rssi, int8_t snr, uint16_t age_s)
{
  uint8_t n = f[10];
  if (n >= PM_DATA_MAX_N) return false;
  uint8_t *e = f + PM_DATA_HDR + (uint16_t)n * PM_DATA_ENTRY;
  memcpy(e, tag24, PM_TAG_LEN);
  e[24] = (uint8_t)rssi; e[25] = (uint8_t)snr;
  pm_wr16le(e + 26, age_s);
  f[10] = n + 1;
  return true;
}

// Writes the CRC, returns the total length to send.
static inline uint16_t pm_data_seal(uint8_t *f)
{
  uint16_t n = pm_data_len(f[10]) - 2;
  pm_wr16le(f + n, pm_crc16(f, n));
  return n + 2;
}

static inline bool pm_data_valid(const uint8_t *f, uint16_t len)
{
  if (len < PM_DATA_HDR + 2 || f[0] != PM_MAGIC_DATA || f[1] != PM_VERSION) return false;
  if (f[10] == 0 || f[10] > PM_DATA_MAX_N || len != pm_data_len(f[10])) return false;
  return pm_crc16(f, len - 2) == pm_rd16le(f + len - 2);
}

// ---------------- ACK frame (parent -> child) ----------------
// [0] 0xB2  [1] version  [2..3] acker id  [4..5] dst (child) id  [6] frame seq  [7..8] crc16
static inline uint16_t pm_ack_build(uint8_t *f, uint16_t acker, uint16_t dst, uint8_t fseq)
{
  f[0] = PM_MAGIC_ACK; f[1] = PM_VERSION;
  pm_wr16le(f + 2, acker); pm_wr16le(f + 4, dst); f[6] = fseq;
  pm_wr16le(f + 7, pm_crc16(f, 7));
  return PM_ACK_LEN;
}

static inline bool pm_ack_valid(const uint8_t *f, uint16_t len)
{
  return len == PM_ACK_LEN && f[0] == PM_MAGIC_ACK && f[1] == PM_VERSION &&
         pm_crc16(f, 7) == pm_rd16le(f + 7);
}

// ---------------- Tree beacon 0xB3 ----------------
// [0] 0xB3  [1] version  [2..3] sender id  [4..5] root id  [6] sender hops to root (root = 0)
// [7..10] root clock s (LE): UTC if the root has it (> 1e9), else root uptime.
//         Each root beacon has a new clock value, so it also numbers the flood "wave".
// [11..12] crc16
typedef struct { uint16_t sender; uint16_t root; uint8_t hops; uint32_t clock; } pm_beacon_t;

static inline uint16_t pm_beacon_build(uint8_t *f, uint16_t sender, uint16_t root, uint8_t hops, uint32_t clock)
{
  f[0] = PM_MAGIC_BEACON; f[1] = PM_VERSION;
  pm_wr16le(f + 2, sender); pm_wr16le(f + 4, root); f[6] = hops;
  pm_wr32le(f + 7, clock);
  pm_wr16le(f + 11, pm_crc16(f, 11));
  return PM_BEACON_LEN;
}

static inline bool pm_beacon_parse(const uint8_t *f, uint16_t len, pm_beacon_t *b)
{
  if (len != PM_BEACON_LEN || f[0] != PM_MAGIC_BEACON || f[1] != PM_VERSION) return false;
  if (pm_crc16(f, 11) != pm_rd16le(f + 11)) return false;
  b->sender = pm_rd16le(f + 2); b->root = pm_rd16le(f + 4); b->hops = f[6]; b->clock = pm_rd32le(f + 7);
  return true;
}

// Sender id of any valid-looking mesh frame (for the IGNORE bench command), PM_ID_NONE otherwise.
static inline uint16_t pm_frame_sender(const uint8_t *f, uint16_t len)
{
  if (len >= 4 && (f[0] == PM_MAGIC_DATA || f[0] == PM_MAGIC_ACK || f[0] == PM_MAGIC_BEACON))
    return pm_rd16le(f + 2);
  return PM_ID_NONE;
}

// ---------------- Duplicate filter (16-bit id, 8-bit seq) ----------------
// Small ring. Used for tag beacons (tag id, seq) and DATA frames (src, fseq).
#define PM_DEDUP_N 64
typedef struct { uint32_t key[PM_DEDUP_N]; uint32_t t[PM_DEDUP_N]; uint8_t head; } pm_dedup_t;

// Returns true if (id, seq) was seen within window_ms; otherwise records it.
static inline bool pm_dedup_seen(pm_dedup_t *d, uint16_t id, uint8_t seq, uint32_t now_ms, uint32_t window_ms)
{
  uint32_t key = 0x01000000UL | ((uint32_t)id << 8) | seq;   // bit 24 marks a used slot
  for (uint8_t i = 0; i < PM_DEDUP_N; i++)
    if (d->key[i] == key && now_ms - d->t[i] < window_ms) return true;
  d->key[d->head] = key; d->t[d->head] = now_ms;
  d->head = (uint8_t)((d->head + 1) % PM_DEDUP_N);
  return false;
}

// ---------------- Parent selection (relays) ----------------
// Lowest hop count wins; equal hops -> stronger RSSI by > 3 dB (hysteresis).
// A node other than the current parent is only accepted with a root clock at
// least as fresh as the last wave accepted: an old wave echoed by a child
// (whose own parent is us) can then never become our parent (no loops).
// The current parent is always refreshed (also covers a rebooted root whose
// clock restarted), and it is lost after PM_PARENT_TIMEOUT_MS without a beacon.
typedef struct {
  uint16_t id; uint16_t root; uint8_t hops; int16_t rssi; uint32_t heardMs; uint32_t clock;
} pm_parent_t;

static inline bool pm_parent_alive(const pm_parent_t *p, uint32_t now_ms)
{
  return p->id != PM_ID_NONE && now_ms - p->heardMs < PM_PARENT_TIMEOUT_MS;
}

// Returns true when the beacon makes its sender the (new or refreshed) parent.
static inline bool pm_parent_consider(pm_parent_t *p, uint16_t self, const pm_beacon_t *b, int16_t rssi,
                                      uint32_t now_ms)
{
  if (b->sender == self || b->root == self || b->hops >= PM_MAX_HOPS) return false;
  bool have = pm_parent_alive(p, now_ms);
  if (have && b->sender == p->id) {
    p->hops = b->hops; p->root = b->root; p->rssi = rssi; p->heardMs = now_ms; p->clock = b->clock;
    return true;
  }
  if (have && (int32_t)(b->clock - p->clock) < 0) return false;     // stale wave
  bool better = !have || b->hops < p->hops || (b->hops == p->hops && rssi > p->rssi + 3);
  if (!better) return false;
  p->id = b->sender; p->root = b->root; p->hops = b->hops; p->rssi = rssi; p->heardMs = now_ms;
  p->clock = b->clock;
  return true;
}

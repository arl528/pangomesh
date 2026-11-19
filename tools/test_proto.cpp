// Host test for firmware/common/pm_proto.h (protocol v1).  Build + run:  sh tools/run_tests.sh
#include <cstdio>
#include <cstring>
#include "pm_proto.h"

static int fails = 0;
#define CHECK(c) do { if (!(c)) { printf("FAIL line %d: %s\n", __LINE__, #c); fails++; } } while (0)

// Same packed struct the GasCap memcpy's onto the air (little-endian MCU).
typedef struct __attribute__((packed)) {
  uint8_t magic; uint16_t id; uint8_t seq; int32_t lat; int32_t lon; int16_t alt;
  uint16_t press; int16_t temp; uint16_t hum; uint16_t vbat; uint16_t crc;
} gascap_pkt_t;

static void makeBeacon(uint8_t *out, uint16_t id, uint8_t seq, int32_t lat, int32_t lon)
{
  gascap_pkt_t p = {};
  p.magic = 0xA7;
  p.id = (uint16_t)((id >> 8) | (id << 8));   // radioId() swap -> big-endian on air
  p.seq = seq; p.lat = lat; p.lon = lon; p.alt = -9999; p.press = 50650; p.temp = 2512;
  p.hum = 6100; p.vbat = 371;
  p.crc = pm_crc16((uint8_t *)&p, 22);
  memcpy(out, &p, sizeof(p));
}

int main()
{
  CHECK(sizeof(gascap_pkt_t) == PM_TAG_LEN);
  CHECK(pm_crc16((const uint8_t *)"123456789", 9) == 0x29B1);    // CCITT-FALSE check value

  uint8_t b[24];
  makeBeacon(b, 0x34D6, 200, -123456700, 987654300);
  CHECK(pm_tag_valid(b, 24));
  CHECK(!pm_tag_valid(b, 23));
  pm_tag_t t; pm_tag_decode(b, &t);
  CHECK(t.id == 0x34D6 && t.seq == 200 && t.lat == -123456700 && t.lon == 987654300);
  CHECK(t.alt == -9999 && t.vbat == 371 && t.temp == 2512);
  b[5] ^= 1; CHECK(!pm_tag_valid(b, 24)); b[5] ^= 1;

  // DATA v1 round trip, full frame, with destination
  uint8_t f[256];
  pm_data_header(f, 0xBEEF, 0x1234, 7, 2, 412);
  for (int i = 0; i < PM_DATA_MAX_N; i++) {
    uint8_t e[24]; makeBeacon(e, 0x0AEA, (uint8_t)i, i, -i);
    CHECK(pm_data_add(f, e, (int8_t)(-100 - i), (int8_t)(-5 + i), (uint16_t)(i * 10)));
  }
  CHECK(!pm_data_add(f, b, 0, 0, 0));            // 9th entry refused
  uint16_t len = pm_data_seal(f);
  CHECK(len == PM_DATA_HDR + 8 * PM_DATA_ENTRY + 2 && len <= 255);
  CHECK(pm_data_valid(f, len));
  CHECK(pm_data_src(f) == 0xBEEF && pm_data_dst(f) == 0x1234 && pm_data_fseq(f) == 7);
  CHECK(pm_data_hops(f) == 2 && pm_data_vbat(f) == 412 && pm_data_n(f) == 8);
  const uint8_t *e3 = pm_data_entry(f, 3);
  CHECK(pm_tag_valid(e3, 24) && (int8_t)e3[24] == -103 && (int8_t)e3[25] == -2 && pm_rd16le(e3 + 26) == 30);
  f[40] ^= 0x10; CHECK(!pm_data_valid(f, len)); f[40] ^= 0x10;
  CHECK(!pm_data_valid(f, len - 1));
  f[1] = 0; CHECK(!pm_data_valid(f, len)); f[1] = PM_VERSION;      // v0 frames rejected
  // re-addressing (relay changes parent before a retry) keeps the frame valid after resealing
  pm_wr16le(f + 4, 0x5678); CHECK(!pm_data_valid(f, len));
  CHECK(pm_data_seal(f) == len && pm_data_valid(f, len) && pm_data_dst(f) == 0x5678);
  CHECK(f[0] != 0xA7 && (f[0] < 0x20 || f[0] > 0x7E));   // never parsed as ASCII by the RAK master
  CHECK(pm_frame_sender(f, len) == 0xBEEF);

  // ACK
  uint8_t a[16];
  CHECK(pm_ack_build(a, 0x1234, 0xBEEF, 7) == PM_ACK_LEN);
  CHECK(pm_ack_valid(a, PM_ACK_LEN) && pm_rd16le(a + 4) == 0xBEEF && a[6] == 7);
  CHECK(pm_frame_sender(a, PM_ACK_LEN) == 0x1234);
  a[6] = 8; CHECK(!pm_ack_valid(a, PM_ACK_LEN));
  CHECK(!pm_tag_valid(a, PM_ACK_LEN) && !pm_data_valid(a, PM_ACK_LEN));

  // Tree beacon
  uint8_t bc[16]; pm_beacon_t pb;
  CHECK(pm_beacon_build(bc, 0x1111, 0x9999, 1, 1760000000UL) == PM_BEACON_LEN);
  CHECK(pm_beacon_parse(bc, PM_BEACON_LEN, &pb));
  CHECK(pb.sender == 0x1111 && pb.root == 0x9999 && pb.hops == 1 && pb.clock == 1760000000UL);
  CHECK(pm_frame_sender(bc, PM_BEACON_LEN) == 0x1111);
  CHECK(!pm_beacon_parse(bc, PM_BEACON_LEN - 1, &pb));
  bc[8] ^= 1; CHECK(!pm_beacon_parse(bc, PM_BEACON_LEN, &pb)); bc[8] ^= 1;
  CHECK(!pm_data_valid(bc, PM_BEACON_LEN) && !pm_ack_valid(bc, PM_BEACON_LEN) && !pm_tag_valid(bc, PM_BEACON_LEN));
  CHECK(pm_frame_sender(b, 24) == PM_ID_NONE);   // tag beacons are never ignored

  // Parent selection: self A = 0xAAAA, gateway G = 0x9999, relay B = 0xBBBB
  pm_parent_t p; memset(&p, 0, sizeof(p));
  pm_beacon_t g0 = { 0x9999, 0x9999, 0, 100 }, b1 = { 0xBBBB, 0x9999, 1, 100 };
  CHECK(pm_parent_consider(&p, 0xAAAA, &b1, -50, 1000) && p.id == 0xBBBB && p.hops == 1);  // first heard
  CHECK(pm_parent_consider(&p, 0xAAAA, &g0, -100, 2000) && p.id == 0x9999 && p.hops == 0); // fewer hops wins
  pm_beacon_t b1n = { 0xBBBB, 0x9999, 1, 160 };
  CHECK(!pm_parent_consider(&p, 0xAAAA, &b1n, -40, 3000) && p.id == 0x9999);              // more hops: no
  pm_beacon_t self = { 0xAAAA, 0x9999, 0, 160 };
  CHECK(!pm_parent_consider(&p, 0xAAAA, &self, -10, 3000));                               // own echo
  CHECK(pm_parent_alive(&p, 2000 + PM_PARENT_TIMEOUT_MS - 1));
  CHECK(!pm_parent_alive(&p, 2000 + PM_PARENT_TIMEOUT_MS));                               // gateway gone
  // loop guard: while G is alive (clock 100), B echoes an OLDER wave (clock 40) -> rejected
  pm_beacon_t stale = { 0xBBBB, 0x9999, 0, 40 };
  CHECK(!pm_parent_consider(&p, 0xAAAA, &stale, -40, 5000) && p.id == 0x9999);
  // same-hop switch needs > 3 dB
  pm_beacon_t g2a = { 0x7777, 0x9999, 0, 100 };
  CHECK(!pm_parent_consider(&p, 0xAAAA, &g2a, -98, 5000) && p.id == 0x9999);   // only +2 dB
  CHECK(pm_parent_consider(&p, 0xAAAA, &g2a, -90, 5000) && p.id == 0x7777);    // +10 dB
  // current parent refreshed even when its clock goes back (root rebooted)
  pm_beacon_t g2r = { 0x7777, 0x9999, 0, 5 };
  CHECK(pm_parent_consider(&p, 0xAAAA, &g2r, -90, 6000) && p.clock == 5);
  // hop limit
  pm_beacon_t far = { 0xCCCC, 0x9999, PM_MAX_HOPS, 999 };
  memset(&p, 0, sizeof(p));
  CHECK(!pm_parent_consider(&p, 0xAAAA, &far, -30, 7000) && p.id == PM_ID_NONE);
  // a beacon whose root is me is never a parent
  pm_beacon_t mine = { 0xBBBB, 0xAAAA, 1, 50 };
  CHECK(!pm_parent_consider(&p, 0xAAAA, &mine, -30, 7000));

  // Dedup: window, seq distinct, id distinct, ring eviction
  static pm_dedup_t d; memset(&d, 0, sizeof(d));
  CHECK(!pm_dedup_seen(&d, 0x34D6, 5, 1000, 600000));
  CHECK(pm_dedup_seen(&d, 0x34D6, 5, 2000, 600000));
  CHECK(!pm_dedup_seen(&d, 0x34D6, 6, 2000, 600000));
  CHECK(!pm_dedup_seen(&d, 0x0AEA, 5, 2000, 600000));
  CHECK(!pm_dedup_seen(&d, 0x34D6, 5, 1000 + 600000, 600000));   // window expired -> new again
  CHECK(!pm_dedup_seen(&d, 0x0000, 0, 5000, 600000));             // id 0 seq 0 is not "empty"
  CHECK(pm_dedup_seen(&d, 0x0000, 0, 5001, 600000));
  for (int i = 0; i < PM_DEDUP_N; i++) pm_dedup_seen(&d, 0x2222, (uint8_t)i, 6000, 600000);
  CHECK(!pm_dedup_seen(&d, 0x34D6, 6, 6001, 600000));             // evicted after 64 newer keys

  printf(fails ? "%d FAILED\n" : "all proto tests passed\n", fails);
  return fails != 0;
}

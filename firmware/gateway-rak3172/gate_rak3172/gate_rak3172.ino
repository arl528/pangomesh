// PangoMesh gateway radio, step 2 (RAK3172 / RAK3272S on the Raspberry Pi UART).
// Arduino IDE + RAKwireless RUI3 STM32 boards 4.3.0, board "WisDuo RAK3172 Evaluation Board".
//
// Root of the mesh tree:
// - sends the tree beacon 0xB3 every PM_BEACON_PERIOD_MS (every 10 s during the first hour after boot, for
//   relay siting) with hops 0 and the
//   clock (UTC once the Pi sent TIME, else uptime);
// - ACKs DATA frames addressed to it (0xB2) and unpacks their tag beacons;
// - also hears tags directly;
// - de-duplicates by (tag id, seq) and keeps every new beacon in a RAM ring of
//   REC_N records, so the Pi can sleep and collect them later (DUMP / CLR).
//
// UART2 (PA2 TX / PA3 RX) 115200 = "Serial": to the Pi (or a USB adapter on the bench).
// Lines:
//   PM,TAG,<idx>,<tag>,<seq>,<lat>,<lon>,<alt_dm>,<vbat_cV>,<via>,<rssi>,<snr>,<age_s>,<new|dup>,<hops>
//       idx = record index (monotonic; "-" for duplicates, which are not stored)
//       via = GATE (heard directly) or the last-hop relay id; rssi/snr at the first receiver;
//       age_s = seconds since the first receiver heard it (at print time); hops = 0 when direct
//   PM,LINK,<src>,<fseq>,<n>,<rssi>,<snr>,<src_vbat_cV>,<new|dup>,<hops>
//   PM,DUMPEND,<count>,<last idx>   PM,BCN,sent,...   PM,ST,...
//   PM,RELAY,<id>,<hops>,<rssi>,<age_s>,<beacons>,<data frames>  ...  PM,RLEND,<n>   (answer to RL)
//       relays heard since boot: from their rebroadcast of our 0xB3 beacon (hops = theirs, 1 = direct)
//       and from DATA frames addressed to us (hops 1); age_s = seconds since last heard
// Commands: ST | DUMP | CLR,<idx> (forget records up to idx) | DIRECT,0/1 | LIVE,0/1 | RATE,<min> |
//           TIME,<unix s> | PWR,<dBm> | RL
//
// Pi power (the Pi has no RTC and is off between cycles, so the RAK wakes it):
//   PI_EN = PA4 (RAK3272S header J5 pin 4, "SPI_CS"; SPI unused) drives IN of the relay module
//   that switches the 5 V buck feeding the Pi and the 9704. (PA8 is NOT on the VerC header.)
//   Every WAKE_PERIOD (default 60 min), or when the record ring is > 75 % full, PI_EN goes
//   HIGH. The Pi collects (DUMP / CLR), sends its Iridium message, then sends BYE: PI_EN goes
//   LOW 20 s later (time for the Pi to halt). Hard timeout: LOW 5 min after a scheduled wake.
//   PI_EN is HIGH at boot, with the same 5 min timeout (PION = on without timeout, for the bench).
//   Commands: BYE | PION (force on, no timeout) | PIOFF | AUTO,0/1 | PERIOD,<min>
//   Lines: PM,PI,ON,<reason> / PM,PI,OFF,<reason> / PM,PI,BYE
#include "pm_proto.h"
#include <stdarg.h>

// RUI3 internal: what AT+BOOT calls. Serial runs in RAK_CUSTOM_MODE (no RUI3 AT parser, no
// +EVT lines), so this sketch answers "AT" and "AT+BOOT" itself and the RAK ymodem uploader
// (uploader_ymodem.py, also run from the Pi) can still reflash it.
extern "C" void udrv_enter_dfu(void);

#define TX_POWER_DBM   14          // bench default
#define REC_N          120         // RAM ring of beacon records (~36 B each); RUI3 leaves little RAM
#define ACK_DELAY_MS   100         // let the relay switch from TX back to RX
#define RXQ_N          3
#define ACKQ_N         4

#define PI_EN_PIN      PA4         // J5 pin 4: relay module IN (HIGH = Pi + 9704 powered)
#define PI_BYE_GRACE_MS   20000UL  // BYE -> power off delay (Pi halts meanwhile)
#define PI_TIMEOUT_MS     300000UL // scheduled wake without BYE -> off anyway
#define PI_PERIOD_MIN_DEF 60
#define TAG_RATE_MIN_DEF  10       // store at most one record per tag every N minutes (RATE,<min>)
#define TAG_SLOTS         32
#define UART_QUIET_MS     6000UL   // after switching the Pi on: ignore its UART and send nothing (Pi boot noise)
#define PI_MIN_OFF_MS     60000UL  // after an OFF, the next wake is at least this far away (else one full period)
#define RELAY_SLOTS       8        // relays remembered (RL); a 9th replaces the one heard longest ago
#define RELAY_RECENT_MS   300000UL // ST relays= counts relays heard in the last 5 min
#define BEACON_FAST_MS    10000UL  // installation: tree beacon every 10 s (+0..1 s) during the first hour after boot,
#define BEACON_FAST_FOR_MS 3600000UL //   so a relay carried away from the gateway shows its link within ~25 s
                                   //   (relay LED); then every PM_BEACON_PERIOD_MS (60 s +0..2 s) as before

typedef struct {
  uint8_t raw[PM_TAG_LEN]; int8_t rssi; int8_t snr; uint8_t hops; uint16_t via; uint32_t heardMs;
} rec_t;

static rec_t    recs[REC_N];
static uint32_t firstIdx = 1, nextIdx = 1;    // records firstIdx .. nextIdx-1 are held
static uint32_t overwritten = 0;

static pm_dedup_t tagSeen, frameSeen;
static uint16_t gateId;
static int8_t   txPower = TX_POWER_DBM;
static bool     direct = true, live = true;
static uint32_t utcBase = 0, utcSetMs = 0;
static uint32_t nDirect = 0, nRelayed = 0, nFrames = 0, nAcks = 0, nBeacons = 0, nBusy = 0;

// ---- RX hand-off from the RUI3 callback ----
typedef struct { uint8_t buf[255]; uint8_t len; int16_t rssi; int8_t snr; } rxslot_t;
static rxslot_t rxq[RXQ_N];
static volatile uint8_t rxHead = 0, rxTail = 0;

static void recv_cb(rui_lora_p2p_recv_t d)
{
  if (d.Status != LORA_P2P_RXDONE || d.BufferSize == 0) return;
  uint8_t next = (rxHead + 1) % RXQ_N;
  if (next == rxTail) return;                 // full: drop
  rxslot_t *s = &rxq[rxHead];
  memcpy(s->buf, d.Buffer, d.BufferSize);
  s->len = d.BufferSize; s->rssi = d.Rssi; s->snr = d.Snr;
  rxHead = next;
}

// ---- TX: RUI3 sends asynchronously, one frame at a time ----
static volatile bool txBusy = false;
static uint32_t txStartMs = 0;
static void send_cb(void) { txBusy = false; api.lora.precv(65534); }

typedef struct { bool used; uint16_t dst; uint8_t fseq; uint32_t dueMs; } ackjob_t;
static ackjob_t ackq[ACKQ_N];
static uint32_t nextBeaconAt = 0;

// ---- UART quiet window (2026-11-18): while the Pi powers up, its UART lines carry stray
// signals for 1-2 s; with both TX and RX connected the gateway then lost the Pi. For UART_QUIET_MS after
// the Pi is switched on (off -> on only), every received byte is dropped and nothing is printed.
static uint32_t uartQuietUntil = 0;
static bool uartQuiet() { return (int32_t)(millis() - uartQuietUntil) < 0; }
static void outf(const char *fmt, ...)
{
  if (uartQuiet()) return;
  char b[400];
  va_list ap; va_start(ap, fmt); vsnprintf(b, sizeof(b), fmt, ap); va_end(ap);
  Serial.print(b);
}
static void outln(const char *t) { if (!uartQuiet()) Serial.println(t); }

// ---- Pi power scheduler ----
static bool     piOn = false, piTimeout = false, piAuto = true;
static uint32_t piOnAtMs = 0, piByeAtMs = 0, piNextWakeAt = 0, piOffAtMs = 0;
static uint32_t piPeriodMs = PI_PERIOD_MIN_DEF * 60000UL;

static void piSet(bool on, const char *why, bool timeout = false)
{
  if (on && !piOn) uartQuietUntil = millis() + UART_QUIET_MS;
  digitalWrite(PI_EN_PIN, on ? HIGH : LOW);
  piOn = on; piTimeout = timeout; piByeAtMs = 0;
  uint32_t now = millis();
  if (on) { piOnAtMs = now; piNextWakeAt = now + piPeriodMs; }
  // 2026-11-17 fix: if the Pi stayed on longer than the period (bench, slow Iridium, timeout), the next
  // wake was already in the past and the Pi was switched straight back on (relay coil on all night).
  // The next wake is never sooner than one full period after switching off.
  else {
    piOffAtMs = now;
    if ((int32_t)(piNextWakeAt - now) < (int32_t)PI_MIN_OFF_MS) piNextWakeAt = now + piPeriodMs;
  }
  outf("PM,PI,%s,%s\r\n", on ? "ON" : "OFF", why);
}

static void piService()
{
  uint32_t now = millis();
  if (piOn) {
    if (piByeAtMs && now - piByeAtMs >= PI_BYE_GRACE_MS) piSet(false, "bye");
    else if (piTimeout && now - piOnAtMs >= PI_TIMEOUT_MS) piSet(false, "timeout");
  } else if (piAuto) {
    if ((int32_t)(now - piNextWakeAt) >= 0) piSet(true, "period", true);
    // 2026-11-18 review: a full buffer whose CLR never comes must not re-wake the Pi right after a timeout
    else if ((nextIdx - firstIdx) * 4 > (uint32_t)REC_N * 3 && now - piOffAtMs >= PI_MIN_OFF_MS)
      piSet(true, "buffer", true);
  }
}

static bool radioSend(uint8_t *f, uint8_t len)
{
  api.lora.precv(0);                          // leave RX before TX
  if (!api.lora.psend(len, f)) { api.lora.precv(65534); nBusy++; return false; }
  txBusy = true; txStartMs = millis();
  return true;
}

static uint32_t clockNow()
{
  if (utcBase) return utcBase + (millis() - utcSetMs) / 1000UL;
  return millis() / 1000UL;
}

// ---- relays heard (2026-11-19: installation check + health in every uplink) ----
static struct { uint16_t id; uint8_t hops; int8_t rssi; uint32_t lastMs; uint16_t nBcn, nData; } relaySlot[RELAY_SLOTS];
static void relaySeen(uint16_t id, uint8_t hops, int rssi, bool data)
{
  if (id == PM_ID_NONE || id == gateId) return;
  uint32_t now = millis();
  int k = -1, freeI = -1, oldI = 0;
  for (int i = 0; i < RELAY_SLOTS; i++) {
    if (relaySlot[i].id == id) { k = i; break; }
    if (relaySlot[i].id == PM_ID_NONE && freeI < 0) freeI = i;
    if (now - relaySlot[i].lastMs > now - relaySlot[oldI].lastMs) oldI = i;   // longest unheard (wrap-safe)
  }
  if (k < 0) {
    k = freeI >= 0 ? freeI : oldI;
    relaySlot[k].id = id; relaySlot[k].nBcn = 0; relaySlot[k].nData = 0;
  }
  relaySlot[k].hops = hops;
  relaySlot[k].rssi = rssi < -128 ? -128 : (rssi > 127 ? 127 : (int8_t)rssi);
  relaySlot[k].lastMs = now;
  if (data) { if (relaySlot[k].nData < 0xFFFF) relaySlot[k].nData++; }
  else if (relaySlot[k].nBcn < 0xFFFF) relaySlot[k].nBcn++;
}

static uint32_t relaysRecent()
{
  uint32_t n = 0, now = millis();
  for (int i = 0; i < RELAY_SLOTS; i++)
    if (relaySlot[i].id != PM_ID_NONE && now - relaySlot[i].lastMs < RELAY_RECENT_MS) n++;
  return n;
}

static void relayList()
{
  uint32_t n = 0, now = millis();
  for (int i = 0; i < RELAY_SLOTS; i++) {
    if (relaySlot[i].id == PM_ID_NONE) continue;
    outf("PM,RELAY,%04X,%u,%d,%lu,%u,%u\r\n", relaySlot[i].id, relaySlot[i].hops, relaySlot[i].rssi,
         (unsigned long)((now - relaySlot[i].lastMs) / 1000UL), relaySlot[i].nBcn, relaySlot[i].nData);
    n++;
  }
  outf("PM,RLEND,%lu\r\n", (unsigned long)n);
}

// ---- records ----
// 2026-11-18: one record per tag every TAG_RATE minutes, so many tags beaconing every ~60 s do not
// fill the ring. Beacons in between are counted (rateSkipped) and dropped; the tags keep their own history.
static struct { uint16_t id; uint32_t lastMs; } tagSlot[TAG_SLOTS];
static uint32_t tagRateMs = TAG_RATE_MIN_DEF * 60000UL, rateSkipped = 0;
static bool tagRateAllows(uint16_t id, uint32_t heardMs)
{
  int freeI = -1, oldI = 0;
  for (int i = 0; i < TAG_SLOTS; i++) {
    if (tagSlot[i].id == id && id != 0) {
      if (heardMs - tagSlot[i].lastMs < tagRateMs) return false;
      tagSlot[i].lastMs = heardMs;
      return true;
    }
    if (tagSlot[i].id == 0 && freeI < 0) freeI = i;
    if ((int32_t)(tagSlot[i].lastMs - tagSlot[oldI].lastMs) < 0) oldI = i;
  }
  int k = freeI >= 0 ? freeI : oldI;        // new tag: take a free slot, else the least recently stored one
  tagSlot[k].id = id; tagSlot[k].lastMs = heardMs;
  return true;
}

static void printRec(uint32_t idx, const rec_t *r, bool isNew)
{
  pm_tag_t t; pm_tag_decode(r->raw, &t);
  char via[5], idxs[12];
  if (r->via == PM_ID_NONE) strcpy(via, "GATE"); else snprintf(via, sizeof(via), "%04X", r->via);
  if (isNew) snprintf(idxs, sizeof(idxs), "%lu", (unsigned long)idx); else strcpy(idxs, "-");
  uint32_t age = (millis() - r->heardMs) / 1000UL;
  outf("PM,TAG,%s,%04X,%u,%ld,%ld,%d,%u,%s,%d,%d,%lu,%s,%u\r\n", idxs, t.id, t.seq, (long)t.lat,
                (long)t.lon, t.alt, t.vbat, via, r->rssi, r->snr, (unsigned long)age, isNew ? "new" : "dup", r->hops);
}

static void addRecord(const uint8_t *raw, int8_t rssi, int8_t snr, uint8_t hops, uint16_t via, uint32_t heardMs)
{
  rec_t r;
  memcpy(r.raw, raw, PM_TAG_LEN);
  r.rssi = rssi; r.snr = snr; r.hops = hops; r.via = via; r.heardMs = heardMs;
  pm_tag_t t; pm_tag_decode(raw, &t);
  bool isNew = !pm_dedup_seen(&tagSeen, t.id, t.seq, millis(), PM_DEDUP_WINDOW_MS);
  if (isNew && !tagRateAllows(t.id, heardMs)) { rateSkipped++; isNew = false; }
  if (isNew) {
    if (nextIdx - firstIdx == REC_N) { firstIdx++; overwritten++; }
    recs[nextIdx % REC_N] = r;
    nextIdx++;
  }
  if (live) printRec(nextIdx - 1, &r, isNew);
}

// ---- packet handling ----
static void onData(const uint8_t *f, int rssi, int snr)
{
  if (pm_data_dst(f) != gateId) return;       // for another relay
  uint16_t src = pm_data_src(f);
  relaySeen(src, 1, rssi, true);              // addressed to us: src is a direct child
  uint8_t fseq = pm_data_fseq(f), n = pm_data_n(f), hops = pm_data_hops(f);
  uint32_t now = millis();
  bool frameNew = !pm_dedup_seen(&frameSeen, src, fseq, now, PM_DEDUP_WINDOW_MS);
  nFrames++;
  if (live) outf("PM,LINK,%04X,%u,%u,%d,%d,%u,%s,%u\r\n", src, fseq, n, rssi, snr, pm_data_vbat(f),
                          frameNew ? "new" : "dup", hops);
  for (uint8_t i = 0; i < ACKQ_N; i++)        // re-ACK duplicates too: the first ACK was lost
    if (!ackq[i].used) { ackq[i] = { true, src, fseq, now + ACK_DELAY_MS }; break; }
  if (!frameNew) return;
  for (uint8_t i = 0; i < n; i++) {
    const uint8_t *e = pm_data_entry(f, i);
    if (!pm_tag_valid(e, PM_TAG_LEN)) continue;
    nRelayed++;
    addRecord(e, (int8_t)e[24], (int8_t)e[25], hops, src, now - (uint32_t)pm_rd16le(e + 26) * 1000UL);
  }
}

static void handlePacket(const uint8_t *b, uint8_t len, int rssi, int snr)
{
  if (pm_tag_valid(b, len)) {
    if (!direct) return;
    nDirect++;
    addRecord(b, rssi < -128 ? -128 : (int8_t)rssi, (int8_t)snr, 0, PM_ID_NONE, millis());
  } else if (pm_data_valid(b, len)) {
    onData(b, rssi, snr);
  } else {
    pm_beacon_t bc;                           // a relay rebroadcasting our beacon: it is in our tree
    if (pm_beacon_parse(b, len, &bc) && bc.root == gateId && bc.sender != gateId) relaySeen(bc.sender, bc.hops, rssi, false);
  }
  // ACKs from other parents: nothing to do at the root
}

// ---- Pi commands ----
static void dump()
{
  uint32_t count = 0;
  for (uint32_t i = firstIdx; i < nextIdx; i++, count++) printRec(i, &recs[i % REC_N], true);
  outf("PM,DUMPEND,%lu,%lu\r\n", (unsigned long)count, (unsigned long)(nextIdx - 1));
}

static void status()
{
  outf("PM,ST,gateway=%04X,clock=%lu,utc=%d,records=%lu,first=%lu,last=%lu,overwritten=%lu,"
                "direct=%lu,relayed=%lu,frames=%lu,acks=%lu,beacons=%lu,busy=%lu,pwr=%d,pi=%d,auto=%d,period_min=%lu,"
                "next_wake_s=%ld,rate_min=%lu,rate_skipped=%lu,relays=%lu\r\n",
                gateId, (unsigned long)clockNow(), utcBase != 0, (unsigned long)(nextIdx - firstIdx),
                (unsigned long)firstIdx, (unsigned long)(nextIdx - 1), (unsigned long)overwritten,
                (unsigned long)nDirect, (unsigned long)nRelayed, (unsigned long)nFrames, (unsigned long)nAcks,
                (unsigned long)nBeacons, (unsigned long)nBusy, txPower, piOn, piAuto,
                (unsigned long)(piPeriodMs / 60000UL), piOn ? -1L : (long)(int32_t)(piNextWakeAt - millis()) / 1000L,
                (unsigned long)(tagRateMs / 60000UL), (unsigned long)rateSkipped, (unsigned long)relaysRecent());
}

static void handleSerial()
{
  static char line[40]; static uint8_t n = 0;
  if (uartQuiet()) { while (Serial.available()) Serial.read(); n = 0; return; }
  while (Serial.available()) {
    char c = Serial.read();
    if (c != '\r' && c != '\n') { if (n < sizeof(line) - 1) line[n++] = c; continue; }
    line[n] = 0; n = 0;
    if (!line[0]) continue;
    unsigned long v; int p;
    if (!strcasecmp(line, "AT")) Serial.print("OK\r\n");
    else if (!strcasecmp(line, "AT+BOOT")) { Serial.print("OK\r\n"); Serial.flush(); delay(50); udrv_enter_dfu(); }
    else if (!strcmp(line, "ST")) status();
    else if (!strcmp(line, "DUMP")) dump();
    else if (!strcmp(line, "RL")) relayList();
    else if (sscanf(line, "CLR,%lu", &v) == 1) {
      if (v >= nextIdx) v = nextIdx - 1;
      if (v >= firstIdx) firstIdx = v + 1;
      outf("PM,CLR,%lu,left=%lu\r\n", v, (unsigned long)(nextIdx - firstIdx));
    }
    else if (!strcmp(line, "DIRECT,0")) { direct = false; outln("PM,DIRECT,0"); }
    else if (!strcmp(line, "DIRECT,1")) { direct = true;  outln("PM,DIRECT,1"); }
    else if (!strcmp(line, "LIVE,0"))   { live = false;   outln("PM,LIVE,0"); }
    else if (!strcmp(line, "LIVE,1"))   { live = true;    outln("PM,LIVE,1"); }
    else if (sscanf(line, "TIME,%lu", &v) == 1 && v > 1000000000UL) {
      utcBase = v; utcSetMs = millis();
      outf("PM,TIME,%lu\r\n", v);
    }
    else if (sscanf(line, "PWR,%d", &p) == 1 && p >= 2 && p <= 22) {
      txPower = p; api.lora.precv(0); api.lora.ptp.set(txPower); api.lora.precv(65534);
      outf("PM,PWR,%d\r\n", txPower);
    }
    else if (!strcmp(line, "BYE")) {
      if (piOn) { piByeAtMs = millis(); if (!piByeAtMs) piByeAtMs = 1; }
      outf("PM,PI,BYE,off_in=%lu\r\n", (unsigned long)(PI_BYE_GRACE_MS / 1000));
    }
    else if (!strcmp(line, "PION"))  piSet(true, "forced", false);
    else if (!strcmp(line, "PIOFF")) piSet(false, "forced", false);
    else if (!strcmp(line, "AUTO,0")) { piAuto = false; outln("PM,AUTO,0"); }
    else if (!strcmp(line, "AUTO,1")) { piAuto = true;  outln("PM,AUTO,1"); }
    else if (sscanf(line, "RATE,%lu", &v) == 1 && v <= 1440) {
      tagRateMs = v * 60000UL;                // 0 = store every beacon (old behaviour)
      outf("PM,RATE,%lu\r\n", v);
    }
    else if (sscanf(line, "PERIOD,%lu", &v) == 1 && v >= 1 && v <= 1440) {
      piPeriodMs = v * 60000UL;
      piNextWakeAt = millis() + piPeriodMs;
      outf("PM,PERIOD,%lu\r\n", v);
    }
    else outf("PM,?,%s\r\n", line);
  }
}

void setup()
{
  pinMode(PI_EN_PIN, OUTPUT);
  digitalWrite(PI_EN_PIN, HIGH);              // bench Pi powered from boot until the first BYE
  Serial.begin(115200, RAK_CUSTOM_MODE);     // our protocol only: see udrv_enter_dfu above
  delay(1500);
  if (api.lora.nwm.get() != 0) {              // P2P mode needs a reboot once
    outln("PM,BOOT,switching to P2P mode, rebooting");
    api.lora.nwm.set();
    api.system.reboot();
  }
  String chip = api.system.chipId.get();
  gateId = pm_crc16((const uint8_t *)chip.c_str(), chip.length());
  if (gateId == PM_ID_NONE) gateId = 1;
  randomSeed(gateId ^ analogRead(PB3));

  bool ok = api.lora.pfreq.set(PM_FREQ_HZ);
  ok &= api.lora.psf.set(PM_SF);
  ok &= api.lora.pbw.set(0);                  // index 0 = 125 kHz
  ok &= api.lora.pcr.set(PM_CR_DENOM - 5);    // 0 = 4/5
  ok &= api.lora.ppl.set(PM_PREAMBLE);
  ok &= api.lora.ptp.set(txPower);
  ok &= api.lora.syncword.set(PM_SYNC_SX126X);
  ok &= api.lora.iqInver.set(false);
  api.lora.registerPRecvCallback(recv_cb);
  api.lora.registerPSendCallback(send_cb);
  ok &= api.lora.precv(65534);

  outf("PM,BOOT,gateway,%04X,fw=pangomesh-step2,rui=%s,cfg=%s,records=%d\r\n", gateId,
                api.system.firmwareVersion.get().c_str(), ok ? "ok" : "FAIL", REC_N);
  outf("PM,CFG,freq=%lu,sf=%d,bw=%d,cr=%d,pre=%d,pwr=%d,sync=%04X\r\n",
                (unsigned long)api.lora.pfreq.get(), api.lora.psf.get(), api.lora.pbw.get(),
                api.lora.pcr.get(), api.lora.ppl.get(), api.lora.ptp.get(), (unsigned)api.lora.syncword.get());
  nextBeaconAt = millis() + 3000;
  // 2026-11-18 review: the boot power-on also has the 5 min timeout, so a Pi that halts without BYE
  // (UART fault) is not left powered forever. Bench: the Pi sends PION (HOLD file) to stay on.
  piSet(true, "boot", true);
}

void loop()
{
  while (rxTail != rxHead) {
    rxslot_t *s = &rxq[rxTail];
    handlePacket(s->buf, s->len, s->rssi, s->snr);
    rxTail = (rxTail + 1) % RXQ_N;
  }
  handleSerial();
  piService();

  uint32_t now = millis();
  if (txBusy && now - txStartMs > 5000) { txBusy = false; api.lora.precv(65534); }   // lost TX-done
  if (!txBusy) {
    for (uint8_t i = 0; i < ACKQ_N; i++) {
      if (!ackq[i].used || (int32_t)(now - ackq[i].dueMs) < 0) continue;
      uint8_t f[PM_ACK_LEN];
      pm_ack_build(f, gateId, ackq[i].dst, ackq[i].fseq);
      if (radioSend(f, sizeof(f))) { ackq[i].used = false; nAcks++; }
      else ackq[i].dueMs = now + 50;
      break;
    }
  }
  if (!txBusy && (int32_t)(now - nextBeaconAt) >= 0) {
    uint8_t f[PM_BEACON_LEN];
    uint32_t clock = clockNow();
    pm_beacon_build(f, gateId, gateId, 0, clock);
    if (radioSend(f, sizeof(f))) {
      nBeacons++;
      if (live) outf("PM,BCN,sent,root=%04X,clock=%lu\r\n", gateId, (unsigned long)clock);
      static bool fastDone = false;          // latched: no second fast hour when millis() wraps (49.7 days)
      if (now >= BEACON_FAST_FOR_MS) fastDone = true;
      nextBeaconAt = !fastDone ? now + BEACON_FAST_MS + random(0, 1000)
                               : now + PM_BEACON_PERIOD_MS + random(0, 2000);
    } else nextBeaconAt = now + 200;
  }
  delay(2);
}

// PangoMesh relay, step 2 (Nucleo-L476RG + Semtech SX1262 shield).
//
// - Hears GasCap/Heltec Mode A beacons (916 MHz SF10/BW125, sync 0x3444).
// - Joins the tree: picks as parent the node whose 0xB3 beacon has the lowest
//   hop count to the gateway (tie: > 3 dB stronger), rebroadcasts the beacon
//   once per wave with hops + 1, loses the parent after ~3 missed beacons.
// - Sends queued beacons to its parent in DATA frames (0xB1, dst = parent),
//   retried with backoff until ACKed (0xB2). Queue of 32: nothing is lost while
//   the parent is down or missing (unless the queue overflows).
// - Accepts DATA addressed to it from child relays: ACKs, de-duplicates, and
//   forwards the entries (multi-hop).
//
// USB (ST-LINK VCP) 115200. Lines: PM,BOOT / PM,CFG / PM,PARENT / PM,HEARD /
// PM,FWD / PM,TX / PM,ACK / PM,RETRY / PM,DROP / PM,BCN / PM,ST / PM,LED.
// Commands: ST | PWR,<dBm> | PARENT,<hex id> | PARENT,AUTO | IGNORE,<hex id> | IGNORE,NONE | LED,<min>
//   IGNORE drops every frame (beacons, DATA, ACK, tag beacons stay) sent by that
//   node: on a desk, "IGNORE,<gateway id>" on relay A forces A to route via relay B.
//   LED,<min> (0..240) restarts the install LED window for <min> minutes (0 = off now).
//
// Install LED (external, LED_PIN): on 2 s at boot, then for LED_WINDOW_MS (1 h) every 3 s, the signal of
// the last beacon from its parent (the gateway, or the relay it goes through):
//   3 short flashes = good (SNR >= 0 dB), 2 = ok (>= -8 dB), 1 = weak (place it closer),
//   one long flash  = no parent beacon heard lately. Off after the window.
//   Siting: power the gateway first (it beacons every 10 s for its first hour), then walk with the relay
//   and place it where it still shows 2 flashes.
#include <Arduino.h>
#include "pm_nucleo_radio.h"

#define TX_POWER_DBM     14        // bench default
#define QUEUE_N          32
#define BATCH_MS         1500      // wait for more beacons before sending
#define TX_JITTER_MS     3000      // bench 2026-10-15: two relays hearing the same beacon collided at 1500
#define MAX_BACKOFF_MS   30000UL
#define ACK_DELAY_MS     100       // let the child switch from TX back to RX
#define LED_PIN          PC8       // external LED module, active high (morpho CN10 pin 2); LD2/PA5 is SPI SCK
#define LED_WINDOW_MS    (60UL * 60000UL)  // install window after boot: LED shows the link, then stays off
#define LED_SNR_GOOD     0         // dB, last parent beacon: >= this -> 3 flashes (SF10 decodes down to ~-15 dB)
#define LED_SNR_OK       (-8)      // dB: >= this -> 2 flashes; below -> 1 flash (weak: place the relay closer)

typedef struct {
  uint8_t raw[PM_TAG_LEN]; int8_t rssi; int8_t snr; uint8_t hops; uint32_t heardMs;
} entry_t;

static entry_t  q[QUEUE_N];
static uint8_t  qHead = 0, qCount = 0;
static uint32_t dropped = 0;
static pm_dedup_t tagSeen, frameSeen;

static uint16_t myId;
static int8_t   txPower = TX_POWER_DBM;
static uint8_t  fseq = 0;

// Tree
static pm_parent_t parent = {};
static uint16_t forcedParent = PM_ID_NONE, ignoreId = PM_ID_NONE;
static uint16_t lastParentPrinted = PM_ID_NONE;
static uint32_t lastRebroadcastClock = 0, rebroadcastAt = 0;
static bool     rebroadcastPending = false;

// Frame in flight
static uint8_t  frame[256];
static uint16_t frameLen = 0;
static uint8_t  frameN = 0, attempts = 0;
static uint32_t ackDeadline = 0, nextTxAt = 0;
enum { ST_IDLE, ST_WAIT_ACK, ST_BACKOFF };
static uint8_t  state = ST_IDLE;

static uint32_t nHeard = 0, nFwdIn = 0, nSent = 0, nAcked = 0, nCrc = 0;

// Install LED (millis-based, never blocks)
// The pattern runs in a 50 Hz timer interrupt (TIM16, unused by the core/RadioLib here), so blocking radio
// calls in loop() (a DATA frame is ~2 s on air) can never stretch or cut a flash sequence. loop() only
// updates ledBcnMs / ledBcnInterval / ledSnr (32-bit and 8-bit stores: atomic on Cortex-M4).
#define LED_TIMER        TIM16
static volatile bool     ledActive = true, ledOn = false;
static volatile uint32_t ledStart = 0, ledWindow = LED_WINDOW_MS, ledCycleAt = 0;
static volatile uint8_t  ledN = 0;            // flashes this cycle, 0 = nothing heard (one long flash)
static volatile uint32_t ledBcnMs = 0, ledBcnInterval = 60000UL;   // last parent beacon, measured interval
static volatile int8_t   ledSnr = 0;          // SNR of the last parent beacon
static HardwareTimer    *ledTimer = nullptr;

static void ledSet(bool on)
{
  if (on != ledOn) { ledOn = on; digitalWrite(LED_PIN, on ? HIGH : LOW); }
}

// Signal of the link the relay uses (its parent's beacon), not the hop count: 3 / 2 / 1 flashes = good / ok /
// weak, long flash = no parent beacon for 2.5 beacon intervals (gateway beacons every 10 s during its first hour,
// every ~61 s after; the interval is measured so the LED reacts within ~25 s while the gateway is fast).
static void ledNewCycle(uint32_t now)
{
  ledCycleAt = now;
  bool fresh = ledBcnMs != 0 && now - ledBcnMs < ledBcnInterval * 5UL / 2UL + 1000UL;
  ledN = !fresh ? 0 : ledSnr >= LED_SNR_GOOD ? 3 : ledSnr >= LED_SNR_OK ? 2 : 1;
}

static void ledUpdate(uint32_t now)
{
  if (!ledActive) return;
  if (now - ledStart >= ledWindow) { ledActive = false; ledSet(false); return; }
  if ((int32_t)(now - ledCycleAt) < 0) { ledSet(true); return; }   // boot self-test
  uint32_t t = now - ledCycleAt;
  if (t >= 3000) { ledNewCycle(now); t = 0; }
  if (ledN) ledSet(t < ledN * 400UL && t % 400 < 150);           // 150 ms on, 250 ms off
  else ledSet(t < 1000);                                           // 1 s on, 2 s off
}

static uint16_t vbatCv() { return 0; }        // Nucleo on USB: no battery sense yet

static void enqueue(const uint8_t *raw, int8_t rssi, int8_t snr, uint8_t hops, uint32_t heardMs)
{
  if (qCount == QUEUE_N) {                    // full: drop the oldest entry not in flight
    dropped++;
    Serial.printf("PM,DROP,queue full,%lu\r\n", (unsigned long)dropped);
    if (frameN >= qCount) return;
    for (uint8_t i = frameN; i + 1 < qCount; i++)
      q[(qHead + i) % QUEUE_N] = q[(qHead + i + 1) % QUEUE_N];
    qCount--;
  }
  entry_t *e = &q[(qHead + qCount) % QUEUE_N];
  memcpy(e->raw, raw, PM_TAG_LEN);
  e->rssi = rssi; e->snr = snr; e->hops = hops; e->heardMs = heardMs;
  qCount++;
  if (state == ST_IDLE && qCount == 1) nextTxAt = millis() + BATCH_MS + random(0, TX_JITTER_MS);
}

static void buildFrame()
{
  uint32_t now = millis();
  uint8_t maxHops = 0;
  pm_data_header(frame, myId, parent.id, ++fseq, 1, vbatCv());
  frameN = 0;
  while (frameN < qCount && frameN < PM_DATA_MAX_N) {
    entry_t *e = &q[(qHead + frameN) % QUEUE_N];
    uint32_t age = (now - e->heardMs) / 1000UL;
    pm_data_add(frame, e->raw, e->rssi, e->snr, age > 65535 ? 65535 : (uint16_t)age);
    if (e->hops > maxHops) maxHops = e->hops;
    frameN++;
  }
  frame[7] = maxHops + 1;
  frameLen = pm_data_seal(frame);
  attempts = 0;
}

static void sendFrame()
{
  if (pm_data_dst(frame) != parent.id) {      // parent changed since the frame was built
    pm_wr16le(frame + 4, parent.id);
    frameLen = pm_data_seal(frame);
  }
  if (pmChannelBusy()) {                      // someone is on air: try again shortly, not counted as a try
    nextTxAt = millis() + random(300, 1500);
    state = ST_BACKOFF;
    Serial.printf("PM,CAD,busy,%04X,%u\r\n", myId, fseq);
    return;
  }
  int st = pmTransmit(frame, frameLen);
  attempts++; nSent++;
  ackDeadline = millis() + 1500UL;            // transmit() returned after TX: only the ACK is left
  Serial.printf("PM,TX,%04X,%u,n=%u,to=%04X,try=%u,%s\r\n", myId, fseq, frameN, parent.id, attempts,
                st == RADIOLIB_ERR_NONE ? "ok" : "err");
  state = ST_WAIT_ACK;
}

static void onAck(const uint8_t *f)
{
  if (pm_rd16le(f + 4) != myId || state == ST_IDLE || f[6] != fseq) return;
  nAcked++;
  Serial.printf("PM,ACK,%04X,%u,from=%04X,tries=%u\r\n", myId, fseq, pm_rd16le(f + 2), attempts);
  qHead = (qHead + frameN) % QUEUE_N;
  qCount -= frameN;
  frameLen = 0; frameN = 0; state = ST_IDLE;
  if (qCount) nextTxAt = millis() + random(200, TX_JITTER_MS);
}

static void printParent(const char *why)
{
  if (parent.id == lastParentPrinted) return;
  lastParentPrinted = parent.id;
  if (parent.id == PM_ID_NONE) Serial.printf("PM,PARENT,NONE,%s\r\n", why);
  else Serial.printf("PM,PARENT,%04X,hops=%u,root=%04X,rssi=%d,%s\r\n", parent.id, parent.hops, parent.root,
                     parent.rssi, why);
}

static void onBeacon(const pm_beacon_t *b, int rssi, int snr)
{
  if (forcedParent != PM_ID_NONE && b->sender != forcedParent) return;
  uint32_t now = millis();
  if (!pm_parent_consider(&parent, myId, b, (int16_t)rssi, now)) return;
  printParent("beacon");
  if (ledBcnMs != 0) {                        // install LED: signal + beacon interval of the parent
    uint32_t gap = now - ledBcnMs;
    if (gap > 5000UL && gap < 120000UL) ledBcnInterval = gap;   // real waves are >= ~10 s apart
  }
  ledBcnMs = now ? now : 1;
  ledSnr = snr < -128 ? -128 : (snr > 127 ? 127 : (int8_t)snr);
  if (b->clock != lastRebroadcastClock) {     // once per wave
    lastRebroadcastClock = b->clock;
    rebroadcastPending = true;
    rebroadcastAt = now + random(500, 3000);
  }
}

static void onData(const uint8_t *f, uint16_t len, int rssi, int snr)
{
  if (pm_data_dst(f) != myId) return;
  uint16_t src = pm_data_src(f);
  uint8_t n = pm_data_n(f), hops = pm_data_hops(f);
  uint32_t now = millis();
  bool frameNew = !pm_dedup_seen(&frameSeen, src, pm_data_fseq(f), now, PM_DEDUP_WINDOW_MS);
  Serial.printf("PM,FWD,%04X,%u,n=%u,hops=%u,rssi=%d,snr=%d,%s\r\n", src, pm_data_fseq(f), n, hops, rssi, snr,
                frameNew ? "new" : "dup");
  uint8_t ack[PM_ACK_LEN];
  pm_ack_build(ack, myId, src, pm_data_fseq(f));
  delay(ACK_DELAY_MS);
  pmTransmit(ack, sizeof(ack));               // re-ACK duplicates: the first ACK was lost
  if (!frameNew) return;
  for (uint8_t i = 0; i < n; i++) {
    const uint8_t *e = pm_data_entry(f, i);
    if (!pm_tag_valid(e, PM_TAG_LEN)) continue;
    pm_tag_t t; pm_tag_decode(e, &t);
    if (pm_dedup_seen(&tagSeen, t.id, t.seq, now, PM_DEDUP_WINDOW_MS)) continue;
    nFwdIn++;
    enqueue(e, (int8_t)e[24], (int8_t)e[25], hops, now - (uint32_t)pm_rd16le(e + 26) * 1000UL);
  }
  (void)len;
}

static void handlePacket(const uint8_t *b, size_t len, int rssi, int snr)
{
  uint16_t sender = pm_frame_sender(b, len);
  if (ignoreId != PM_ID_NONE && sender == ignoreId) return;

  pm_beacon_t bc;
  if (pm_tag_valid(b, len)) {
    pm_tag_t t; pm_tag_decode(b, &t);
    bool dup = pm_dedup_seen(&tagSeen, t.id, t.seq, millis(), PM_DEDUP_WINDOW_MS);
    Serial.printf("PM,HEARD,%04X,%u,%ld,%ld,%d,%u,%d,%d%s\r\n", t.id, t.seq, (long)t.lat, (long)t.lon, t.alt,
                  t.vbat, rssi, snr, dup ? ",dup" : "");
    if (!dup) { nHeard++; enqueue(b, rssi < -128 ? -128 : (int8_t)rssi, (int8_t)snr, 0, millis()); }
  } else if (pm_beacon_parse(b, len, &bc)) {
    Serial.printf("PM,BCN,from=%04X,root=%04X,hops=%u,clock=%lu,rssi=%d\r\n", bc.sender, bc.root, bc.hops,
                  (unsigned long)bc.clock, rssi);
    onBeacon(&bc, rssi, snr);
  } else if (pm_data_valid(b, len)) {
    onData(b, len, rssi, snr);
  } else if (pm_ack_valid(b, len)) {
    onAck(b);
  }
}

static void status()
{
  bool alive = pm_parent_alive(&parent, millis());
  Serial.printf("PM,ST,relay=%04X,parent=%04X%s,hops=%u,queue=%u,inflight=%u,heard=%lu,fwd_in=%lu,sent=%lu,"
                "acked=%lu,dropped=%lu,crc=%lu,pwr=%d,forced=%04X,ignore=%04X,led=%s\r\n",
                myId, parent.id, alive ? "" : "(lost)", alive ? parent.hops + 1 : 0, qCount, frameN,
                (unsigned long)nHeard, (unsigned long)nFwdIn, (unsigned long)nSent, (unsigned long)nAcked,
                (unsigned long)dropped, (unsigned long)nCrc, txPower, forcedParent, ignoreId,
                ledActive ? "on" : "off");
}

static void handleSerial()
{
  static char line[40]; static uint8_t n = 0;
  while (Serial.available()) {
    char c = Serial.read();
    if (c != '\r' && c != '\n') { if (n < sizeof(line) - 1) line[n++] = c; continue; }
    line[n] = 0; n = 0;
    if (!line[0]) continue;
    unsigned id; int p;
    if (!strcmp(line, "ST")) status();
    else if (sscanf(line, "PWR,%d", &p) == 1 && p >= -9 && p <= 22) {
      txPower = p; pmRadio.setOutputPower(txPower); pmRadio.startReceive();
      Serial.printf("PM,PWR,%d\r\n", txPower);
    } else if (!strcmp(line, "PARENT,AUTO")) {
      forcedParent = PM_ID_NONE; Serial.println("PM,FORCE,AUTO");
    } else if (sscanf(line, "PARENT,%x", &id) == 1) {
      forcedParent = (uint16_t)id;
      if (parent.id != forcedParent) { parent.id = PM_ID_NONE; printParent("forced"); }
      Serial.printf("PM,FORCE,%04X\r\n", forcedParent);
    } else if (!strcmp(line, "IGNORE,NONE")) {
      ignoreId = PM_ID_NONE; Serial.println("PM,IGNORE,NONE");
    } else if (sscanf(line, "IGNORE,%x", &id) == 1) {
      ignoreId = (uint16_t)id;
      if (parent.id == ignoreId) { parent.id = PM_ID_NONE; printParent("ignored"); }
      Serial.printf("PM,IGNORE,%04X\r\n", ignoreId);
    } else if (sscanf(line, "LED,%d", &p) == 1 && p >= 0 && p <= 240) {
      uint32_t now = millis();
      noInterrupts();
      ledStart = now; ledWindow = (uint32_t)p * 60000UL; ledActive = p > 0;
      ledNewCycle(now);
      if (!ledActive) ledSet(false);
      interrupts();
      Serial.printf("PM,LED,%d\r\n", p);
    } else Serial.printf("PM,?,%s\r\n", line);
  }
}

void setup()
{
  pinMode(LED_PIN, OUTPUT);
  ledSet(true);                               // self-test: on for 2 s (stays on if the radio fails to start)
  ledStart = millis(); ledCycleAt = ledStart + 2000;
  Serial.begin(115200);
  delay(500);
  myId = pmUidId();
  randomSeed(myId ^ analogRead(A4) ^ micros());
  fseq = (uint8_t)random(256);                // a rebooted relay must not reuse recent (src, fseq)
  if (pmRadioBegin("relay", myId, txPower) != RADIOLIB_ERR_NONE) { while (true) delay(1000); }  // LED stays on
  printParent("boot");
  ledTimer = new HardwareTimer(LED_TIMER);    // start the LED pattern only once the radio runs
  ledTimer->setOverflow(50, HERTZ_FORMAT);
  ledTimer->attachInterrupt([]() { ledUpdate(millis()); });
  ledTimer->resume();
}

void loop()
{
  uint8_t buf[256]; int rssi, snr; bool crcErr;
  size_t len = pmReceive(buf, sizeof(buf), &rssi, &snr, &crcErr);
  if (len) handlePacket(buf, len, rssi, snr);
  else if (crcErr) nCrc++;
  handleSerial();

  uint32_t now = millis();
  bool alive = pm_parent_alive(&parent, now);
  if (!alive && parent.id != PM_ID_NONE) { parent.id = PM_ID_NONE; printParent("lost"); }

  if (rebroadcastPending && alive && (int32_t)(now - rebroadcastAt) >= 0) {
    rebroadcastPending = false;
    uint8_t f[PM_BEACON_LEN];
    pm_beacon_build(f, myId, parent.root, parent.hops + 1, parent.clock);
    pmTransmit(f, sizeof(f));
    Serial.printf("PM,BCN,sent,hops=%u,clock=%lu\r\n", parent.hops + 1, (unsigned long)parent.clock);
  }

  if (state == ST_WAIT_ACK && (int32_t)(now - ackDeadline) >= 0) {
    // no ACK: back off 2, 4, 8, 16, 30 s (+-50 %), then resend the same frame
    uint32_t b = 2000UL << (attempts > 5 ? 4 : attempts - 1);
    if (b > MAX_BACKOFF_MS) b = MAX_BACKOFF_MS;
    nextTxAt = now + b / 2 + random(0, b);
    state = ST_BACKOFF;
    Serial.printf("PM,RETRY,%04X,%u,after=%lu\r\n", myId, fseq, (unsigned long)(nextTxAt - now));
  } else if (state == ST_BACKOFF && alive && (int32_t)(now - nextTxAt) >= 0) {
    sendFrame();
  } else if (state == ST_IDLE && alive && qCount && (int32_t)(now - nextTxAt) >= 0) {
    buildFrame();
    sendFrame();
  }
}

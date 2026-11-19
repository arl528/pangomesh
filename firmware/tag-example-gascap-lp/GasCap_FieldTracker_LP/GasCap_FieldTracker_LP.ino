/* GasCap_FieldTracker_LP - low-power build of GasCap_FieldTracker
   CMWX1ZZABZ (STM32L082 + SX1276), based on AssetTracker_GasCap_RawLoRa.

   CHANGES vs gascap-repo/device/GasCap_FieldTracker (working tree 2026-11-13):
     1. Radio sleep instead of standby at rest. When a rest RX window
        (RX_WINDOW_MS every RX_PERIOD_MS) times out, the core driver leaves
        the SX1276 in standby with the TCXO powered (LoRaRadio.cpp:128,
        sx1276.c SX1276SetIdle) until the next window, ~1.7 s later. This
        build calls LoRaRadio.sleep() at that point (end of serviceRx(); only
        when not awake, not uploading and the radio is idle). The next window
        restarts the radio from sleep: TCXO 5 ms + oscillator 1 ms, so the
        window opens ~6 ms later than before and still lasts 300 ms (the
        driver starts its RX timeout once the radio is in RX).
        Awake mode, uploads, every TX path and the receive(0) after each
        beacon are unchanged (the library idle mode stays IDLE_STANDBY).
     2. Comments only: header fix/beacon rates corrected (see below),
        LP_FIRMWARE_VERSION printed at boot.
   Radio sleep only; behaviour identical. Expected budget (docs/mesh/
   TAG_POWER_BUDGET.md): ~127 -> ~66 mAh/day (~16 -> ~31 days on 2040 mAh).

   Dual-mode firmware:
     LOG mode   : 36-byte flash record every 2 min (RTC alarm driven, STOP
                  sleep). GNSS fix once per hour at rest, every 2 min while
                  the accelerometer reports motion; records repeat the last fix.
     Mode A TX  : full 24-byte record every 1 min with +/-10 s random jitter
     RX listen  : duty-cycled receiver (300 ms window / 2 s) for drone commands;
                  radio asleep between windows (LP build)
     UPLOAD     : UPLOAD,<id>,<profile>,<max pages> from the drone -> binary
                  packets (0xA8, two flash pages = 14 records with their time,
                  minutes since 2024-01-01 UTC) in the requested radio profile
                  (SF7..SF10; SF5/SF6 requests run at SF7), NAK/RESEND, ACK.
                  Plain UPLOAD,<id> from an older RAK still gets hex B pages.
     Clock      : the RTC is set from GNSS time once a fix resolves it, so
                  records carry real timestamps.
     TX power   : 14 dBm for slow rest beacons, 20 dBm when awake/uploading.

   Radio: 916 MHz, long-range discovery SF10/BW125 and fast upload SF7/BW500,
   CR4/5, preamble 8, CRC, public sync word 0x3444 (same as the RAK4630
   master and the Heltec tracker).

   Mode A packet (24 bytes, big-endian):
     [0]      magic  = 0xA7
     [1..2]   id     = CRC16 of MCU UID (uint16)
     [3]      seq
     [4..7]   lat    int32 deg*1e7
     [8..11]  lon    int32 deg*1e7
     [12..13] alt    int16 dm (decimeters)
     [14..15] press  uint16 Pa/2  (compPress/512)
     [16..17] temp   int16  deg*100
     [18..19] hum    uint16 %RH*100
     [20..21] vbat   uint16 centivolt
     [22..23] crc16  of bytes [0..21]

   Drone command protocol (ASCII, on the same LoRa channel):
     "WAKE,<id>" / "WAKE,*" -> 20 dBm homing beacons every 3 +/- 1 s, held
                               10 min after the last master command
     "PING,<id>"            -> device replies "HERE,<id>" after random backoff
     "UPLOAD,<id>"          -> "FAST,<id>,<page>,<rec>", switch to SF7/BW500 and
                               stream flash pages "B,<id>,<page>,<rec>,<hex>,..."
                               (7 records of 12 B per page), then "END,..."
     "RESEND,<id>,<page>,<rec>" -> re-send that page (master's NAK after END)
     "ACK,<id>,<page>,<rec>"    -> persist the upload pointer, "ACKED,...", back to SF10
     "STATUS,<id>" -> "ST,...";  "SIM,<n>" -> fill n synthetic records (testing)
   The drone stores the uploaded records on the Pixhawk SD card.

   Public domain.
*/
#include <STM32L0.h>
#include "LoRaRadio.h"
#include "TimerMillis.h"
#include "GNSS.h"
#include <RTC.h>
#include "LIS2DW12.h"
#include "BME280.h"
#include "SPIFlash.h"
#include "I2Cdev.h"

#define I2C_BUS Wire
I2Cdev i2c_0(&I2C_BUS);

#define LP_FIRMWARE_VERSION "LP-1 2026-11-13 (radio sleep between rest RX windows)"

bool SerialDebug = true;

// ---------------- Radio settings (must match RAK3172 master) ----------------
static const unsigned long RF_FREQUENCY = 916000000UL;
static const int         TX_POWER_REST  = 14;   // dBm: slow rest beacons
static const int         TX_POWER_MAX   = 20;   // dBm (PA_BOOST max): awake beacons, uploads
static const unsigned    PREAMBLE_LEN   = 8;
static const uint8_t     GASCAP_MAGIC   = 0xA7;

// Radio modes shared with the RAK master (gascap_master.cpp MODES[]):
// 0 = long-range detection, 1..7 = upload profiles, fastest first. The
// SX1276 library has no SF5/SF6, so 1 and 2 are served at SF7/BW500.
struct RadioMode { LoRaRadioClass::SpreadingFactor sf; LoRaRadioClass::Bandwidth bw; };
static const RadioMode MODES[8] = {
  {LoRaRadioClass::SF_10, LoRaRadioClass::BW_125},   // detection
  {LoRaRadioClass::SF_7,  LoRaRadioClass::BW_500},   // (SF5 requested)
  {LoRaRadioClass::SF_7,  LoRaRadioClass::BW_500},   // (SF6 requested)
  {LoRaRadioClass::SF_7,  LoRaRadioClass::BW_500},
  {LoRaRadioClass::SF_8,  LoRaRadioClass::BW_500},
  {LoRaRadioClass::SF_9,  LoRaRadioClass::BW_500},
  {LoRaRadioClass::SF_10, LoRaRadioClass::BW_250},
  {LoRaRadioClass::SF_10, LoRaRadioClass::BW_125},
};
static const uint8_t PROFILE_FASTEST_HERE = 3;     // SF7/BW500
static uint8_t radioMode = 0;
static const uint32_t FAST_PROFILE_HOLD_MS = 30000UL; // no upload TX for 30 s -> long range
static uint32_t fastProfileUntilMs = 0;

static void setRadioMode(uint8_t m)
{
  radioMode = m;
  fastProfileUntilMs = m ? millis() + FAST_PROFILE_HOLD_MS : 0;
  LoRaRadio.setBandwidth(MODES[m].bw);
  LoRaRadio.setSpreadingFactor(MODES[m].sf);
  if (m) LoRaRadio.setTxPower(TX_POWER_MAX);   // detection mode power is set by WAKE/rest
  // PHY changes leave RX; always re-arm the receiver.
  LoRaRadio.receive(0);
}

// ---------------- Timing ----------------
static const uint32_t TX_PERIOD_MS    = 60000UL;  // 1 min
static const uint32_t TX_JITTER_MS    = 10000UL;  // +/-10 s (scaled to 1-min period)
// WAKE mode (drone in approach): fast homing beacons every 3 +/- 1 s. Reverts to the
// slow deployment schedule after WAKE_HOLD_MS without a master command.
static const uint32_t WAKE_PERIOD_MS  = 3000UL;   // awake beacons 3 s +/- 1 s: several tags share SF10 (0.37 s per beacon)
static const uint32_t WAKE_JITTER_MS  = 1000UL;
static const uint32_t WAKE_HOLD_MS    = 600000UL;  // 10 min of master silence
static const uint32_t LOG_PERIOD_MS   = 120000UL; // flash record every 2 min
static const uint32_t RX_WINDOW_MS    = 300;      // 15% slow-mode RX duty
static const uint32_t RX_PERIOD_MS    = 2000UL;   // RX duty cycle period
static const uint32_t HERE_BACKOFF_MS = 3000UL;   // max random backoff for HERE

// ---------------- Mode A packet ----------------
typedef struct __attribute__((packed)) {
  uint8_t  magic;
  uint16_t id;     // CRC16 of UID
  uint8_t  seq;
  int32_t  lat;    // deg*1e7
  int32_t  lon;    // deg*1e7
  int16_t  alt;    // dm
  uint16_t press;  // Pa/2
  int16_t  temp;   // deg*100
  uint16_t hum;    // %RH*100
  uint16_t vbat;   // centivolt
  uint16_t crc;
} gascap_pkt_t;

static gascap_pkt_t pkt;
static uint8_t      seq = 0;
static uint16_t     myId = 0;

// ---------------- RX / command state ----------------
static volatile bool rxFlag = false;
static uint8_t  rxBuf[255];
static int      rxLen = 0;
static int      rxRssi = 0, rxSnr = 0;

// UPLOAD state machine
enum UploadState { UPLOAD_IDLE, UPLOAD_DUMPING };
static UploadState uploadState = UPLOAD_IDLE;

// WAKE mode: true while fast homing beacons are active (drone approached).
static bool     awakeMode = false;
static uint32_t awakeUntilMs = 0;
static uint16_t uploadPage = 0;   // current flash page
static uint16_t uploadEndPage = 0; // END at this page (chunk limit from the RAK)
static bool     uploadBinary = false; // extended UPLOAD: binary packets with time
static uint8_t  uploadRec  = 0;   // current record within page (0..6)
static uint32_t lastUploadTx = 0;
static bool     uploadEndPending = false;
static uint32_t endFirstMs = 0; // first END in the current upload only
static const uint32_t UPLOAD_PKT_GAP_MS = 10; // radio turnaround only; master is RX-continuous during blast

// Upload pointer: everything before this page has been ACKed by the master.
// Persisted in the last flash page (0x7FFF) so it survives reboot/power loss.
#define META_PAGE 0x7FFF
static uint16_t uploadedUpToPage = 0;  // next page the master does NOT have
static uint16_t uploadedUpToRec  = 0;  // next record within that page (0..7)

// SIM mode: synthetic data fill for upload testing
static bool simBusy = false;           // SIM write in progress
static uint16_t simRemaining = 0;      // records left to write
static uint32_t simLastMs = 0;

static float recIdx2Offset(uint16_t i);
static void serviceSim();

// Mode A TX scheduling (RTC-driven in deployment)
static uint32_t nextTxMs = 0;     // millis() target for next Mode A TX
static bool txPending = false;

// HERE reply scheduling
static uint32_t hereAtMs = 0;
static bool herePending = false;

TimerMillis LoRaTimer;
TimerMillis NoMotionActivityTimer;
TimerMillis InMotionActivityTimer;
TimerMillis DataLoggerTimer;

#define myLed 10
#define VBAT_en 2
#define USER_BTN 2
#define VBAT_sense A1

float VDDA, VBAT, VBUS, STM32L0Temp;
uint32_t UID[3] = {0, 0, 0};
char buffer[32];

#define LIS2DW12_intPin1 3
#define LIS2DW12_intPin2 A4

LPMODE lpMode = LIS2DW12_LP_MODE_1;
MODE mode = LIS2DW12_MODE_LOW_POWER;
ODR odr = LIS2DW12_ODR_12_5_1_6HZ;
FS fs = LIS2DW12_FS_2G;
BW_FILT bw = LIS2DW12_BW_FILT_ODR2;
FIFOMODE fifoMode = BYPASS;
bool lowNoise = false;

float aRes = 0;
int16_t accelCount[3];
int16_t tempCount;
uint8_t rawTempCount;
float temperature;
float ax, ay, az;
float offset[3];
float stress[3];
uint8_t status = 0, wakeSource = 0, FIFOstatus = 0, numFIFOSamples = 0;

bool LIS2DW12_wake_flag = false;
bool LIS2DW12_sleep_flag = false;
bool InMotion = false;

LIS2DW12 LIS2DW12(&i2c_0);

uint8_t Posr = P_OSR_01, Hosr = H_OSR_01, Tosr = T_OSR_01, Mode = Sleep, IIRFilter = full, SBy = t_1000ms;

int32_t rawPress, rawTemp, rawHumidity, compTemp;
uint32_t compHumidity, compPress;
float temperature_C, temperature_F, pressure, humidity, altitude;

BME280 BME280(&i2c_0);

#define GNSS_en 5
#define pps 4
#define GNSS_backup A0

GNSSLocation myLocation;
GNSSSatellites mySatellites;

volatile bool isTracking = false;

uint8_t Hour = 12, Minute = 0, Second = 0, Millisec, Year = 1, Month = 1, Day = 1;
uint8_t hours = 12, minutes = 0, seconds = 0, year = 1, month = 1, day = 1;
uint32_t subSeconds, milliseconds;
bool ppsFlag = false, firstSync = false, alarmFlag = true;
uint16_t count = 0, fixType = 0, fixQuality;
int32_t latOut, longOut;
float Lat, Long, Alt, EPE;

static const char *fixTypeString[] = {"NONE", "TIME", "2D", "3D"};

// SPI Flash
#define csPin 25
uint8_t flash_id[3] = {0, 0, 0};
uint16_t page_number = 0;
uint8_t sector_number = 0;
uint8_t flashPage[256];
uint8_t uploadFlashPage[256]; // never overwrite a partially filled log page while uploading
uint8_t uploadFlashPage2[256]; // second page of a binary packet
static bool     rtcSynced = false;
static uint32_t rtcSyncMs = 0;
volatile bool logData = false;
SPIFlash SPIFlash(csPin);

// ---------------- CRC16 (CCITT 0x1021) ----------------
static uint16_t crc16(const uint8_t *data, size_t len)
{
  uint16_t crc = 0xFFFF;
  for (size_t i = 0; i < len; i++) {
    crc ^= (uint16_t)data[i] << 8;
    for (uint8_t b = 0; b < 8; b++)
      crc = (crc & 0x8000) ? (crc << 1) ^ 0x1021 : (crc << 1);
  }
  return crc;
}

static uint16_t computeDeviceId()
{
  uint8_t uidBytes[12];
  memcpy(uidBytes, UID, 12);
  return crc16(uidBytes, 12);
}

// Mode A transmits the packed uint16 in MCU byte order. Use those same
// two on-air bytes for ASCII command IDs (EA0A in memory -> "0AEA").
static uint16_t radioId()
{
  return (uint16_t)((myId << 8) | (myId >> 8));
}

// ---------------- Upload pointer persistence (last flash page) ----------------
// Meta page layout: [0..1] uploadedUpToPage, [2] uploadedUpToRec, [3..4] crc16
static void loadUploadPointer()
{
  SPIFlash.powerUp();
  SPIFlash.flash_read_pages(flashPage, META_PAGE, 1);
  SPIFlash.powerDown();

  uint16_t page = (flashPage[0] << 8) | flashPage[1];
  uint16_t crc = (flashPage[3] << 8) | flashPage[4];
  uint16_t calc = crc16(flashPage, 3);

  if (calc == crc && page < META_PAGE) {
    uploadedUpToPage = page;
    uploadedUpToRec = flashPage[2];
    if (uploadedUpToRec > 7) uploadedUpToRec = 7;
  } else {
    if (SerialDebug && (flashPage[0] != 0xFF || flashPage[1] != 0xFF))
      Serial.println("[init] upload pointer CRC invalid, reset to 0/0");
    uploadedUpToPage = 0;
    uploadedUpToRec = 0;
  }
}

// Legacy record pages have no header. Recover the contiguous written prefix
// after reflash/reboot by finding the first fully erased page (0xFF).
static bool isErasedPage(uint16_t page)
{
  SPIFlash.flash_read_pages(flashPage, page, 1);
  for (size_t i = 0; i < sizeof(flashPage); i++)
    if (flashPage[i] != 0xFF) return false;
  return true;
}

static void recoverLogPage()
{
  uint16_t low = 0, high = META_PAGE - 15; // reserve the meta page's entire 16-page erase sector
  SPIFlash.powerUp();
  while (low < high)
  {
    uint16_t mid = low + (high - low) / 2;
    if (isErasedPage(mid)) high = mid;
    else low = mid + 1;
  }
  SPIFlash.powerDown();
  page_number = low;
  sector_number = 0; // incomplete (RAM-only) records cannot survive a reboot
  memset(flashPage, 0xFF, sizeof(flashPage));
}

static void saveUploadPointer()
{
  memset(flashPage, 0xFF, 256);
  flashPage[0] = (uploadedUpToPage >> 8) & 0xFF;
  flashPage[1] = uploadedUpToPage & 0xFF;
  flashPage[2] = uploadedUpToRec;
  uint16_t crc = crc16(flashPage, 3);
  flashPage[3] = crc >> 8;
  flashPage[4] = crc & 0xFF;

  SPIFlash.powerUp();
  SPIFlash.flash_erase_pages_sector(META_PAGE);
  SPIFlash.flash_page_program(flashPage, META_PAGE);

  // Read-back verify: catch erase/program failures immediately on the bench.
  uint8_t verify[256];
  SPIFlash.flash_read_pages(verify, META_PAGE, 1);
  if (memcmp(verify, flashPage, 256) != 0)
    Serial.println("[save] upload pointer VERIFY FAILED");

  SPIFlash.powerDown();
  memset(flashPage, 0xFF, sizeof(flashPage));
}

// ---------------- Raw TX helpers ----------------
static void radioSend(const uint8_t *data, size_t len)
{
  LoRaRadio.beginPacket();
  LoRaRadio.write(data, len);
  LoRaRadio.endPacket();
  while (LoRaRadio.busy()) { } // blocking; profile-dependent airtime
  // Beacons must not keep an abandoned fast profile alive indefinitely.
  if (radioMode != 0 && uploadState == UPLOAD_DUMPING)
    fastProfileUntilMs = millis() + FAST_PROFILE_HOLD_MS;
  // TX kicked the radio out of RX - restart immediately, otherwise the
  // device is deaf until the next alarm tick (up to 1 s blind gap).
  LoRaRadio.receive(0);
}

static void sendModeA()
{
  pkt.magic = GASCAP_MAGIC;
  pkt.id    = myId;
  pkt.seq   = seq++;
  pkt.lat   = latOut;
  pkt.lon   = longOut;
  pkt.alt   = (int16_t)(Alt * 10.0f);                 // m -> dm
  pkt.press = (uint16_t)(compPress / 512);            // Pa/2 fits uint16
  pkt.temp  = (int16_t)(temperature_C * 100.0f);
  pkt.hum   = (uint16_t)(humidity * 100.0f);
  pkt.vbat  = (uint16_t)(VBAT * 100.0f);
  pkt.crc   = crc16((const uint8_t *)&pkt, 22);

  radioSend((const uint8_t *)&pkt, sizeof(pkt));

  if (SerialDebug)
  {
    Serial.print("MODE A TX #"); Serial.print(pkt.seq);
    char idText[5];
    snprintf(idText, sizeof(idText), "%04X", radioId());
    Serial.print(" id=0x"); Serial.print(idText);
    Serial.print(" lat="); Serial.print(pkt.lat / 1e7, 7);
    Serial.print(" lon="); Serial.print(pkt.lon / 1e7, 7);
    Serial.print(" alt="); Serial.print(pkt.alt / 10.0f, 1); Serial.print(" m");
    Serial.print(" P="); Serial.print(pkt.press * 2 / 100.0f, 2); Serial.print(" mbar");
    Serial.print(" T="); Serial.print(pkt.temp / 100.0f, 1); Serial.print(" C");
    Serial.print(" H="); Serial.print(pkt.hum / 100.0f, 1); Serial.print(" %");
    Serial.print(" vbat="); Serial.println(pkt.vbat / 100.0f, 2);
  }
}

// ---------------- Command handling ----------------
static void sendHere()
{
  char msg[24];
  snprintf(msg, sizeof(msg), "HERE,%04X", radioId());
  radioSend((const uint8_t *)msg, strlen(msg));
  if (SerialDebug) { Serial.print("TX: "); Serial.println(msg); }
}

static bool sendDumpPage(uint16_t page)
{
  // Batch upload: one packet = one full flash page (7 records x 12 B).
  // Format: B,<id>,<page>,<rec0>,<hex0>,<rec1>,<hex1>,...
  // ~193 B on air at SF7/BW500 = ~76 ms -> ~93 rec/s vs ~15 rec/s before.
  // Each record: lat i32, lon i32, press u16 (Pa/2), vbat u16 (cV).
  char msg[220];
  size_t n = (size_t)snprintf(msg, sizeof(msg), "B,%04X,%u,", radioId(), page);
  uint8_t sent = 0;
  for (uint8_t rec = 0; rec < 7; rec++)
  {
    const uint8_t *recPtr = &uploadFlashPage[rec * 36];
    // Skip erased (0xFF) records - partially filled final page.
    bool empty = true;
    for (uint8_t i = 0; i < 36; i++)
      if (recPtr[i] != 0xFF) { empty = false; break; }
    if (empty) continue;

    uint8_t payload[12];
    payload[0] = recPtr[0]; payload[1] = recPtr[1];
    payload[2] = recPtr[2]; payload[3] = recPtr[3];
    payload[4] = recPtr[4]; payload[5] = recPtr[5];
    payload[6] = recPtr[6]; payload[7] = recPtr[7];
    uint32_t rawPressure = ((uint32_t)recPtr[24] << 24) | ((uint32_t)recPtr[25] << 16) |
                           ((uint32_t)recPtr[26] << 8) | recPtr[27];
    uint16_t press = rawPressure / 512; // compPress is Pa*256; encode Pa/2
    payload[8] = press >> 8; payload[9] = press & 0xFF;
    payload[10] = recPtr[34]; payload[11] = recPtr[35]; // vbat centivolt

    n += (size_t)snprintf(msg + n, sizeof(msg) - n, "%u,", rec);
    for (uint8_t i = 0; i < 12; i++) {
      msg[n++] = "0123456789ABCDEF"[payload[i] >> 4];
      msg[n++] = "0123456789ABCDEF"[payload[i] & 0x0F];
    }
    msg[n++] = ',';
    sent++;
  }
  if (n > 0 && msg[n - 1] == ',') n--;   // drop trailing comma
  msg[n] = 0;
  if (sent == 0) return false;           // whole page empty -> caller handles
  radioSend((const uint8_t *)msg, n);
  if (SerialDebug) { Serial.print("TX page "); Serial.print(page);
                     Serial.print(": "); Serial.print(sent); Serial.println(" recs"); }
  return true;
}

// days since 1970-01-01 (H. Hinnant's days_from_civil)
static int32_t daysFromCivil(int32_t y, int32_t m, int32_t d)
{
  y -= m <= 2;
  int32_t era = (y >= 0 ? y : y - 399) / 400;
  int32_t yoe = y - era * 400;
  int32_t doy = (153 * (m + (m > 2 ? -3 : 9)) + 2) / 5 + d - 1;
  int32_t doe = yoe * 365 + yoe / 4 - yoe / 100 + doy;
  return era * 146097 + doe - 719468;
}

// Record time (bytes 28..33: s, min, h, day, month, 2-digit year from the RTC)
// -> minutes since 2024-01-01 UTC, 0 when the RTC was never set from GNSS.
static uint32_t recordMinutes(const uint8_t *r)
{
  uint8_t mi = r[29], h = r[30], d = r[31], mo = r[32], y = r[33];
  if (y < 24 || y > 99 || mo < 1 || mo > 12 || d < 1 || d > 31 || h > 23 || mi > 59) return 0;
  int32_t days = daysFromCivil(2000 + y, mo, d) - 19723;
  if (days < 0) return 0;
  uint32_t mins = (uint32_t)days * 1440 + h * 60 + mi;
  return mins < 0x1000000UL ? mins : 0;
}

// Binary packet: 0xA8 | id | first page | pages | n | n x 16 B | crc16 with up
// to two flash pages (14 records): slot (bit3 = 2nd page, bits0-2 = rec),
// lat, lon, press Pa/2, vbat cV, time u24. Returns the pages covered (0 = none).
static uint8_t sendDataPacket(uint16_t page, uint16_t limit)
{
  uint8_t pkt[7 + 16 * 14 + 2];
  uint8_t pages = (uint16_t)(page + 1) < limit ? 2 : 1;
  SPIFlash.powerUp();
  SPIFlash.flash_read_pages(uploadFlashPage, page, 1);
  if (pages == 2) SPIFlash.flash_read_pages(uploadFlashPage2, page + 1, 1);
  SPIFlash.powerDown();
  uint8_t n = 0;
  for (uint8_t off = 0; off < pages; off++)
  {
    const uint8_t *buf = off ? uploadFlashPage2 : uploadFlashPage;
    for (uint8_t rec = 0; rec < 7; rec++)
    {
      const uint8_t *r = &buf[rec * 36];
      bool empty = true;
      for (uint8_t i = 0; i < 36; i++)
        if (r[i] != 0xFF) { empty = false; break; }
      if (empty) continue;
      uint8_t *o = &pkt[7 + 16 * n];
      o[0] = (off << 3) | rec;
      memcpy(o + 1, r, 8);                                    // lat, lon
      uint32_t rawPressure = ((uint32_t)r[24] << 24) | ((uint32_t)r[25] << 16) |
                             ((uint32_t)r[26] << 8) | r[27];
      uint16_t press = rawPressure / 512;                     // compPress Pa*256 -> Pa/2
      o[9] = press >> 8; o[10] = press & 0xFF;
      o[11] = r[34]; o[12] = r[35];                           // vbat centivolt
      uint32_t t = recordMinutes(r);
      o[13] = t >> 16; o[14] = t >> 8; o[15] = t;
      n++;
    }
  }
  if (n == 0) return 0;
  uint16_t id = radioId();
  pkt[0] = 0xA8;
  pkt[1] = id >> 8; pkt[2] = id & 0xFF;
  pkt[3] = page >> 8; pkt[4] = page & 0xFF;
  pkt[5] = pages;
  pkt[6] = n;
  size_t len = 7 + 16 * n;
  uint16_t crc = crc16(pkt, len);
  pkt[len] = crc >> 8; pkt[len + 1] = crc & 0xFF;
  radioSend(pkt, len + 2);
  if (SerialDebug) { Serial.print("TX pages "); Serial.print(page); Serial.print("+");
                     Serial.print(pages); Serial.print(": "); Serial.print(n); Serial.println(" recs"); }
  return pages;
}

static void handleCommand(const uint8_t *data, int len, int rssi, int snr)
{
  static char cmd[64];
  int n = min(len, (int)sizeof(cmd) - 1);
  memcpy(cmd, data, n);
  cmd[n] = 0;

  char uploadCommand[16];
  snprintf(uploadCommand, sizeof(uploadCommand), "UPLOAD,%04X", radioId());

  if (SerialDebug)
  {
    Serial.print("RX ("); Serial.print(rssi); Serial.print(" dBm, ");
    Serial.print(snr); Serial.print(" dB): ["); Serial.print(cmd); Serial.println("]");
  }

  uint16_t targetId;
  if (sscanf(cmd, "PING,%4hX", &targetId) == 1 || strcmp(cmd, "PING,*") == 0)
  {
    if (strcmp(cmd, "PING,*") == 0 || targetId == radioId())
    {
      // RSSI gate: only answer if the drone is close enough
      if (rssi > -100)
      {
        herePending = true;
        // random backoff 0..HERE_BACKOFF_MS to de-conflict multiple nodes
        hereAtMs = millis() + random(0, HERE_BACKOFF_MS);
      }
    }
  }
  else if (strncmp(cmd, uploadCommand, 11) == 0 && (cmd[11] == 0 || cmd[11] == ','))
  {
    // "UPLOAD,<id>" (older RAK: SF7/BW500, hex B pages, no limit) or
    // "UPLOAD,<id>,<profile>,<max pages>" (binary packets with time). A repeat
    // while a dump is running restarts it from the resume pointer.
    if (rssi > -100)
    {
      bool extended = cmd[11] == ',';
      uint8_t profile = PROFILE_FASTEST_HERE;
      uint16_t maxPages = 0;
      if (extended)
      {
        char *e = NULL;
        unsigned long p = strtoul(cmd + 12, &e, 10);
        if (p >= 1 && p <= 7) profile = p < PROFILE_FASTEST_HERE ? PROFILE_FASTEST_HERE : (uint8_t)p;
        if (*e == ',') maxPages = (uint16_t)strtoul(e + 1, NULL, 10);
      }
      // Report the persistent ACK/resume pointer (and the profile we will use)
      // before the dump, in detection mode at full power.
      LoRaRadio.setTxPower(TX_POWER_MAX);
      char ready[40];
      if (extended)
        snprintf(ready, sizeof(ready), "FAST,%04X,%u,%u,%u",
                 radioId(), uploadedUpToPage, uploadedUpToRec, profile);
      else
        snprintf(ready, sizeof(ready), "FAST,%04X,%u,%u",
                 radioId(), uploadedUpToPage, uploadedUpToRec);
      radioSend((const uint8_t *)ready, strlen(ready));
      setRadioMode(profile);
      uploadState = UPLOAD_DUMPING;
      uploadBinary = extended;
      uploadEndPending = false;
      endFirstMs = 0;
      uploadPage = uploadedUpToPage;   // resume from last ACKed position
      uploadRec = uploadedUpToRec;
      if (uploadRec > 6) { uploadRec = 0; uploadPage++; }
      uploadEndPage = page_number;
      if (maxPages && (uint32_t)uploadPage + maxPages < page_number) uploadEndPage = uploadPage + maxPages;
      // Small guard so the master's TX has time to end and RX to re-arm.
      lastUploadTx = millis() + 200;
      // A big dump can outlast the 10-min wake hold - keep the fast-beacon
      // window alive while the master is actively talking to us.
      awakeUntilMs = millis() + WAKE_HOLD_MS;
      if (SerialDebug) { Serial.print("UPLOAD pages "); Serial.print(uploadPage); Serial.print("-");
                         Serial.print(uploadEndPage); Serial.print(" profile "); Serial.print(profile);
                         Serial.println(uploadBinary ? " binary" : " legacy hex"); }
    }
  }
  else if (strncmp(cmd, "UPLOAD,", 7) == 0)
  {
    if (SerialDebug) { Serial.print("UPLOAD rejected; expected ["); Serial.print(uploadCommand); Serial.println("]"); }
  }
  else if (strncmp(cmd, "RESEND,", 7) == 0)
  {
    // "RESEND,<id hex>,<page dec>,<rec dec>" -> rewind the dump to exactly
    // (page, rec). The master sends this when it sees a hole; without this
    // handler the master stays stuck on the gap until RESEND_TRIES_MAX and
    // every record after the hole is re-dumped next session.
    char *p = cmd + 7;
    char *end = NULL;
    uint16_t rsId = (uint16_t)strtoul(p, &end, 16);
    bool ok = (end != p) && (*end == ',');
    uint16_t rsPage = ok ? (uint16_t)strtoul(end + 1, &end, 10) : 0;
    ok = ok && (*end == ',');
    uint8_t rsRec = ok ? (uint8_t)strtoul(end + 1, &end, 10) : 0;

    if (ok && rsId == radioId() && uploadState == UPLOAD_DUMPING)
    {
      // The master is alive and recovering holes: restart the END give-up
      // timer (it must only count silence, not a long NAK phase).
      endFirstMs = 0;
      // Selective repeat: send ONLY the requested page, then resume the
      // normal dump from wherever the cursor is. No rewind - the master
      // keeps healthy pages and asks for holes individually (NAK phase).
      if (rsPage < page_number)
      {
        if (uploadBinary)
          sendDataPacket(rsPage, uploadEndPage > rsPage + 1 ? uploadEndPage : rsPage + 1);
        else
        {
          SPIFlash.powerUp();
          SPIFlash.flash_read_pages(uploadFlashPage, rsPage, 1);
          SPIFlash.powerDown();
          sendDumpPage(rsPage);
        }
        if (SerialDebug) { Serial.print("RESEND page "); Serial.println(rsPage); }
      }
      // Master has just finished a command TX and switched back to RX.
      lastUploadTx = millis() + 200;
    }
    else if (SerialDebug) Serial.println("RESEND ignored (not dumping or bad args)");
  }
  else if (sscanf(cmd, "SIM,%hu", &simRemaining) == 1)
  {
    // DEBUG/test: fill flash with n synthetic records (720 = 1 day)
    if (!simBusy && page_number < META_PAGE - 1)
    {
      simBusy = true;
      simLastMs = 0;
      if (SerialDebug) { Serial.print("SIM start: "); Serial.print(simRemaining); Serial.print(" recs from page "); Serial.print(page_number); Serial.print(", resuming from uploadedUpToPage="); Serial.println(uploadedUpToPage); }
    }
  }
  else if (strncmp(cmd, "WAKE,", 5) == 0)
  {
    // "WAKE,<id hex>" from the drone: switch to fast (3 +/- 1 s) homing beacons so
    // the operator can close in on the RSSI. Any master command (UPLOAD,
    // PING, RESEND...) also refreshes the hold timer, so an active session
    // never reverts mid-dump. Reverts to the slow schedule after
    // WAKE_HOLD_MS of master silence (battery safety).
    char *p = cmd + 5;
    char *end = NULL;
    uint16_t wkId = (uint16_t)strtoul(p, &end, 16);
    if (wkId == radioId() || strcmp(cmd, "WAKE,*") == 0)
    {
      // WAKE = fast 3 s beacons, ALWAYS accepted (fix or not). Without a
      // fix the beacons carry lat/lon=0 - the GCS shows "no GPS fix" but
      // still gets RSSI every ~3 s, which is exactly what the operator needs to
      // home in on the signal before the device ever sees sky.
      awakeMode = true;
      awakeUntilMs = millis() + WAKE_HOLD_MS;
      if (uploadState == UPLOAD_IDLE) LoRaRadio.setTxPower(TX_POWER_MAX);
      scheduleNextTx();          // fire the first fast beacon immediately
      if (SerialDebug) Serial.println("WAKE: fast homing beacons ON (1 Hz)");
    }
  }
  else if (strncmp(cmd, "ACK,", 4) == 0)
  {
    // Manual parse (strtol) — the sscanf("%hhu") variant silently never
    // matched on this core even with a clean RX, so it's not used here.
    // Expected format: "ACK,<id hex>,<page dec>,<rec dec>"
    char *p = cmd + 4;
    char *end = NULL;
    uint16_t ackId   = (uint16_t)strtoul(p, &end, 16);
    uint16_t ackPage = 0, ackRec = 0;
    bool ok = (end != p);
    if (ok && *end == ',') ackPage = (uint16_t)strtoul(end + 1, &end, 10);
    else ok = false;
    if (ok && *end == ',') ackRec = (uint8_t)strtoul(end + 1, &end, 10);
    else ok = false;
    if (ok && *end != '\0') ok = false;

    if (ok && ackId == radioId() && ackPage < META_PAGE)
    {
      // master confirms it has everything up to (page, rec) -> persist pointer
      uploadedUpToPage = ackPage;
      uploadedUpToRec  = (ackRec > 7) ? 7 : ackRec;
      saveUploadPointer();
      uploadEndPending = false;
      endFirstMs = 0;
      uploadState = UPLOAD_IDLE;
      char reply[32];
      snprintf(reply, sizeof(reply), "ACKED,%04X,%u,%u", radioId(), uploadedUpToPage, uploadedUpToRec);
      radioSend((const uint8_t *)reply, strlen(reply));
      setRadioMode(0);
      if (SerialDebug) { Serial.print("TX: "); Serial.println(reply); }
      if (SerialDebug) { Serial.print("ACK: upload pointer -> page "); Serial.print(uploadedUpToPage); Serial.print(" rec "); Serial.println(uploadedUpToRec); }
    }
    else if (SerialDebug)
    {
      Serial.print("ACK ignored (parse=0/1, id=0x"); Serial.print(ackId, HEX);
      Serial.print(", page="); Serial.print(ackPage);
      Serial.print(", rec="); Serial.print(ackRec); Serial.println(")");
    }
  }
  else if (sscanf(cmd, "STATUS,%4hX", &targetId) == 1 && targetId == radioId())
  {
    char msg[48];
    snprintf(msg, sizeof(msg), "ST,%04X,%u,%u,%u,%u", radioId(), page_number, sector_number, uploadedUpToPage, uploadedUpToRec);
    radioSend((const uint8_t *)msg, strlen(msg));
    if (SerialDebug) { Serial.print("TX: "); Serial.println(msg); }
  }
}

static void onRadioReceive(void)
{
  rxFlag = true;
  STM32L0.wakeup();
}

// LP: the RX-timeout event (end of a rest window) arrives here like a packet.
// The driver has just put the radio in standby (TCXO on). At rest, nothing
// uses the radio until the next window, so put it to sleep. busy() is false
// only when no RX/TX/CAD is running: a continuous RX (awake, after a TX) keeps
// busy() true, so those paths are never touched.
static void sleepRadioIfIdleAtRest()
{
  if (!awakeMode && uploadState == UPLOAD_IDLE && !LoRaRadio.busy())
    LoRaRadio.sleep();
}

static void serviceRx()
{
  if (!rxFlag) return;
  rxFlag = false;

  int len = LoRaRadio.parsePacket();
  if (len <= 0) { sleepRadioIfIdleAtRest(); return; }
  if (len > (int)sizeof(rxBuf)) len = sizeof(rxBuf);
  int got = LoRaRadio.read(rxBuf, len);
  rxRssi = LoRaRadio.packetRssi();
  rxSnr  = LoRaRadio.packetSnr();
  (void)got;
  handleCommand(rxBuf, len, rxRssi, rxSnr);
  // A packet and the window timeout can both land before the loop runs
  // (one rxFlag): the radio is then already idle here.
  sleepRadioIfIdleAtRest();
}

static void serviceUpload()
{
  if (uploadState != UPLOAD_DUMPING) return;

  // Respect the master-command response delay.
  if ((int32_t)(millis() - lastUploadTx) < 0) return;

  // Gap between our TXs: gives the master's SX1262 time to finish TX and
  // return to RX before we send the next record. UPLOAD_PKT_GAP_MS is the
  // MINIMUM interval between successive dump packets from this device.
  if (millis() - lastUploadTx < UPLOAD_PKT_GAP_MS) return;

  if (uploadEndPending)
  {
    // END retry cap: if the master never ACKs (session taken over by
    // another device, master gave up, or out of range), stop repeating END
    // after ~10 s and go idle. The upload pointer was already saved at the
    // last ACK, so nothing is lost - we just stop polluting the channel.
    if (endFirstMs == 0) endFirstMs = millis();
    if (millis() - endFirstMs > 5000)
    {
      endFirstMs = 0;
      uploadEndPending = false;
      uploadState = UPLOAD_IDLE;
      setRadioMode(0);
      if (SerialDebug) Serial.println("END: no ACK in 5 s - giving up, idle");
      return;
    }

    char msg[32];
    snprintf(msg, sizeof(msg), "END,%04X,%u,%u", radioId(), uploadPage, uploadRec);
    radioSend((const uint8_t *)msg, strlen(msg));
    // Keep END pending so we retransmit it until we get an ACK. This is
    // the equivalent of stop-and-wait for the very last handshake.
    lastUploadTx = millis() + 800;  // wait ~800 ms before retransmitting END
    if (SerialDebug) { Serial.print("TX: "); Serial.println(msg); }
    return;
  }

  // Never read beyond the chunk end (last programmed page or the RAK's
  // limit). Pages are read fresh for every packet: a RESEND reuses the buffer.
  uint8_t sent = 0;
  if (uploadPage < uploadEndPage)
  {
    if (uploadBinary) sent = sendDataPacket(uploadPage, uploadEndPage);
    else
    {
      SPIFlash.powerUp();
      SPIFlash.flash_read_pages(uploadFlashPage, uploadPage, 1);
      SPIFlash.powerDown();
      if (sendDumpPage(uploadPage)) sent = 1;
    }
  }
  if (!sent)
  {
    uploadPage = uploadEndPage;          // past the data -> END
    uploadRec = 0;
    uploadEndPending = true;
    lastUploadTx = millis();
    return;
  }
  lastUploadTx = millis();
  uploadPage += sent;
  uploadRec = 0;
}

static void serviceHere()
{
  if (herePending && (int32_t)(millis() - hereAtMs) >= 0)
  {
    herePending = false;
    sendHere();
  }
}

// ---------------- Mode A TX scheduling ----------------
// LoRaTimer polls at 1 Hz; a beacon goes out once the jittered deadline has
// passed: 60 +/- 10 s at rest, 3 +/- 1 s in awake (WAKE) mode.
static void scheduleNextTx()
{
  if (awakeMode)
  {
    nextTxMs = millis() + WAKE_PERIOD_MS + random(-(long)WAKE_JITTER_MS, (long)WAKE_JITTER_MS);
    return;
  }
  nextTxMs = millis() + TX_PERIOD_MS + random(-(long)TX_JITTER_MS, (long)TX_JITTER_MS);
}

static void serviceTx()
{
  if (txPending && (int32_t)(millis() - nextTxMs) >= 0)
  {
    txPending = false;
    // While dumping, keep the channel free for D-records: beacons pause and
    // resume automatically once the dump finishes. The master uses that pause
    // as proof the UPLOAD was heard - same behaviour as the old test mode.
    if (uploadState != UPLOAD_DUMPING)
    {
      sendModeA();
    }
    scheduleNextTx();
  }
}

void setup()
{
  if (SerialDebug)
  {
    Serial.begin(115200);
    Serial.println("Serial enabled!");
    delay(5000);
  }

  STM32L0.getUID(UID);
  myId = computeDeviceId();
  if (SerialDebug) { Serial.print("Device ID = 0x"); Serial.println(myId, HEX); }
  if (SerialDebug) { Serial.print("[init] firmware "); Serial.println(LP_FIRMWARE_VERSION); }

  pinMode(myLed, OUTPUT);
  digitalWrite(myLed, HIGH);

  pinMode(VBAT_en, OUTPUT);
  digitalWrite(VBAT_en, LOW);

  pinMode(VBAT_sense, INPUT);
  analogReadResolution(12);

  pinMode(GNSS_backup, OUTPUT);
  digitalWrite(GNSS_backup, HIGH);

  // GNSS 3.0 V LDO enable (GasCap PCB). The Cricket library handles its own
  // enable pin, but this board's LDO is on D5 - left floating it never
  // powers up and the receiver reports sats=0 forever.
  pinMode(GNSS_en, OUTPUT);
  digitalWrite(GNSS_en, HIGH);

  GNSS.begin(Serial1, GNSS.MODE_UBLOX, GNSS.RATE_1HZ);
  if (SerialDebug) Serial.println("[init] GNSS.begin done");
  while (GNSS.busy()) { }
  GNSS.setConstellation(GNSS.CONSTELLATION_GPS_AND_GLONASS);
  if (SerialDebug) Serial.println("[init] constellation set");
  while (GNSS.busy()) { }
  GNSS.setAntenna(GNSS.ANTENNA_INTERNAL);
  if (SerialDebug) Serial.println("[init] antenna set");
  while (GNSS.busy()) { }
  GNSS.setSBAS(true);
  if (SerialDebug) Serial.println("[init] SBAS (WAAS) enabled");
  while (GNSS.busy()) { }
  GNSS.enableWakeup();
  if (SerialDebug) Serial.println("[init] GNSS done");

  pinMode(LIS2DW12_intPin1, INPUT);
  pinMode(LIS2DW12_intPin2, INPUT);

  I2C_BUS.begin();
  I2C_BUS.setClock(400000);
  delay(100);
  if (SerialDebug) Serial.println("[init] I2C scanning...");
  i2c_0.I2Cscan();
  if (SerialDebug) Serial.println("[init] I2C scan done");
  delay(100);

  byte LIS2DW12_ChipID = LIS2DW12.getChipID();
  if (SerialDebug) { Serial.print("[init] LIS2DW12 ID read: "); Serial.println(LIS2DW12_ChipID, HEX); }
  byte BME280_ChipID = BME280.getChipID();
  if (SerialDebug) { Serial.print("[init] BME280 ID read: "); Serial.println(BME280_ChipID, HEX); }
  if (SerialDebug)
  {
    Serial.print("LIS2DW12 I AM "); Serial.print(LIS2DW12_ChipID, HEX); Serial.println(" (expect 0x44)");
    Serial.print("BME280 I AM "); Serial.print(BME280_ChipID, HEX); Serial.println(" (expect 0x60)");
  }
  delay(1000);

  if (LIS2DW12_ChipID == 0x44 && BME280_ChipID == 0x60)
  {
    if (SerialDebug) Serial.println("[init] sensors online, calibrating LIS2DW12 (5 s, hold still)...");
    LIS2DW12.reset(); delay(100);
    LIS2DW12.selfTest(stress);
    LIS2DW12.reset(); delay(100);
    aRes = 0.000244f * (1 << fs);
    LIS2DW12.Compensation(fs, odr, mode, lpMode, bw, lowNoise, offset);
    LIS2DW12.init(fs, odr, mode, lpMode, bw, lowNoise);
    LIS2DW12.configureFIFO(fifoMode, 0x1F);
    delay(100);
    BME280.reset(); delay(100);
    BME280.init(Posr, Hosr, Tosr, Mode, IIRFilter, SBy);
    BME280.forced();
  }

  pinMode(csPin, OUTPUT);
  digitalWrite(csPin, HIGH);
  if (SerialDebug) Serial.println("[init] checking SPI flash...");
  SPIFlash.init();
  SPIFlash.powerUp();
  SPIFlash.getChipID(flash_id);
  if (flash_id[0] == 0xC2 && flash_id[1] == 0x28 && flash_id[2] == 0x17 && SerialDebug)
    Serial.println("MX25R6435FZAI found");
  SPIFlash.powerDown();

  loadUploadPointer();
  recoverLogPage();
  if (SerialDebug) { Serial.print("[init] upload pointer: page "); Serial.print(uploadedUpToPage); Serial.print(" rec "); Serial.println(uploadedUpToRec); }
  if (SerialDebug) { Serial.print("[init] next flash page: "); Serial.println(page_number); }

  RTC.setHours(hours); RTC.setMinutes(minutes); RTC.setSeconds(seconds);
  RTC.setDay(day); RTC.setMonth(month); RTC.setYear(year);

  VDDA = STM32L0.getVDDA();
  VBUS = STM32L0.getVBUS();
  digitalWrite(VBAT_en, HIGH);
  VBAT = 1.27f * VDDA * ((float)analogRead(VBAT_sense)) / 4095.0f;
  digitalWrite(VBAT_en, LOW);

  RTC.setAlarmTime(12, 0, 0);
  // MATCH_ANY = alarm every SECOND. This 1 Hz tick drives the RX duty cycle
  // (300 ms listen every 2 s). PROVEN BUG: MATCH_SS fired once per MINUTE,
  // so the RX window opened every 2 minutes (0.08% duty) - the device could
  // not hear WAKE/PING/UPLOAD; discovery took ~20 min of hovering.
  RTC.enableAlarm(RTC.MATCH_ANY);
  RTC.attachInterrupt(alarmMatch);

  // Radio: TX config as before; RX duty cycle handled in loop
  LoRaRadio.begin(RF_FREQUENCY);
  if (SerialDebug) Serial.println("[init] radio begin done");
  LoRaRadio.setFrequency(RF_FREQUENCY);
  LoRaRadio.setTxPower(TX_POWER_REST);
  LoRaRadio.setCodingRate(LoRaRadio.CR_4_5);
  LoRaRadio.setPreambleLength(PREAMBLE_LEN);
  LoRaRadio.enableCrc();
  LoRaRadio.setPublicNetwork(true);
  LoRaRadio.setLnaBoost(true);
  LoRaRadio.onReceive(onRadioReceive);
  setRadioMode(0);
  if (SerialDebug) Serial.println("[init] radio configured (916 MHz, SF10 BW125)");

  randomSeed(radioId() ^ micros());   // different jitter per tag (unseeded, all tags stay in step)
  scheduleNextTx();

  // Mode A TX tick: this timer is what ever sets txPending (via
  // callbackLoRaTx). PROVEN BUG: after the TEST_NO_SLEEP removal nobody
  // started this timer, so serviceTx() never fired and the device went
  // SILENT - it heard WAKE (RX path fine) but never beaconed again.
  // Poll faster than the fastest schedule we might need (1 Hz WAKE mode).
  LoRaTimer.start(callbackLoRaTx, 1000, 1000);

  // Flash logger: one record every 2 min (RTC/timer driven)
  DataLoggerTimer.start(callbackDataLogger, LOG_PERIOD_MS, LOG_PERIOD_MS);

  NoMotionActivityTimer.start(callbackNoMotionActivity, 0, 3600000);
  InMotionActivityTimer.start(callbackInMotionActivity, 600000, 120000);

  attachInterrupt(LIS2DW12_intPin1, myinthandler1, RISING);
  attachInterrupt(LIS2DW12_intPin2, myinthandler2, RISING);

  LIS2DW12.getStatus();
}

// ---------------- FRESH: erase the log, reset the pointer, fill 720 SIM records ----------------
// USB serial command "FRESH" (field prep): every tag starts from the same known
// 720-record day. Refused while an upload runs.
static void freshStart()
{
  if (uploadState != UPLOAD_IDLE || simBusy)
  {
    Serial.println("FRESH refused: upload or SIM running");
    return;
  }
  uint16_t used = page_number + (sector_number ? 1 : 0);
  Serial.print("FRESH: erasing "); Serial.print(used); Serial.println(" pages...");
  SPIFlash.powerUp();
  for (uint16_t pg = 0; pg < used && pg < META_PAGE - 15; pg += 16)
    SPIFlash.flash_erase_pages_sector(pg);         // 16 pages (4 KB) per erase
  SPIFlash.powerDown();
  page_number = 0;
  sector_number = 0;
  memset(flashPage, 0xFF, sizeof(flashPage));
  uploadedUpToPage = 0;
  uploadedUpToRec = 0;
  saveUploadPointer();
  Serial.println("FRESH: log erased, upload pointer 0/0; filling 720 SIM records");
  simRemaining = 720;
  simBusy = true;
  simLastMs = 0;
}

static void serviceUsbCommands()
{
  static char line[24];
  static uint8_t len = 0;
  while (Serial.available())
  {
    char c = (char)Serial.read();
    if (c == '\r' || c == '\n')
    {
      line[len] = 0;
      if (len && strcasecmp(line, "FRESH") == 0) freshStart();
      else if (len) { Serial.print("unknown USB command: "); Serial.println(line); }
      len = 0;
    }
    else if (len < sizeof(line) - 1) line[len++] = c;
  }
}

void loop()
{
  if (radioMode != 0 &&
      (int32_t)(millis() - fastProfileUntilMs) >= 0)
  {
    uploadState = UPLOAD_IDLE;
    uploadEndPending = false;
    endFirstMs = 0;
    setRadioMode(0);
    if (SerialDebug) Serial.println("[radio] fast profile timeout; reverted to long range");
  }

  if (LIS2DW12_wake_flag)
  {
    LIS2DW12_wake_flag = false;
    InMotion = true;
    LIS2DW12.activateNoMotionInterrupt();
    attachInterrupt(LIS2DW12_intPin2, myinthandler2, RISING);
    digitalWrite(myLed, LOW); delay(1); digitalWrite(myLed, HIGH);
  }

  if (LIS2DW12_sleep_flag)
  {
    LIS2DW12_sleep_flag = false;
    InMotion = false;
    detachInterrupt(LIS2DW12_intPin2);
    LIS2DW12.deactivateNoMotionInterrupt();
    digitalWrite(myLed, LOW); delay(1); digitalWrite(myLed, HIGH);
  }

  /*GNSS*/
  if (GNSS.location(myLocation))
  {
    if (myLocation.fixType() != GNSSLocation::TYPE_NONE)
    {
      Hour = myLocation.hours(); Minute = myLocation.minutes(); Second = myLocation.seconds();
      Year = myLocation.year(); Month = myLocation.month(); Day = myLocation.day();

      // Keep the RTC on GPS time (it starts at 12:00 01/01/01 at boot) so the
      // flash records carry real timestamps. Re-sync hourly against drift.
      uint16_t gpsYear = myLocation.year();
      if (myLocation.fullyResolved() && gpsYear >= 2024 && gpsYear <= 2099 &&
          (!rtcSynced || millis() - rtcSyncMs > 3600000UL))
      {
        RTC.setTime(myLocation.hours(), myLocation.minutes(), myLocation.seconds());
        RTC.setDate(myLocation.day(), myLocation.month(), (uint8_t)(gpsYear - 2000));
        rtcSynced = true;
        rtcSyncMs = millis();
        if (SerialDebug) Serial.println("[gnss] RTC set from GPS time");
      }

      if (myLocation.fixType() != GNSSLocation::TYPE_TIME)
      {
        Lat = myLocation.latitude();
        myLocation.latitude(latOut);
        Long = myLocation.longitude();
        myLocation.longitude(longOut);
        Alt = myLocation.altitude();
        EPE = myLocation.ehpe();

        if ((myLocation.fixType() != GNSSLocation::TYPE_2D) && (EPE <= 50.0f) && myLocation.fullyResolved())
        {
          if (!isTracking)
          {
            isTracking = true;
            if (SerialDebug) Serial.println("[gnss] fix acquired");
            GNSS.suspend();
            // Mode A TX happens on the slow schedule; the fix is stored and
            // re-sent until the next alarm-cycle fix refreshes it
          }
        }
      }
    }
    else if (isTracking)
    {
      // Fix lost (indoor, blocked sky). In TEST mode the receiver is still
      // powered and reacquires on its own the moment the sky is visible -
      // nothing to restart. Just drop the flag so the next good fix logs
      // "fix acquired" again, and keep transmitting the last good position.
      isTracking = false;
      if (SerialDebug) Serial.println("[gnss] fix lost - reacquiring");
    }
  }

  /*RTC alarm: 1 Hz tick used for RX duty cycle + TX scheduling in deployment*/
  if (alarmFlag)
  {
    alarmFlag = false;

    // RX duty cycle: open RX_WINDOW_MS every 2 s in SLOW mode. In
    // WAKE mode or while dumping, keep RX CONTINUOUS between our own TXs:
    // the master's UPLOAD/PING/RESEND commands arrive at random times and
    // a 1.9 s deaf gap made uploads fail after the burst (proven).
    static uint8_t rxTick = 0;
    if (awakeMode || uploadState == UPLOAD_DUMPING)
    {
      LoRaRadio.receive(0);              // continuous RX
    }
    else if (++rxTick >= 2)
    {
      rxTick = 0;
      LoRaRadio.receive(RX_WINDOW_MS);
    }

    // BME280 + VBAT refresh for the next Mode A packet
    BME280.forced();
    rawTemp = BME280.readTemperature();
    compTemp = BME280.compensate_T(rawTemp);
    temperature_C = (float)compTemp / 100.0f;
    rawPress = BME280.readPressure();
    compPress = BME280.compensate_P(rawPress);
    rawHumidity = BME280.readHumidity();
    compHumidity = BME280.compensate_H(rawHumidity);
    humidity = (float)compHumidity / 1024.0f;

    VDDA = STM32L0.getVDDA();
    digitalWrite(VBAT_en, HIGH);
    VBAT = 1.27f * VDDA * ((float)analogRead(VBAT_sense)) / 4095.0f;
    digitalWrite(VBAT_en, LOW);
  }

  serviceRx();
  serviceHere();
  serviceUpload();
  serviceTx();
  serviceSim();
  serviceUsbCommands();

  // WAKE auto-revert: master silent too long -> back to the slow deployment
  // schedule (the drone left, or crashed, or the operator went home)
  if (awakeMode && (int32_t)(millis() - awakeUntilMs) >= 0)
  {
    awakeMode = false;
    if (uploadState == UPLOAD_IDLE) LoRaRadio.setTxPower(TX_POWER_REST);
    scheduleNextTx();
    if (SerialDebug) Serial.println("WAKE: timeout - slow deployment beacons");
  }

  if (logData)
  {
    logData = false;
    RTC.getDate(day, month, year);
    RTC.getTime(hours, minutes, seconds, subSeconds);
    accelCount[0] = accelCount[1] = accelCount[2] = 0;
    if (InMotion) { LIS2DW12.readAccelData(accelCount); }
    rawTempCount = LIS2DW12.readRawTempData();

    uint8_t bps = 36;
    if (sector_number < 7 && page_number < 0x7FFF)
    {
      flashPage[sector_number * bps + 0] = (latOut & 0xFF000000) >> 24;
      flashPage[sector_number * bps + 1] = (latOut & 0x00FF0000) >> 16;
      flashPage[sector_number * bps + 2] = (latOut & 0x0000FF00) >> 8;
      flashPage[sector_number * bps + 3] = (latOut & 0x000000FF);
      flashPage[sector_number * bps + 4] = (longOut & 0xFF000000) >> 24;
      flashPage[sector_number * bps + 5] = (longOut & 0x00FF0000) >> 16;
      flashPage[sector_number * bps + 6] = (longOut & 0x0000FF00) >> 8;
      flashPage[sector_number * bps + 7] = (longOut & 0x000000FF);
      flashPage[sector_number * bps + 8] = ((uint16_t(Alt * 10.0f)) & 0xFF00) >> 8;
      flashPage[sector_number * bps + 9] = ((uint16_t(Alt * 10.0f)) & 0x00FF);
      flashPage[sector_number * bps + 10] = (accelCount[0] & 0xFF00) >> 8;
      flashPage[sector_number * bps + 11] = (accelCount[0] & 0x00FF);
      flashPage[sector_number * bps + 12] = (accelCount[1] & 0xFF00) >> 8;
      flashPage[sector_number * bps + 13] = (accelCount[1] & 0x00FF);
      flashPage[sector_number * bps + 14] = (accelCount[2] & 0xFF00) >> 8;
      flashPage[sector_number * bps + 15] = (accelCount[2] & 0x00FF);
      flashPage[sector_number * bps + 16] = (compTemp & 0xFF000000) >> 24;
      flashPage[sector_number * bps + 17] = (compTemp & 0x00FF0000) >> 16;
      flashPage[sector_number * bps + 18] = (compTemp & 0x0000FF00) >> 8;
      flashPage[sector_number * bps + 19] = (compTemp & 0x000000FF);
      flashPage[sector_number * bps + 20] = (compHumidity & 0xFF000000) >> 24;
      flashPage[sector_number * bps + 21] = (compHumidity & 0x00FF0000) >> 16;
      flashPage[sector_number * bps + 22] = (compHumidity & 0x0000FF00) >> 8;
      flashPage[sector_number * bps + 23] = (compHumidity & 0x000000FF);
      flashPage[sector_number * bps + 24] = (compPress & 0xFF000000) >> 24;
      flashPage[sector_number * bps + 25] = (compPress & 0x00FF0000) >> 16;
      flashPage[sector_number * bps + 26] = (compPress & 0x0000FF00) >> 8;
      flashPage[sector_number * bps + 27] = (compPress & 0x000000FF);
      flashPage[sector_number * bps + 28] = seconds;
      flashPage[sector_number * bps + 29] = minutes;
      flashPage[sector_number * bps + 30] = hours;
      flashPage[sector_number * bps + 31] = day;
      flashPage[sector_number * bps + 32] = month;
      flashPage[sector_number * bps + 33] = year;
      flashPage[sector_number * bps + 34] = ((uint16_t(VBAT * 100.0f)) & 0xFF00) >> 8;
      flashPage[sector_number * bps + 35] = ((uint16_t(VBAT * 100.0f)) & 0x00FF);
      sector_number++;
    }

    if (sector_number == 7 && page_number < 0x7FFF)
    {
      SPIFlash.powerUp();
      SPIFlash.flash_page_program(flashPage, page_number);
      if (SerialDebug) { Serial.print("***Wrote flash page: "); Serial.println(page_number); }
      digitalWrite(myLed, LOW); delay(1); digitalWrite(myLed, HIGH);
      sector_number = 0;
      page_number++;
      memset(flashPage, 0xFF, sizeof(flashPage));
      SPIFlash.powerDown();
    }

    digitalWrite(myLed, LOW); delay(1); digitalWrite(myLed, HIGH);
  }

  // STOP sleep: the core of the power budget. Everything above runs on
  // RTC alarms / timer callbacks / interrupts; the MCU is off between them.
  STM32L0.stop();
}

void callbackLoRaTx(void)
{
  txPending = true;
  STM32L0.wakeup();
}

void callbackDataLogger(void)
{
  logData = true;
  STM32L0.wakeup();
}

void callbackNoMotionActivity(void)
{
  GNSS.resume();
  isTracking = false;
}

void callbackInMotionActivity(void)
{
  if (InMotion)
  {
    InMotion = false;
    GNSS.resume();
    isTracking = false;
  }
}

void alarmMatch()
{
  alarmFlag = true;
  STM32L0.wakeup();
}

void myinthandler1()
{
  LIS2DW12_wake_flag = true;
  STM32L0.wakeup();
}

void myinthandler2()
{
  LIS2DW12_sleep_flag = true;
  STM32L0.wakeup();
}

// ---------------- SIM fill: synthetic 1-day dataset for upload testing ----------------
// Writes realistic records at 2-min spacing into the real 36-byte record layout,
// so real logging continues seamlessly afterwards. 720 records = 1 day.
static void serviceSim()
{
  if (!simBusy) return;

  if (millis() - simLastMs < 20) return; // pace writes (page program ~10 ms)
  simLastMs = millis();

  while (sector_number < 7 && simRemaining > 0)
  {
    uint16_t recIdx = (uint16_t)(page_number * 7 + sector_number); // 2-min slot index
    float off = recIdx2Offset(recIdx);

    int32_t lat_s = 426000000 + (int32_t)(off * 0.0009f * 1e7f);
    int32_t lon_s = -710000000 + (int32_t)(off * 0.0013f * 1e7f);
    int16_t alt_s = (int16_t)(3500 + off * 30);                          // dm
    uint32_t press_s = (uint32_t)((1013.25f - off * 0.8f) * 256.0f);     // compPress format
    uint16_t vbat_s = (uint16_t)(360 - (int16_t)(off * 40));             // 3.60 V declining
    uint32_t temp_s = (uint32_t)(1800 + off * 5) << 8;                   // compTemp-style
    uint32_t hum_s = (uint32_t)(4500 + off * 10) << 6;                   // compHumidity-style

    uint8_t *p = &flashPage[sector_number * 36];
    p[0] = (lat_s >> 24) & 0xFF; p[1] = (lat_s >> 16) & 0xFF; p[2] = (lat_s >> 8) & 0xFF; p[3] = lat_s & 0xFF;
    p[4] = (lon_s >> 24) & 0xFF; p[5] = (lon_s >> 16) & 0xFF; p[6] = (lon_s >> 8) & 0xFF; p[7] = lon_s & 0xFF;
    p[8] = (((uint16_t)alt_s) >> 8) & 0xFF; p[9] = ((uint16_t)alt_s) & 0xFF;
    p[10] = 0; p[11] = 0; p[12] = 0; p[13] = 0; p[14] = 0; p[15] = 0;    // accel zeros
    p[16] = (temp_s >> 24) & 0xFF; p[17] = (temp_s >> 16) & 0xFF; p[18] = (temp_s >> 8) & 0xFF; p[19] = temp_s & 0xFF;
    p[20] = (hum_s >> 24) & 0xFF; p[21] = (hum_s >> 16) & 0xFF; p[22] = (hum_s >> 8) & 0xFF; p[23] = hum_s & 0xFF;
    p[24] = (press_s >> 24) & 0xFF; p[25] = (press_s >> 16) & 0xFF; p[26] = (press_s >> 8) & 0xFF; p[27] = press_s & 0xFF;
    uint32_t mins = (uint32_t)recIdx * 2;                                // 2-min slots from 1 Sep 2026
    p[28] = 0; p[29] = mins % 60; p[30] = (mins / 60) % 24;
    p[31] = 1 + (mins / 1440) % 28; p[32] = 1 + (8 + mins / 1440 / 28) % 12; p[33] = 26;
    p[34] = (vbat_s >> 8) & 0xFF; p[35] = vbat_s & 0xFF;

    sector_number++;
    simRemaining--;
  }

  if (sector_number == 7)
  {
    SPIFlash.powerUp();
    SPIFlash.flash_page_program(flashPage, page_number);
    SPIFlash.powerDown();
    if (SerialDebug) { Serial.print("SIM wrote page "); Serial.print(page_number); Serial.print(" ("); Serial.print(simRemaining); Serial.println(" recs left)"); }
    sector_number = 0;
    page_number++;
    memset(flashPage, 0xFF, sizeof(flashPage));
  }

  if (simRemaining == 0 || page_number >= META_PAGE - 15)
  {
    if (sector_number != 0 && page_number < META_PAGE - 15)
    {
      // Persist the final six records of a 720-record day. Erased slots stay
      // 0xFF and are excluded from the upload by the empty-record check.
      memset(&flashPage[sector_number * 36], 0xFF, sizeof(flashPage) - sector_number * 36);
      SPIFlash.powerUp();
      SPIFlash.flash_page_program(flashPage, page_number);
      SPIFlash.powerDown();
      page_number++;
      sector_number = 0;
      memset(flashPage, 0xFF, sizeof(flashPage));
    }
    simBusy = false;
    if (SerialDebug) { Serial.print("SIM done: "); Serial.print(page_number); Serial.println(" pages in flash"); }
  }
}

// synthetic walk: smooth pseudo-random offset for record index i
static float recIdx2Offset(uint16_t i)
{
  return sinf(i * 0.017f) * 40.0f + sinf(i * 0.0031f) * 120.0f; // meters-ish scale
}

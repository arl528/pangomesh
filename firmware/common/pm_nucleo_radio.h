// PangoMesh: Nucleo-L476RG + Semtech SX1262 shield ("SX126xMB2xAS") radio setup.
// Used by the relay firmware (firmware/relay-nucleo; Arduino + RadioLib >= 7.8.1 only).
// Proven on the bench 2026-10-15: SX1262, 915-matched, crystal, 13/13 GasCap beacons.
#pragma once
#include <Arduino.h>
#include <RadioLib.h>
#include "pm_proto.h"

// SX126xMB2xAS on the Arduino header (Semtech/Mbed pin map)
#define PM_PIN_NSS      D7
#define PM_PIN_DIO1     D5
#define PM_PIN_RESET    A0
#define PM_PIN_BUSY     D3
#define PM_PIN_ANT_SW   D8     // powers the RF switch; DIO2 drives TX/RX
#define PM_PIN_FREQ_SEL A1     // analog: < ~100/4095 -> board matched for 915 MHz
#define PM_PIN_DEV_SEL  A2     // analog: low -> SX1262
#define PM_PIN_XTAL_SEL A3     // digital: low -> TCXO, high -> crystal

static SX1262 pmRadio = new Module(PM_PIN_NSS, PM_PIN_DIO1, PM_PIN_RESET, PM_PIN_BUSY);

// DIO1 fires for RX done AND for TX done: after every transmit, clear the flag
// (pmTransmit does it) or the last packet is processed twice.
static volatile bool pmRxFlag = false;
static void pmOnDio1() { pmRxFlag = true; }

static uint16_t pmUidId()
{
  uint32_t uid[3] = { HAL_GetUIDw0(), HAL_GetUIDw1(), HAL_GetUIDw2() };
  return pm_crc16((const uint8_t *)uid, sizeof(uid));
}

// Returns the RadioLib status (0 = listening). Prints PM,BOOT and PM,CFG lines.
static int pmRadioBegin(const char *role, uint16_t id, int8_t dbm)
{
  pinMode(PM_PIN_ANT_SW, OUTPUT);
  digitalWrite(PM_PIN_ANT_SW, HIGH);
  pinMode(PM_PIN_XTAL_SEL, INPUT);
  analogReadResolution(12);
  int freqSel = analogRead(PM_PIN_FREQ_SEL), devSel = analogRead(PM_PIN_DEV_SEL);
  bool tcxo = digitalRead(PM_PIN_XTAL_SEL) == LOW;
  Serial.printf("PM,BOOT,%s,%04X,fw=pangomesh-step2,shield freq_sel=%d (%s) dev_sel=%d (%s) osc=%s\r\n",
                role, id, freqSel, freqSel < 100 ? "915" : "not 915", devSel, devSel < 0x200 ? "SX1262" : "other",
                tcxo ? "TCXO" : "XTAL");

  // begin(freq MHz, bw kHz, sf, cr denom, sync (0x34 -> 0x3444 on SX126x), dBm, preamble, tcxo V, LDO)
  int st = pmRadio.begin(PM_FREQ_HZ / 1e6, PM_BW_KHZ, PM_SF, PM_CR_DENOM, 0x34, dbm, PM_PREAMBLE,
                         tcxo ? 1.7 : 0.0, false);
  if (st != RADIOLIB_ERR_NONE) {              // wrong oscillator guess: try the other one
    Serial.printf("PM,WARN,begin %d with %s, retrying\r\n", st, tcxo ? "TCXO" : "XTAL");
    st = pmRadio.begin(PM_FREQ_HZ / 1e6, PM_BW_KHZ, PM_SF, PM_CR_DENOM, 0x34, dbm, PM_PREAMBLE,
                       tcxo ? 0.0 : 1.7, false);
  }
  if (st != RADIOLIB_ERR_NONE) {
    Serial.printf("PM,ERR,radio begin %d (check the shield is seated on the Arduino header)\r\n", st);
    return st;
  }
  pmRadio.setDio2AsRfSwitch(true);
  pmRadio.setCRC(2);
  pmRadio.setRxBoostedGainMode(true);
  pmRadio.setPacketReceivedAction(pmOnDio1);
  st = pmRadio.startReceive();
  Serial.printf("PM,CFG,freq=%lu,sf=%d,bw=%d,cr=4/%d,pre=%d,sync=3444,pwr=%d,rx=%d\r\n",
                (unsigned long)PM_FREQ_HZ, PM_SF, PM_BW_KHZ, PM_CR_DENOM, PM_PREAMBLE, dbm, st);
  return st;
}

// Blocking transmit, then back to RX. Returns the RadioLib status.
static int pmTransmit(const uint8_t *f, size_t len)
{
  int st = pmRadio.transmit(f, len);
  pmRxFlag = false;                           // TX-done also fired DIO1
  pmRadio.startReceive();
  return st;
}

// Listen before talk: LoRa channel activity detection (~2 symbols, ~16 ms at SF10/BW125).
// True if another node is transmitting. The radio is back in RX afterwards.
static bool pmChannelBusy()
{
  int st = pmRadio.scanChannel();
  pmRxFlag = false;                           // CAD-done also fires DIO1
  pmRadio.startReceive();
  return st == RADIOLIB_LORA_DETECTED;
}

// Fetches a received packet if one is pending. Returns its length (0 = none / bad CRC).
static size_t pmReceive(uint8_t *buf, size_t cap, int *rssi, int *snr, bool *crcErr)
{
  *crcErr = false;
  if (!pmRxFlag) return 0;
  pmRxFlag = false;
  size_t len = pmRadio.getPacketLength();
  if (len > cap) len = cap;
  int st = pmRadio.readData(buf, len);
  *rssi = (int)pmRadio.getRSSI();
  *snr = (int)pmRadio.getSNR();
  pmRadio.startReceive();
  if (st == RADIOLIB_ERR_CRC_MISMATCH) { *crcErr = true; return 0; }
  return st == RADIOLIB_ERR_NONE ? len : 0;
}

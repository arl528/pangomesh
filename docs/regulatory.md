# Radio regulations and duty cycle

**This page is not legal advice.** It summarises the rules as we understand them and shows the airtime arithmetic. Whoever deploys PangoMesh is responsible for checking the rules that apply where they operate, with the national regulator, and for the certification status of their hardware.

## Summary

| | US tests (implemented) | Nigeria plan (not implemented) |
|---|---|---|
| Band | 902-928 MHz ISM | EU863-870 plan (863-870 MHz SRD band) |
| Channel | 916.0 MHz, one fixed channel | 869.525 MHz, one fixed channel |
| Modulation | LoRa SF10, BW 125 kHz, CR 4/5 | same |
| Transmit power | 14 dBm (firmware default) | 14 dBm planned |
| Access rule | see below | 10 % duty cycle in the 869.40-869.65 MHz sub-band |
| Status | used in bench and outdoor tests | design notes only; the firmware has only the 916 MHz build |

All PangoMesh nodes (tags, relays, gateway radio) share one channel. The radio settings are in [`firmware/common/pm_proto.h`](../firmware/common/pm_proto.h): `PM_FREQ_HZ`, `PM_SF`, `PM_BW_KHZ`, `PM_CR_DENOM`, `PM_PREAMBLE`, sync word 0x3444.

## United States: 902-928 MHz

Our tests ran at 916 MHz in the US 902-928 MHz ISM band. Unlicensed devices in this band fall under FCC Part 15. In general terms:

- **§15.247** covers frequency-hopping and digitally modulated systems, with up to 1 W conducted output. Frequency hopping needs many channels and a limit on time per channel (typically at most 0.4 s in any 20 s period, with 50 or more hopping channels). "Digital modulation" needs a 6 dB bandwidth of at least 500 kHz.
- **§15.249** covers any modulation on a fixed frequency, but with a low field-strength limit (50 mV/m at 3 m, roughly -1 dBm EIRP).

PangoMesh uses **one fixed 125 kHz channel at 14 dBm**. That is not frequency hopping, the bandwidth is below 500 kHz, and the power is above the §15.249 limit. As far as we can tell, the current configuration does not fit either rule cleanly. Our US tests were short research tests. **Anyone operating PangoMesh in the US beyond short tests should resolve this first**, for example by lowering the power to within §15.249, or by adopting a hopping or wider-band scheme. The certified radio modules (RAK3172, SX1262 shields) also have their own certification conditions.

## Nigeria and the EU863-870 plan

The first deployment is planned in Nigeria, where LoRa devices normally use the EU863-870 band plan. The plan for PangoMesh:

- mesh and tag beacons on **869.525 MHz**, BW 125 kHz, SF10 (same modulation as today);
- **14 dBm** transmit power;
- every node changes band together (tags, relays, gateway radio), with 868 MHz antennas.

The 869.40-869.65 MHz sub-band (called "g3" in the LoRaWAN regional parameters, band h1.4 in CEPT ERC Recommendation 70-03, harmonised standard ETSI EN 300 220) allows up to **500 mW e.r.p. with a 10 % duty cycle**, or polite access (listen-before-talk with adaptive frequency agility) instead of the duty-cycle limit. 869.525 MHz with BW 125 kHz sits inside it (869.4625-869.5875 MHz). 14 dBm conducted with a typical 3 dBi antenna is about 15 dBm e.r.p. (about 30 mW), far below 500 mW.

**Nigeria's own rules (Nigerian Communications Commission, NCC) have not been verified.** We could not confirm the NCC's frequency table, power limits or duty-cycle rules for this sub-band. Check them before deploying.

**868 MHz is not implemented.** The current firmware is the 916 MHz build only. The planned changes are listed in [roadmap.md](roadmap.md). The Nucleo SX1262 shields are matched for 915 MHz and lose a few dB at 868 MHz; the RAK3172 high-band module covers both.

## Airtime

LoRa time on air, from Semtech's formula (SX1276/SX1262 datasheets, AN1200.13):

```
T_sym      = 2^SF / BW
n_payload  = 8 + max( ceil( (8 PL - 4 SF + 28 + 16 CRC - 20 IH) / (4 (SF - 2 DE)) ) × (CR + 4), 0 )
T_packet   = (n_preamble + 4.25) T_sym + n_payload T_sym
```

PangoMesh: SF = 10, BW = 125 kHz, CR = 1 (4/5), preamble 8 symbols, explicit header (IH = 0), CRC on (CRC = 1), low-data-rate optimisation off (DE = 0; it is only required when T_sym > 16 ms). So T_sym = 8.192 ms, and the preamble lasts 12.25 × 8.192 = 100.4 ms.

| Frame | Payload (PL) | Payload symbols | Time on air |
|---|---|---|---|
| Tag beacon (0xA7) | 24 B | 33 | **370.7 ms** |
| Tree beacon (0xB3) | 13 B | 23 | **288.8 ms** |
| ACK (0xB2) | 9 B | 18 | **247.8 ms** |
| DATA (0xB1), 1 beacon | 11 + 28 + 2 = 41 B | 53 | **534.5 ms** |
| DATA, 2 beacons | 69 B | 78 | 739.3 ms |
| DATA, 3 beacons | 97 B | 108 | 985.1 ms |
| DATA, 4 beacons | 125 B | 138 | 1,230.8 ms |
| DATA, 8 beacons (maximum) | 237 B | 248 | 2,132.0 ms |

DATA frame length = 11 B header + 28 B per relayed beacon + 2 B CRC (`pm_data_len` in `pm_proto.h`). Frame layouts: [mesh-protocol.md](mesh-protocol.md), [beacon-format.md](beacon-format.md).

## Duty-cycle arithmetic

Duty cycle = transmit time per hour / 3,600 s, per device. The figures below are the share of a 10 % budget each node would use at 869.525 MHz with today's timing.

**Gateway radio**

| Traffic | Per hour | Duty cycle |
|---|---|---|
| Tree beacon every ~60 s (normal) | 60 × 288.8 ms = 17.3 s | 0.48 % |
| Tree beacon every ~10.5 s (first hour after boot, relay siting) | ~343 × 288.8 ms = 99 s | 2.75 % |
| ACK per DATA frame received | 247.8 ms each | 0.41 % per tag at 1 beacon/min (one DATA frame per beacon) |

**Relay** (one beacon per DATA frame, the usual case because tag beacons arrive at random times)

| Tags heard (1 beacon/min each) | Normal hour | During the gateway's fast hour |
|---|---|---|
| 1 | 1.4 % | 3.6 % |
| 5 | 4.9 % | 7.2 % |
| 10 | 9.4 % | 11.7 % (over 10 %) |

These include the relay's own beacon rebroadcast (once per wave) and one DATA frame per beacon. Add 0.41 % per tag for the ACKs it sends to a child relay, the child's traffic again if it forwards for another relay, and retries when ACKs are lost. Batching helps: a 2-beacon frame costs 739 ms instead of 2 × 535 ms.

**Tag**: one 370.7 ms beacon every 60 s = 0.62 %; every 120 s = 0.31 %.

Consequences for an 868 MHz port:

- Tags and the gateway are well within 10 %.
- A relay that hears about 8-10 tags beaconing every minute, or that forwards for other relays, approaches or exceeds 10 %. The 868 port needs a duty-cycle guard in the relay (count airtime per hour and hold frames in the queue when the budget is used), or longer tag beacon intervals, or more batching.
- The fast siting beacon (every 10 s for one hour) uses 2.75 % at the gateway and adds the same to every relay rebroadcasting it.

## Channel access

- **Relays** do channel activity detection (CAD) before each DATA frame: if a LoRa preamble is on air, they back off 0.3-1.5 s and try again. Tree-beacon rebroadcasts and ACKs are sent without CAD, after a random delay (0.5-3 s for rebroadcasts, 100 ms for ACKs).
- **The gateway radio does no listen-before-talk.** It sends its tree beacon on a timer (with random jitter) and its ACKs 100 ms after a DATA frame.
- **Tags** in the example implementation send without listening first.

So PangoMesh relies on the duty-cycle limit, not on polite access, in the EU868 sub-band. At 868 MHz every node must stay under 10 % on its own.

# Iridium setup (RockBLOCK 9704)

The gateway sends its data by satellite with a **RockBLOCK 9704** modem from Ground Control. The 9704 uses Iridium's IMT service (Iridium Messaging Transport). Messages go from the modem through the Iridium network to **Cloudloop**, Ground Control's data platform, which forwards them to the PangoMesh server by HTTP webhook.

```
Pi --USB--> RockBLOCK 9704 --Iridium IMT--> Cloudloop --HTTP webhook--> PangoMesh server
```

Facts on this page come from our tests in November 2026. Plans, prices and console menus change: check Ground Control's current documentation.

## 1. Account and activation

1. Buy the RockBLOCK 9704 and an IMT plan from Ground Control. You pay a monthly line fee per modem plus prepaid data ([../costs.md](../costs.md)).
2. In the Ground Control / Cloudloop console, the modem appears as a "Thing". Activate it on the plan. It must be "active on a plan" before it can send.
3. Make sure the plan includes the **RAW topic (244)**. PangoMesh sends on that topic (`RockBlock9704.RAW_TOPIC`). A send on a topic the modem does not have silently does nothing.
4. Create the HTTP destination for your server and route the Thing's messages to it ([server.md, section 6](server.md#6-receiving-messages-cloudloop-webhook)).

Keep your account details, the modem's IMEI and the Thing id out of any public repository.

## 2. Hardware

- RockBLOCK 9704 (SMA antenna version) on a USB port of the Pi. Its USB serial chip is an FTDI; it appears as `/dev/ttyUSB*` and under `/dev/serial/by-id/usb-FTDI...`.
- Iridium antenna with an **open view of the sky**, pointing up. Roof edges, walls and dense canopy block it. In our tests, a partly blocked sky gave 0 bars most of the time, with passes of 1-4 bars lasting 1-3 min and gaps of up to about 12 min.
- Power: the 9704 draws current peaks when it transmits. A weak supply caused Pi reboots in one test. In the gateway, the 9704 gets its 5 V from the main converter, not from the Pi's USB port ([build/gateway.md](../build/gateway.md)).

## 3. Python library

Ground Control's `rockblock9704` package, installed in the gateway venv ([gateway-pi.md, step 3](gateway-pi.md#3-packages-and-python-environment)). Version 1.1.2 was tested (modem firmware 1.6.0).

## 4. Bench check (sends nothing)

[`rb_check.py`](../../gateway/rb_check.py) prints the port, IMEI, serial number, hardware and firmware versions, SIM state, board temperature and signal. It uses no airtime.

```sh
cd ~/pangomesh
venv/bin/python rb_check.py                 # first /dev/ttyUSB* or /dev/ttyACM*
venv/bin/python rb_check.py /dev/ttyUSB0 --watch 300    # signal every 10 s for 5 min
```

Signal is in bars, 0 to 5. Indoors it is normally 0.

`rb_check.py` and `rb_send_test.py` take the first `ttyUSB*`/`ttyACM*` port when you give none; `rb_provision.py` defaults to `/dev/ttyUSB0`. If something else is plugged into the Pi's USB (for example a tag), pass the 9704's port explicitly: `ls -l /dev/serial/by-id/` shows which one is the FTDI.

## 5. Provisioning (once, after activation)

After activation the modem must receive its service configuration (the list of topics it may use) over the air. This needs a clear sky. Ground Control says 10-30 min; in our case the topics arrived 22 min after the Pi booted, of which only about 4.5 min had at least 1 bar. It is a one-time step; it repeats only if the plan changes.

[`rb_provision.py`](../../gateway/rb_provision.py) asks the modem to resynchronise its configuration and waits until it reports topics (`topicCount > 0`). It sends no message.

```sh
venv/bin/python rb_provision.py /dev/ttyUSB0 --minutes 30
#   RB,SIGNAL,... every 30 s
#   RB,PROVISIONING,... for every report from the modem
#   RB,READY,topics=N  -> done (exit 0)
```

`--no-resync` waits without asking for a resync.

## 6. One test message

[`rb_send_test.py`](../../gateway/rb_send_test.py) waits for provisioning and signal, then sends **one** short text message ("PANGOMESH TEST 1 <time>", about 40 B) and stops after the first success. It logs to `~/pangomesh/rb_send_test.log`.

```sh
venv/bin/python rb_send_test.py /dev/ttyUSB0 --minutes 45 --tries 5
```

| Verdict | Meaning |
|---|---|
| `SENT` | The modem reported the message gone. Check the Cloudloop console (Data, Messages) and your server. |
| `NO_TOPICS_WITH_SIGNAL` | Good sky for 10+ min, but no topic was provisioned: a plan or account problem. Contact Ground Control. |
| `PROVISIONED_BUT_SEND_FAILED` | Topics present, but every try failed. Retry with a better sky. |
| `NO_SIGNAL` | Antenna or sky problem. Move the antenna. |

The test message is plain text, not a PangoMesh uplink, so the server stores it raw with a decode error. That is expected.

In our first test, the send itself took 4 s once the modem had 2 bars, and the message was in Cloudloop the same second.

## 7. How the gateway sends

[`pm_gateway.py`](../../gateway/pm_gateway.py) (`send_iridium`) does this every cycle:

1. **Find the port** at every start: the first `/dev/serial/by-id/usb-FTDI*` device, else the first `/dev/ttyUSB*`; never `ttyACM*`. The modem once moved from `ttyUSB0` to `ttyUSB1`, and once a tag plugged into the Pi's USB was picked instead and the 9704's C library crashed.
2. **Asynchronous send** on the RAW topic (`send_message_async`). The modem queues the message (up to 99 messages, each kept up to 7 days) and sends it at the next satellite pass. Two events matter:
   - **accepted**: the modem holds the message (logged as `accepted=True`);
   - **complete**: the modem reports the message sent, with status 1 = OK (`SENT`) or failed.
3. **Wait** for "complete" up to `--wait` seconds, cut so that the Pi sends `BYE` before the radio's 5 min power cut. Most sends in the outdoor test completed 10-17 s after the start.
4. **Result**: `SENT` marks the records as sent. `KEPT` (not accepted, failed or timed out) leaves them unsent; they go in the next message. Nothing is lost, but the next message is larger.

**`--handoff N`** stops waiting N seconds after "accepted" and marks the records as sent (`HANDED`). The modem finishes the send on its own **only if it stays powered**. In a bench test with `--handoff 0`, a message reached Cloudloop 11 s after the Pi had already closed the port. In the current gateway the 9704 is switched off with the Pi, so `--handoff` is not used in the field: a handed message would be lost if the power goes before the send completes.

### Rules learned the hard way

- **Never call `resync_service_config()` in the cycle.** Once it made the 9704 restart and re-enumerate on USB (`ttyUSB0` to `ttyUSB1`), and the session hung on the dead port. Use it only in `rb_provision.py`.
- **Do not combine a completion callback with the blocking `send_message()`.** Registering `set_mo_message_complete_callback` replaces the library's own completion tracking, so `send_message()` then returns False even when the message went out. Use either the callback status or the blocking call. `pm_gateway.py` uses the asynchronous send and the callbacks only.
- Wait at least 100 ms after `begin()` before the first send (Ground Control's advice; the scripts wait 0.5 s).
- Waiting for a satellite costs far more energy than sending. Put the antenna where it sees the most sky.

## 8. Cloudloop delivery

Configure an HTTP destination that posts to `https://<your server>/ingest/cloudloop/<secret token>` ([server.md, section 6](server.md#6-receiving-messages-cloudloop-webhook)). Cloudloop retries a failed delivery for about 12 h. Every one of the 17 messages of the November outdoor test arrived by webhook.

The alternative is to poll the Cloudloop Data API with an API token ([server.md, section 7](server.md#7-receiving-messages-cloudloop-api-poller-untested)). The poller is written but untested.

## 9. Costs

Billing counts the payload bytes, with a **minimum of 25 B per message**, plus a monthly line fee per modem. In November 2026 prepaid data cost about $0.45 per 1,000 B in the smallest pack. Formulas and examples: [../costs.md](../costs.md).

Practical consequences:

- Dry runs (no `IRIDIUM` file) cost nothing. Bench records left unsent are sent with the first real message; clear them first if you do not want them ([gateway-pi.md, step 10](gateway-pi.md#10-enabling-iridium)).
- Each message is capped at `--budget` bytes (default 5000 B, about $2.30).
- The gateway sends nothing when no new record is waiting, except on the installation check after a battery plug-in.

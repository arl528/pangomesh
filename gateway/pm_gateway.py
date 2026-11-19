#!/usr/bin/env python3
"""PangoMesh gateway collector (runs on the Pi each time the RAK3172 powers it on).

One cycle:
  1. ST    -> gateway id and clock (the RAK keeps UTC once it got TIME; the Pi has no RTC)
  2. DUMP  -> every buffered tag record (PM,TAG,<idx>,... lines, then PM,DUMPEND)
  3. store -> SQLite ~/pangomesh/data/pangomesh.db (records survive the Pi powering off)
  4. CLR,<last idx> on the RAK, only after the SQLite commit
  5. uplink: pack every record not yet reported, oldest first, up to --budget bytes (pm_uplink v3 = v2 + relay list;
     --format 1 for the old full records) and send it over Iridium (--iridium), or write it to ~/pangomesh/outbox/ (dry run).
     The 9704 port is found automatically (it moved ttyUSB0 -> ttyUSB1 once). Never resync_service_config().
     Send = send_message_async on the RAW topic: logs 'accepted' (the modem holds the message) and
     'complete' (gone over the satellite). --handoff N: stop waiting N s after 'accepted' (the 9704 must
     stay powered to finish on its own).
  6. BYE (--bye): the RAK cuts the Pi power 20 s later; then `sudo shutdown -h now`
     belongs in the systemd unit, not here.

Installation check (first cycle after the batteries are plugged in): the RAK lost its clock (utc=0), so its
clock is its uptime; utc=0 and clock < 600 s = fresh power-up. That cycle always sends (a 9 B + 5 B/relay 'gateway alive'
message when no tag record is waiting) and shows the result on the Pi's green ACT LED:
  fast blink = sending, solid = Iridium confirmed the send, slow blink (1 s) = not sent (kept for next hour).
The result stays up to 60 s, then BYE.
Relays: every cycle asks the RAK which relays it heard (RL; their rebroadcast of its beacon) and puts the list in
the message (uplink v3; v2 when the RAK firmware has no RL). On the installation cycle the Pi first waits until
the RAK has been up 75 s (relays already on answer the RAK beacon, sent at boot + 3 s and every ~10 s in its first hour, within 3 s:
two chances), and the red PWR LED then flashes once per relay heard in the last 5 min (off = none), repeated. Needs 99-pangomesh-leds.rules (LED files writable by group gpio);
without it the LED is left alone. --install-test forces the check (bench).

  ~/pangomesh/venv/bin/python pm_gateway.py [--iridium] [--bye] [--time UNIX] [--format 1|2] [--handoff S]
"""
import argparse
import glob
import os
import re
import sqlite3
import sys
import threading
import time

import serial

import pm_uplink

HOME = os.path.expanduser("~/pangomesh")
DB = os.path.join(HOME, "data", "pangomesh.db")
OUTBOX = os.path.join(HOME, "outbox")
LOG = os.path.join(HOME, "gateway_cycles.log")
DUP_WINDOW_S = 300  # same tag + seq within 5 min = same beacon

TAG_RE = re.compile(r"PM,TAG,(\d+),([0-9A-F]{4}),(\d+),(-?\d+),(-?\d+),(-?\d+),(\d+),(\w+),(-?\d+),(-?\d+),(\d+),(new|dup),(\d+)")
ST_RE = re.compile(r"PM,ST,gateway=([0-9A-F]{4}),clock=(\d+),utc=(\d)")
END_RE = re.compile(r"PM,DUMPEND,(\d+),(\d+)")
RELAY_RE = re.compile(r"PM,RELAY,([0-9A-F]{4}),(\d+),(-?\d+),(\d+),(\d+),(\d+)")
RLEND_RE = re.compile(r"PM,RLEND,\d+|PM,\?,RL$")

INSTALL_UPTIME_S = 600   # RAK up less than this (and no UTC) = first cycle after the batteries went in
INSTALL_WAIT_S = 180     # shorter send wait on that cycle, so a failure still shows on the LED
INSTALL_MIN_SHOW_S = 30  # the send wait is cut so the result shows at least this long before the BYE deadline
INSTALL_MIN_WAIT_S = 60  # ... but the send always gets at least this long
INSTALL_SHOW_S = 60      # how long the result stays on the LED
RAK_LAST_BYE_S = 265     # BYE by this RAK uptime: power cut 20 s later, before the RAK's own 300 s cut
INSTALL_RELAY_UPTIME_S = 75   # read the relay list once the RAK has been up this long (2 beacon rounds)
RELAY_RECENT_S = 300     # a relay counts as 'heard now' (red LED) if heard in the last 5 min


class Led:
    """A Pi LED (green ACT or red PWR). Every call is a no-op when the LED files are not writable."""
    def __init__(self, name="ACT", default_trigger="mmc0"):
        self.d = os.path.join("/sys/class/leds", name)
        self.default_trigger = default_trigger
        self.ok = all(os.access(os.path.join(self.d, f), os.W_OK) for f in ("brightness", "trigger"))
        self._stop = None

    def _w(self, f, v):
        try:
            with open(os.path.join(self.d, f), "w") as fh:
                fh.write(str(v))
        except OSError:
            pass

    def _halt(self):
        if self._stop:
            self._stop.set()
            self._t.join()
            self._stop = None

    def on(self):
        if not self.ok:
            return
        self._halt()
        self._w("trigger", "none")
        self._w("brightness", 1)

    def blink(self, half_period_s):
        if not self.ok:
            return
        self._halt()
        self._w("trigger", "none")
        stop = self._stop = threading.Event()

        def run():
            lit = 0
            while not stop.is_set():
                lit ^= 1
                self._w("brightness", lit)
                stop.wait(half_period_s)
        self._t = threading.Thread(target=run, daemon=True)
        self._t.start()

    def count(self, n):
        """n flashes (0.3 s on / 0.3 s off), 1.5 s pause, repeated; n = 0: off."""
        if not self.ok:
            return
        self._halt()
        self._w("trigger", "none")
        self._w("brightness", 0)
        if n <= 0:
            return
        stop = self._stop = threading.Event()

        def run():
            while not stop.is_set():
                for _ in range(n):
                    self._w("brightness", 1)
                    if stop.wait(0.3):
                        break
                    self._w("brightness", 0)
                    if stop.wait(0.3):
                        break
                stop.wait(1.5)
        self._t = threading.Thread(target=run, daemon=True)
        self._t.start()

    def release(self):
        if not self.ok:
            return
        self._halt()
        self._w("trigger", self.default_trigger)   # back to the default (ACT: SD card activity, PWR: on)


def log(msg):
    line = f"{time.strftime('%Y-%m-%d %H:%M:%S')} {msg}"
    print(line, flush=True)
    with open(LOG, "a") as f:
        f.write(line + "\n")


class RakSilent(Exception):
    pass


class Rak:
    def __init__(self, port):
        self.s = serial.Serial(port, 115200, timeout=0.2)
        self.buf = b""

    def cmd(self, text):
        self.s.write((text + "\r\n").encode())

    def lines(self, until_re, timeout):
        """Yield lines until one matches until_re (returned last) or timeout."""
        t_end = time.time() + timeout
        while time.time() < t_end:
            self.buf += self.s.read(512)
            while b"\n" in self.buf:
                raw, self.buf = self.buf.split(b"\n", 1)
                line = raw.decode(errors="replace").strip()
                if line:
                    yield line
                    if until_re.search(line):
                        return
        raise TimeoutError(f"no {until_re.pattern} within {timeout} s")


def db_open():
    os.makedirs(os.path.dirname(DB), exist_ok=True)
    db = sqlite3.connect(DB)
    db.executescript("""
    CREATE TABLE IF NOT EXISTS records (
      id INTEGER PRIMARY KEY, gateway TEXT, tag TEXT, seq INTEGER, lat INTEGER, lon INTEGER, alt INTEGER,
      vbat INTEGER, via TEXT, rssi INTEGER, snr INTEGER, hops INTEGER,
      heard_gw_clock INTEGER, clock_is_utc INTEGER, stored_pi_time INTEGER, sent_msg INTEGER);
    CREATE INDEX IF NOT EXISTS rec_tag_seq ON records(tag, seq);
    CREATE TABLE IF NOT EXISTS uplinks (
      id INTEGER PRIMARY KEY, created_pi_time INTEGER, pack_time INTEGER, n INTEGER, bytes INTEGER,
      status TEXT, detail TEXT);
    CREATE TABLE IF NOT EXISTS relays_seen (
      id INTEGER PRIMARY KEY, pi_time INTEGER, gw_clock INTEGER, clock_is_utc INTEGER, relay TEXT, hops INTEGER,
      rssi INTEGER, age_s INTEGER, n_bcn INTEGER, n_data INTEGER);
    """)
    return db


def collect(rak, db):
    gw, clock, is_utc = None, None, None
    for attempt in range(3):                  # the first bytes after opening the port can be lost
        rak.cmd("")
        rak.cmd("ST")
        try:
            for line in rak.lines(ST_RE, 4):
                m = ST_RE.search(line)
                if m:
                    global LAST_ST_MONO
                    gw, clock, is_utc = m.group(1), int(m.group(2)), int(m.group(3))
                    LAST_ST_MONO = time.monotonic()
            break
        except TimeoutError:
            continue
    if gw is None:
        raise RakSilent("the RAK3172 did not answer ST 3 times: check its power and UART wires")
    rak.cmd("DUMP")
    rows, last_idx = {}, 0
    for line in rak.lines(END_RE, 20):
        m = TAG_RE.search(line)
        if m:
            g = m.groups()
            rows[int(g[0])] = g  # live lines may repeat a record: keyed by ring index
        e = END_RE.search(line)
        if e:
            last_idx = int(e.group(2))
    new = 0
    for idx, g in sorted(rows.items()):
        tag, seq, age = g[1], int(g[2]), int(g[10])
        heard = clock - age
        dup = db.execute("SELECT 1 FROM records WHERE tag=? AND seq=? AND clock_is_utc=? AND ABS(heard_gw_clock-?)<?",
                         (tag, seq, is_utc, heard, DUP_WINDOW_S)).fetchone()
        if dup:
            continue
        db.execute("INSERT INTO records (gateway,tag,seq,lat,lon,alt,vbat,via,rssi,snr,hops,heard_gw_clock,"
                   "clock_is_utc,stored_pi_time) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                   (gw, tag, seq, int(g[3]), int(g[4]), int(g[5]), int(g[6]), g[7], int(g[8]), int(g[9]),
                    int(g[12]), heard, is_utc, int(time.time())))
        new += 1
    db.commit()
    if last_idx:
        rak.cmd(f"CLR,{last_idx}")
    log(f"collect gateway={gw} clock={clock} utc={is_utc} dumped={len(rows)} stored_new={new} clr={last_idx}")
    return gw, clock, is_utc


LAST_ST_MONO = None      # time.monotonic() when collect() parsed the ST line


def pi_power_on_s():
    """Seconds since the RAK switched the Pi on: kernel uptime + ~5 s (power-on to kernel start), conservative.
    None when the Pi has been up > 10 min: it was not just woken, so no 300 s window is running (bench, after
    maintenance)."""
    try:
        with open("/proc/uptime") as f:
            up = float(f.read().split()[0])
    except (OSError, ValueError, IndexError):
        return 60.0                    # unknown: assume the usual start of a cycle
    return up + 5 if up < 600 else None


def _bye(rak, note):
    try:
        rak.cmd("BYE")
        log(note)
    except Exception as e:            # the RAK still cuts the power 300 s after the wake
        log(f"BYE could not be written ({type(e).__name__}: {e})")


def read_relays(rak):
    """Relays the gateway radio heard since it booted (RL). None when its firmware has no RL (older build)."""
    rak.cmd("RL")
    out = []
    try:
        for line in rak.lines(RLEND_RE, 3):
            m = RELAY_RE.search(line)
            if m:
                out.append(dict(id=int(m.group(1), 16), hops=int(m.group(2)), rssi=int(m.group(3)),
                                age_s=int(m.group(4)), n_bcn=int(m.group(5)), n_data=int(m.group(6))))
            elif line.startswith("PM,?,RL"):
                return None
    except TimeoutError:
        if out:
            log("relays: RL list without its end line (timeout): using the relays received")
            return out
        return None
    return out


def build_uplink(db, gw, clock, is_utc, budget, version=pm_uplink.VERSION, relays=None):
    """Returns (ids of the records this message reports, message bytes). version 2 + a relay list = v3."""
    if version == 2 and relays is not None:
        version = 3
    if version == 1:
        rows = db.execute("SELECT id,tag,seq,lat,lon,alt,vbat,via,rssi,hops,heard_gw_clock,clock_is_utc FROM records "
                          "WHERE sent_msg IS NULL ORDER BY id LIMIT ?",
                          (pm_uplink.max_records(budget, 1),)).fetchall()
        covered, chosen = [r[0] for r in rows], rows
    else:
        # v2: every unsent record (the RAK already keeps at most one per tag every RATE minutes), oldest first,
        # capped by the message budget; what does not fit goes in the next message.
        rows = db.execute("SELECT id,tag,seq,lat,lon,alt,vbat,via,rssi,hops,heard_gw_clock,clock_is_utc FROM records "
                          "WHERE sent_msg IS NULL ORDER BY clock_is_utc, heard_gw_clock, id LIMIT ?",
                          (pm_uplink.max_records(budget, version, len(relays or [])),)).fetchall()
        chosen = rows
        covered = [r[0] for r in rows]
    recs = []
    for (_id, tag, seq, lat, lon, alt, vbat, via, rssi, hops, heard, rec_utc) in chosen:
        age = clock - heard if rec_utc == is_utc else 0
        recs.append(dict(tag=int(tag, 16), seq=seq, lat=lat, lon=lon, alt=alt, vbat=vbat, age=age,
                         via=None if via == "GATE" else int(via, 16), rssi=rssi, hops=hops))
    msg = pm_uplink.pack(int(gw, 16), clock if is_utc else 0, recs, version, relays) if recs else b""
    return covered, msg


def find_9704(preferred=None):
    """The 9704's USB serial chip is an FTDI FT230X; it re-enumerated once (ttyUSB0 -> ttyUSB1).
    Match it by its by-id name: a tag plugged into the Pi (ttyACM*, 'Tlera_Corporation_Cricket') once
    got picked instead and the RockBLOCK C library segfaulted on it (2026-11-16)."""
    if preferred and preferred != "auto" and os.path.exists(preferred):
        return preferred
    ftdi = sorted(glob.glob("/dev/serial/by-id/usb-FTDI*"))
    if ftdi:
        return os.path.realpath(ftdi[0])
    ports = sorted(glob.glob("/dev/ttyUSB*"))       # never ttyACM*: that is a tag or another board
    return ports[0] if ports else None


def send_iridium(msg, port, wait_s, handoff_s=None):
    """Async send on the RAW topic. Returns (status, detail): status 'sent' (modem reported the message gone),
    'handed' (accepted by the modem, Pi stopped waiting: --handoff), 'kept' (not accepted / failed / timeout).
    No signal wait before handing over: the modem queues the message and sends at the next pass."""
    from rockblock9704 import RockBlock9704
    port = find_9704(port)
    if not port:
        return "kept", "no 9704 serial port"
    rb = RockBlock9704()
    ev = {}
    rb.set_mo_message_started_callback(lambda mid: ev.update(accepted=time.time(), id=mid))
    rb.set_mo_message_complete_callback(lambda mid, st: ev.update(done=time.time(), status=st))
    rb.set_constellation_state_callback(lambda *a: None)
    rb.set_message_provisioning_callback(lambda *a: None)
    if not rb.begin(port):
        return "kept", f"9704 begin failed on {port}"
    t0 = time.time()
    try:
        time.sleep(0.5)                                   # Ground Control: >= 100 ms after begin
        if not rb.send_message_async(msg, RockBlock9704.RAW_TOPIC):
            return "kept", "send_message_async refused"
        log(f"iridium: {len(msg)} B handed to send_message_async on {port}")
        max_sig, next_sig = 0, 0
        while time.time() - t0 < wait_s:
            rb.poll()
            now = time.time()
            if now >= next_sig:
                sig = rb.get_signal() or 0
                max_sig = max(max_sig, sig)
                next_sig = now + 30
                log(f"iridium: signal {sig}, accepted={'accepted' in ev}, t={now - t0:.0f} s")
            if "done" in ev:
                ok = ev["status"] == 1
                return ("sent" if ok else "kept"), (f"status={ev['status']} id={ev.get('id')} "
                        f"accepted_after={ev.get('accepted', now) - t0:.1f}s done_after={ev['done'] - t0:.1f}s "
                        f"max_signal={max_sig}")
            if handoff_s is not None and "accepted" in ev and now - ev["accepted"] >= handoff_s:
                return "handed", (f"id={ev.get('id')} accepted_after={ev['accepted'] - t0:.1f}s, "
                                  f"left to the modem after {handoff_s}s, max_signal={max_sig}")
            time.sleep(0.2)
        return "kept", (f"timeout {wait_s}s, accepted={'accepted' in ev}, max_signal={max_sig}")
    finally:
        rb.end()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rak", default="/dev/serial0")
    ap.add_argument("--rb", default="auto", help="9704 port (default: auto, the FTDI device in /dev/serial/by-id, else the first /dev/ttyUSB*)")
    ap.add_argument("--iridium", action="store_true", help="really send (default: dry run to outbox/)")
    ap.add_argument("--wait", type=int, default=240, help="max s to wait for the send (RAK cuts power at 300 s)")
    ap.add_argument("--handoff", type=int, help="stop waiting N s after the modem accepted the message")
    ap.add_argument("--format", type=int, default=pm_uplink.VERSION, choices=(1, 2))
    ap.add_argument("--budget", type=int, default=5000, help="max bytes per Iridium message")
    ap.add_argument("--time", type=int, help="send TIME,<unix> to the RAK first (bench: a trusted computer's clock)")
    ap.add_argument("--bye", action="store_true")
    ap.add_argument("--pion", action="store_true", help="tell the RAK to keep the Pi on (bench, HOLD file)")
    ap.add_argument("--period", type=int, help="RAK wake period in minutes (resent every cycle: survives RAK resets)")
    ap.add_argument("--rate", type=int, help="RAK: at most one stored record per tag every N minutes")
    ap.add_argument("--set-clock", action="store_true",
                    help="set the Pi clock from the RAK UTC (no RTC, no internet); needs passwordless sudo for date")
    ap.add_argument("--install-test", action="store_true",
                    help="run the installation check (always send, LED result) even if the RAK was not just powered")
    a = ap.parse_args()

    os.makedirs(OUTBOX, exist_ok=True)
    db = db_open()
    rak = Rak(a.rak)
    if a.pion:
        rak.cmd("PION")
        time.sleep(0.3)
    if a.period:
        rak.cmd(f"PERIOD,{a.period}")
        time.sleep(0.3)
    if a.rate is not None:
        rak.cmd(f"RATE,{a.rate}")
        time.sleep(0.3)
    if a.time:
        rak.cmd(f"TIME,{a.time}")
        time.sleep(0.5)
    try:
        gw, clock, is_utc = collect(rak, db)
    except Exception as e:             # RakSilent, TimeoutError, a serial error...
        if a.bye:                      # BYE first (a full disk must not stop it), then log
            _bye(rak, "BYE sent after error")
        log(f"ERROR {type(e).__name__}: {e}; records already in SQLite are kept, nothing sent this cycle")
        return 2
    t_st = LAST_ST_MONO                # when the RAK printed `clock` (before the DUMP)
    rak_up = lambda: clock + (time.monotonic() - t_st)    # RAK uptime estimate (meaningful when utc=0)
    install = a.install_test or (not is_utc and clock < INSTALL_UPTIME_S)
    led = Led() if install else None
    red = None
    rc = 0
    try:
        if a.set_clock and is_utc and abs(time.time() - clock) > 60:
            r = os.system(f"sudo -n /usr/bin/date -u -s @{clock} >/dev/null 2>&1")
            log(f"Pi clock set from the gateway UTC ({clock}): {'ok' if r == 0 else 'not allowed (no sudo rule), skipped'}")
        if install:
            log(f"installation check: RAK up {clock} s, utc={is_utc}; LED "
                f"{'in use' if led.ok else 'not writable (install 99-pangomesh-leds.rules), skipped'}")
            if not is_utc:
                wait = INSTALL_RELAY_UPTIME_S - rak_up()
                if wait > 0:
                    log(f"installation check: waiting {wait:.0f} s for the relays to answer the gateway beacon")
                    time.sleep(wait)

        rl_clock = clock + int(time.monotonic() - t_st)   # gateway clock when RL is asked (ages count from here)
        relays = read_relays(rak)
        if relays is None:
            log("relays: no relay list from the RAK (older firmware or no answer): message stays v2")
        else:
            db.executemany("INSERT INTO relays_seen (pi_time,gw_clock,clock_is_utc,relay,hops,rssi,age_s,n_bcn,n_data)"
                           " VALUES (?,?,?,?,?,?,?,?,?)",
                           [(int(time.time()), rl_clock, is_utc, f"{r['id']:04X}", r["hops"], r["rssi"], r["age_s"],
                             r["n_bcn"], r["n_data"]) for r in relays])
            db.commit()
            log("relays: " + (", ".join(f"{r['id']:04X} hops={r['hops']} rssi={r['rssi']} age={r['age_s']}s"
                                        for r in relays) or "none heard since the RAK booted"))
            n_now = sum(1 for r in relays if r["age_s"] < RELAY_RECENT_S)     # ages as of RL (now)
            # message ages count back from the pack time (= the ST clock, taken before RL): heard time =
            # rl_clock - age, so age at pack time = age - (rl_clock - clock), never below 0
            relays = [dict(r, age_s=max(0, r["age_s"] - (rl_clock - clock))) for r in relays][:pm_uplink.MAX_RELAYS3]
            if install:
                red = Led("PWR", "default-on")
                red.count(n_now)
                log(f"installation check: {n_now} relay(s) heard in the last {RELAY_RECENT_S // 60} min "
                    f"(red LED: {n_now} flash(es) per round{', off' if not n_now else ''})")

        ids, msg = build_uplink(db, gw, clock, is_utc, a.budget, a.format, relays if a.format == 2 else None)
        if not ids and install:                # 'gateway alive', no records (v3 still carries the relays)
            if a.format == 2 and relays is not None:
                msg = pm_uplink.pack(int(gw, 16), clock if is_utc else 0, [], 3, relays)
            else:
                msg = pm_uplink.pack(int(gw, 16), clock if is_utc else 0, [], a.format)
        if msg:
            cur = db.execute("INSERT INTO uplinks (created_pi_time,pack_time,n,bytes,status) VALUES (?,?,?,?,?)",
                             (int(time.time()), clock if is_utc else 0, len(ids), len(msg), "pending"))
            up_id = cur.lastrowid
            db.commit()
            path = os.path.join(OUTBOX, f"uplink_{up_id:05d}.bin")
            with open(path, "wb") as f:
                f.write(msg)
            wait = a.wait
            on_s = pi_power_on_s()
            if a.bye and not a.install_test and on_s is not None:   # inside the RAK's 300 s: BYE by ~265 s
                wait = min(wait, RAK_LAST_BYE_S - 10 - on_s)
            if install:
                led.blink(0.1)
                wait = min(wait, INSTALL_WAIT_S)
                if a.bye and not a.install_test:   # leave time to show the result before the BYE deadline
                    wait = max(INSTALL_MIN_WAIT_S, min(wait, RAK_LAST_BYE_S - INSTALL_MIN_SHOW_S - 15 - rak_up()))
                    wait = min(wait, RAK_LAST_BYE_S - 15 - rak_up())   # the deadline always wins
            if wait < 10:
                status, detail = "kept", f"no time left before the BYE deadline (wait {wait:.0f} s)"
            elif a.iridium:
                status, detail = send_iridium(msg, a.rb, int(wait), a.handoff)
            else:
                status, detail = "kept", "dry run"
            if install:
                led.on() if status == "sent" else led.blink(1.0)
            db.execute("UPDATE uplinks SET status=?, detail=? WHERE id=?", (status, detail, up_id))
            if status in ("sent", "handed"):
                db.executemany("UPDATE records SET sent_msg=? WHERE id=?", [(up_id, i) for i in ids])
            db.commit()
            log(f"uplink #{up_id}: v{msg[1]}, covers {len(ids)} records, {len(msg)} B, {status.upper()} ({detail}), {path}")
        else:
            log("uplink: nothing new to send")

        if install:
            hold = INSTALL_SHOW_S
            if a.bye and not a.install_test:   # keep the BYE (and the halt after it) inside the RAK's 5 min window
                hold = max(0, min(hold, RAK_LAST_BYE_S - rak_up()))
            log(f"installation check: LED result shown for {hold:.0f} s")
            time.sleep(hold)
    except Exception as e:
        log(f"ERROR {type(e).__name__}: {e} (after collecting: records are in SQLite and go next cycle)")
        rc = 3
    finally:
        for x in (led, red):
            if x:
                try:
                    x.release()
                except Exception:
                    pass
        if a.bye:
            _bye(rak, "BYE sent: the RAK cuts the Pi power in 20 s" if rc == 0 else "BYE sent after error")
    return rc


if __name__ == "__main__":
    sys.exit(main())

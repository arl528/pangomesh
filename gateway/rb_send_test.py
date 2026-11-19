#!/usr/bin/env python3
"""Outdoor Iridium test: wait for IMT provisioning, then send ONE small test message (~40 B airtime).

  ~/pangomesh/venv/bin/python rb_send_test.py [port] [--minutes 45] [--tries 5]

Ground Control: the modem must be "active on a plan" and provisioned for the Cloudloop RAW topic
(244); after activation it needs a clear sky for 10-30+ min to pick up its provisioning.

Run log (also printed): ~/pangomesh/rb_send_test.log
  RB,SIGNAL   every 30 s
  RB,PROV     every provisioning report from the modem (topicCount > 0 = ready)
  RB,SEND / RB,RESULT per attempt
Verdict at the end:
  SENT                       -> check Cloudloop Data > Messages (your Thing)
  NO_TOPICS_WITH_SIGNAL      -> good sky, but the plan gives no topic: Cloudloop/plan problem (account side)
  NO_SIGNAL                  -> antenna/sky problem
"""
import os
import sys
import time

from rockblock9704 import RockBlock9704

LOG = os.path.expanduser("~/pangomesh/rb_send_test.log")
st = {"topics": 0, "prov_reports": 0, "max_sig": 0, "sig_minutes": 0.0}


def out(line):
    line = f"{time.strftime('%Y-%m-%d %H:%M:%S')} {line}"
    print(line, flush=True)
    with open(LOG, "a") as f:
        f.write(line + "\n")


def on_prov(p):
    st["prov_reports"] += 1
    if isinstance(p, dict) and p.get("provisioningSet"):
        st["topics"] = p.get("topicCount") or 0
    out(f"RB,PROV,{p}")


def arg(name, default):
    return type(default)(sys.argv[sys.argv.index(name) + 1]) if name in sys.argv else default


def main():
    import glob
    ports = sorted(glob.glob("/dev/ttyUSB*") + glob.glob("/dev/ttyACM*"))
    port = next((a for a in sys.argv[1:] if a.startswith("/dev/")), ports[0] if ports else "/dev/ttyUSB0")
    minutes, tries = arg("--minutes", 45.0), arg("--tries", 5)
    rb = RockBlock9704()
    rb.set_message_provisioning_callback(on_prov)
    rb.set_constellation_state_callback(lambda *a: None)
    # NOTE 2026-11-13: registering this callback replaces the library's own completion tracking,
    # so send_message() then times out and returns False even when the message went out.
    # Trust the callback: status 1 = RB_MSG_STATUS_OK (sent), -1 = failed (rockblock_9704.h).
    def _mo_done(msg_id, status):
        out(f"RB,CB,mo_complete,id={msg_id},status={status}{' SENT_OK' if status == 1 else ' FAILED'}")
        if status == 1:
            st["sent_ok"] = True
    rb.set_mo_message_complete_callback(_mo_done)
    if not rb.begin(port):
        out(f"RB,ERR,begin failed on {port}")
        return 1
    time.sleep(0.5)  # Ground Control: >= 100 ms after begin before the first send
    out(f"RB,START,imei={rb.get_imei()},fw={rb.get_firmware_version()},sim_ok={rb.get_sim_connected()},"
        f"window={minutes} min")
    t_end = time.time() + minutes * 60
    next_sig, resynced, attempts, verdict = 0, False, 0, None
    last = time.time()
    try:
        while time.time() < t_end and verdict is None:
            rb.poll()
            now = time.time()
            if now >= next_sig:
                sig = rb.get_signal()
                st["max_sig"] = max(st["max_sig"], sig)
                if sig >= 1:
                    st["sig_minutes"] += (now - last) / 60
                last = now
                out(f"RB,SIGNAL,{sig} bars,topics={st['topics']},sky_min={st['sig_minutes']:.1f}")
                next_sig = now + 30
                if sig >= 2 and not resynced and st["topics"] == 0 and "--no-resync" not in sys.argv:
                    resynced = True
                    out(f"RB,RESYNC,{rb.resync_service_config()}")
                force = "--force-send" in sys.argv and time.time() - st.get("last_try", 0) > 180
                if (st["topics"] > 0 or force) and sig >= 1 and attempts < tries:
                    st["last_try"] = time.time()
                    attempts += 1
                    msg = f"PANGOMESH TEST {attempts} {time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}".encode()
                    out(f"RB,SEND,try={attempts},{len(msg)} B,signal={sig}")
                    t1 = time.time()
                    ok = rb.send_message(msg, timeout=180) or st.get("sent_ok", False)
                    out(f"RB,RESULT,{'OK' if ok else 'FAILED'},{time.time() - t1:.1f} s")
                    if ok:
                        verdict = "SENT"
                    next_sig = time.time() + 60
            time.sleep(1)
    finally:
        rb.end()
    if verdict is None:
        if st["topics"] > 0:
            verdict = "PROVISIONED_BUT_SEND_FAILED"
        elif st["sig_minutes"] >= 10:
            verdict = "NO_TOPICS_WITH_SIGNAL"
        else:
            verdict = "NO_SIGNAL"
    out(f"RB,VERDICT,{verdict},max_signal={st['max_sig']},sky_min={st['sig_minutes']:.1f},"
        f"prov_reports={st['prov_reports']},topics={st['topics']},send_tries={attempts}")
    return 0 if verdict == "SENT" else 2


if __name__ == "__main__":
    sys.exit(main())

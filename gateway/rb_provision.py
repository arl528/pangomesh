#!/usr/bin/env python3
"""Ask the RockBLOCK 9704 to resynchronise its IMT service configuration and wait until
topics are provisioned (needs a clear sky; Ground Control: 10-30 min after activation).

  ~/pangomesh/venv/bin/python rb_provision.py [port] [--minutes N] [--no-resync]

Sends nothing (no airtime). Prints signal every 30 s and every provisioning callback.
Exit 0 as soon as topicCount > 0.
"""
import sys
import time

from rockblock9704 import RockBlock9704

state = {"topics": None}


def on_prov(p):
    state["topics"] = p.get("topicCount") if isinstance(p, dict) else None
    print(f"RB,PROVISIONING,{time.strftime('%H:%M:%S')},{p}", flush=True)


def main():
    port = next((a for a in sys.argv[1:] if a.startswith("/dev/")), "/dev/ttyUSB0")
    minutes = float(sys.argv[sys.argv.index("--minutes") + 1]) if "--minutes" in sys.argv else 20
    rb = RockBlock9704()
    rb.set_message_provisioning_callback(on_prov)
    rb.set_constellation_state_callback(lambda *a: None)
    if not rb.begin(port):
        print(f"RB,ERR,begin failed on {port}")
        return 1
    try:
        if "--no-resync" not in sys.argv:
            print(f"RB,RESYNC,{rb.resync_service_config()}", flush=True)
        t_end = time.time() + minutes * 60
        next_print = 0
        while time.time() < t_end:
            rb.poll()
            if state["topics"]:
                print(f"RB,READY,topics={state['topics']}", flush=True)
                return 0
            if time.time() >= next_print:
                print(f"RB,SIGNAL,{time.strftime('%H:%M:%S')},{rb.get_signal()} bars", flush=True)
                next_print = time.time() + 30
            time.sleep(1)
        print(f"RB,TIMEOUT,no topics after {minutes} min")
        return 2
    finally:
        rb.end()


if __name__ == "__main__":
    sys.exit(main())

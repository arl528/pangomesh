#!/usr/bin/env python3
"""RockBLOCK 9704 bench check: identity, SIM and signal. Sends NOTHING (no airtime used).

  ~/pangomesh/venv/bin/python rb_check.py [port] [--watch SECONDS]

port defaults to the first /dev/ttyUSB* or /dev/ttyACM* (9704 on the Pi's USB).
Signal is 0-5 bars; it needs a clear view of the sky (outdoors or at a window).
"""
import glob
import sys
import time

from rockblock9704 import RockBlock9704


def find_port():
    ports = sorted(glob.glob("/dev/ttyUSB*") + glob.glob("/dev/ttyACM*"))
    return ports[0] if ports else None


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    watch = 0
    if "--watch" in sys.argv:
        watch = int(sys.argv[sys.argv.index("--watch") + 1])
        args = [a for a in args if a != str(watch)]
    port = args[0] if args else find_port()
    if not port:
        print("RB,ERR,no /dev/ttyUSB* or /dev/ttyACM*: is the 9704 plugged into the Pi USB?")
        return 1

    rb = RockBlock9704()
    if not rb.begin(port):
        print(f"RB,ERR,begin failed on {port}")
        return 1
    try:
        print(f"RB,PORT,{port}")
        print(f"RB,IMEI,{rb.get_imei()}")
        print(f"RB,SERIAL,{rb.get_serial_number()}")
        print(f"RB,HW,{rb.get_hardware_version()}")
        print(f"RB,FW,{rb.get_firmware_version()}")
        print(f"RB,SIM,present={rb.get_card_present()},ok={rb.get_sim_connected()},iccid={rb.get_iccid()}")
        print(f"RB,TEMP,{rb.get_board_temp()}C")
        t_end = time.time() + watch
        while True:
            print(f"RB,SIGNAL,{time.strftime('%H:%M:%S')},{rb.get_signal()} bars", flush=True)
            if time.time() >= t_end:
                break
            time.sleep(10)
    finally:
        rb.end()
    return 0


if __name__ == "__main__":
    sys.exit(main())

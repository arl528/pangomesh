#!/usr/bin/env python3
"""Log a PangoMesh node's USB serial output (and optionally send commands).

  python pm_log.py /dev/cu.usbmodem1303 --seconds 30 --send ST --log gate.log

Every line is printed and appended to --log with a local timestamp. Commands in
--send are written one second apart after the port opens. Needs pyserial.
Opening the Nucleo's ST-LINK port does not reset the board.
"""
import argparse
import datetime
import time

import serial


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("port")
    ap.add_argument("--seconds", type=float, default=30)
    ap.add_argument("--send", action="append", default=[])
    ap.add_argument("--log")
    a = ap.parse_args()

    out = open(a.log, "a", buffering=1) if a.log else None
    with serial.Serial(a.port, 115200, timeout=0.2) as s:
        t_end = time.time() + a.seconds
        pending = list(a.send)
        next_send = time.time() + 0.5
        buf = b""
        while time.time() < t_end:
            if pending and time.time() >= next_send:
                cmd = pending.pop(0)
                s.write((cmd + "\r\n").encode())
                next_send = time.time() + 1.0
                line = f"{datetime.datetime.now():%H:%M:%S} >> {cmd}"
                print(line, flush=True)
                if out:
                    out.write(line + "\n")
            buf += s.read(256)
            while b"\n" in buf:
                raw, buf = buf.split(b"\n", 1)
                text = raw.decode(errors="replace").rstrip("\r")
                if not text:
                    continue
                line = f"{datetime.datetime.now():%H:%M:%S} {text}"
                print(line, flush=True)
                if out:
                    out.write(line + "\n")


if __name__ == "__main__":
    main()

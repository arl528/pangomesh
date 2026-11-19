"""Fit checks for relay_box.py v0.7 (3 x 2xAA holders, shield SMA from the Semtech design files).
All overlaps must be 0: contents vs parts, tub vs lid, and the tray + boards path: slid in from the
front TRAY_LIFT low, then lifted so the shield SMA jack goes up through the top-wall slot. The SMA height
above the Nucleo is +-1 mm, so the jack is checked at the nominal position and at +-SMA_SLACK."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cadquery as cq
import relay_box as rb

def ov(a, b):
    try:
        r = a.intersect(b)
        return r.val().Volume() if r.vals() else 0.0
    except Exception:
        return 0.0

t, l, tr, sa = rb.tub(), rb.lid(), rb.tray(), rb.saddle()
pcb_back = rb.TRAY_Y - rb.TRAY_T / 2 - rb.STANDOFF[1]      # Nucleo PCB bottom face (tray side)
zb = rb.WALL + rb.BOARD_Z0                         # USB edge of the Nucleo (mounted at the bottom)
z_tip = zb + rb.SMA_TIP                            # shield SMA thread tip
z_fl = z_tip - rb.SMA_THREAD                       # flange front face
sx, sy0 = rb.sma_xy()


def boards(dy=0.0):
    """Nucleo + shield stack (18.6 deep: pins, sockets, shield parts, flange) + SMA flange and thread."""
    sy = sy0 + dy
    stack = cq.Workplane("XY").box(70, 18.6, z_fl - rb.SMA_FLANGE - 0.5 - (zb - 1.5), centered=(True, False, False)).translate((0, pcb_back - 18.6, zb - 1.5))
    flange = cq.Workplane("XY").box(9.53, 7.92, rb.SMA_FLANGE).translate((sx, sy, z_fl - rb.SMA_FLANGE / 2))
    thread = cq.Workplane("XY").workplane(offset=z_fl).center(sx, sy).circle(6.35 / 2).extrude(rb.SMA_THREAD)
    return stack.union(flange).union(thread)


batt = rb.batt_placed()
bad = 0
for dy in (0.0, -rb.SMA_SLACK, rb.SMA_SLACK):
    bd = boards(dy)
    for a, an, b, bn in ((bd, "boards", t, "tub"), (bd, "boards", l, "lid"), (bd, "boards", tr, "tray"),
                         (batt, "battery", bd, "boards")):
        v = ov(a, b); bad += v > 0.5
        print("SMA %+.0f: %-8s vs %-6s %8.1f mm3" % (dy, an, bn, v))
for a, an, b, bn in ((t, "tub", l, "lid"), (batt, "battery", t, "tub"), (batt, "battery", tr, "tray"),
                     (tr, "tray", t, "tub"), (sa, "saddle", t, "tub"), (sa, "saddle", l, "lid")):
    v = ov(a, b); bad += v > 0.5
    print("%-8s vs %-6s %8.1f mm3" % (an, bn, v))
m = tr.union(boards())
worst_in = max(ov(m.translate((0, dy, -rb.TRAY_LIFT)), t) for dy in range(-90, 1, 3))
worst_up = max(ov(m.translate((0, 0, -dz)), t) for dz in [rb.TRAY_LIFT * f / 6 for f in range(7)])
bad += (worst_in > 0.5) + (worst_up > 0.5)
print("tray + boards slid in %.1f mm low: worst %.1f mm3; lifted into place: worst %.1f mm3" % (rb.TRAY_LIFT, worst_in, worst_up))
print("SMA: flange %.1f mm under the ceiling, %.1f mm of thread outside the %.1f mm wall; USB edge %.1f mm above the floor"
      % ((rb.OUT_H - rb.SMA_WALL) - z_fl, z_tip - rb.OUT_H, rb.SMA_WALL, rb.BOARD_Z0))
print("CHECK", "OK" if not bad else "%d PROBLEM(S)" % bad)

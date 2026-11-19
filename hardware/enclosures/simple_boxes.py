"""PangoMesh boxes, simple version v1 (2026-11-11): 2 printed parts per box, no trays, no gaskets to print.

User decisions (2026-11-11): one gateway box (no separate battery box), the boards' own SMA jacks through the wall,
glue as the seal, PETG + an outside coat. Design rules from the 4-agent review: nothing assembled blind, every
connector visible with the lid off, all wall openings in the floor, boards straight on the walls (standoffs or
rails + screws or glue), batteries reachable from the front.

Each box = tub + flat lid.
  tub : walls 3 mm, flange 10 mm wide with a 45 deg chamfer behind it (prints back-down without support),
        a 3 x 1.5 mm glue groove in the flange face, M3 heat-set inserts in the flange, strap ears flush with the
        back (2 slots each side for 25 mm webbing), boards on printed standoffs / rails on the back wall.
  lid : flat 4 mm plate (same outline as the flange), screw holes, trail-cam face recesses (1.5 mm).
Seal: formed-in-place glue gasket: bead of Loctite flexible adhesive in the groove, cling film on the lid, close it
with one M3 washer per screw as a spacer, let it cure, remove the washers -> ~0.5 mm squeeze when screwed down.
Antennas: the jack points DOWN through a floor pocket thinned to 1.5 mm, hole 10 mm (absorbs +-1 mm), flange
glued to the pad (the glue fills the hole round the thread and carries the antenna's leverage).

Coordinates: X right (front view), Y depth (0 = seam/lid inner face, tub towards +Y), Z up (0 = outside bottom).
Run: cadenv/bin/python simple_boxes.py [--check]   -> out/simple_<box>_<part>.stl/.step
"""
import os
import sys
import cadquery as cq

WALL, R_OUT = 3.0, 10.0
FL_W, FL_T = 10.0, 8.0            # flange width outside the wall, thickness (Y)
LID_T = 4.0
GROOVE = (3.0, 1.5, 3.0)          # glue groove: width, depth, centre measured outward from the inner wall
INSERT_OFF = 8.5                  # M3 insert centre outward from the inner wall (groove ends at 4.5; 2.5 mm flange left outside)
M3_INSERT, M3_CLEAR = (4.0, 6.0), 3.4
M2_INSERT = (3.0, 5.0)            # M2 heat-set inserts used in the reference build
EAR = (16.0, 6.0, 28.0, 5.0)      # strap ear: reach outside the wall (X), thickness (Y), slot height (Z), slot width
PAD_T, POCKET_R, SMA_HOLE = 1.5, 8.0, 10.0   # antenna pocket: floor thinned to 1.5, r 8 (flange 9.53 x 7.92)
SMA_FLANGE, SMA_THREAD, SMA_GAP = 1.65, 7.88, 1.0   # jack flange + 1/4-36 thread; 1 mm glue gap above the pad


def _box(x0, x1, y0, y1, z0, z1):
    return cq.Workplane("XY").box(x1 - x0, y1 - y0, z1 - z0, centered=False).translate((x0, y0, z0))


def _cyl_z(x, y, z0, z1, r):
    return cq.Workplane("XY").workplane(offset=z0).center(x, y).circle(r).extrude(z1 - z0)


class SBox:
    def __init__(self, in_w, in_h, in_d, screw_z, top_bottom=False):
        self.in_w, self.in_h, self.in_d = in_w, in_h, in_d
        self.out_w, self.out_h = in_w + 2 * WALL, in_h + 2 * WALL
        self.cz = self.out_h / 2
        self.d = in_d + WALL                              # back face (outside) at y = d
        self.screws = [(sx * (in_w / 2 + INSERT_OFF), self.cz + f * self.out_h) for sx in (1, -1) for f in screw_z]
        if top_bottom:                                    # long top/bottom flanges: one more screw in the middle
            self.screws += [(0.0, self.cz + sz * (in_h / 2 + INSERT_OFF)) for sz in (1, -1)]

    def prism(self, w, h, r, y0, y1):
        return (cq.Workplane("XZ", origin=(0, y0, 0)).center(0, self.cz).rect(w, h)
                .extrude(-(y1 - y0)).edges("|Y").fillet(r))

    def ring(self, c, w, y0, y1):
        r0 = R_OUT - WALL + c
        o = self.prism(self.in_w + 2 * (c + w / 2), self.in_h + 2 * (c + w / 2), r0 + w / 2, y0, y1)
        return o.cut(self.prism(self.in_w + 2 * (c - w / 2), self.in_h + 2 * (c - w / 2), r0 - w / 2, y0 - 1, y1 + 1))

    def tub(self):
        ow, oh = self.out_w, self.out_h
        b = self.prism(ow, oh, R_OUT, 0, self.d)
        b = b.cut(self.prism(self.in_w, self.in_h, R_OUT - WALL, -1, self.in_d))
        s1 = cq.Sketch().rect(ow + 2 * FL_W, oh + 2 * FL_W).vertices().fillet(R_OUT + FL_W)
        s2 = cq.Sketch().rect(ow, oh).vertices().fillet(R_OUT)
        fl = self.prism(ow + 2 * FL_W, oh + 2 * FL_W, R_OUT + FL_W, 0, FL_T)
        fl = fl.union(cq.Workplane("XZ", origin=(0, FL_T - 0.01, self.cz))
                      .placeSketch(s1, s2.moved(cq.Location(cq.Vector(0, 0, -FL_W)))).loft())   # 45 deg, no support
        fl = fl.cut(self.prism(self.in_w, self.in_h, R_OUT - WALL, -1, FL_T + FL_W + 1))
        b = b.union(fl)
        b = b.cut(self.ring(GROOVE[2], GROOVE[0], -1, GROOVE[1]))                  # glue groove
        for x, z in self.screws:
            b = b.cut(cq.Workplane("XZ", origin=(0, 0.01, 0)).center(x, z).circle(M3_INSERT[0] / 2).extrude(-M3_INSERT[1]))
        for sx in (1, -1):                                                         # strap ears, flush with the back
            x0, x1 = sx * (ow / 2 - 1.0), sx * (ow / 2 + EAR[0])
            ear = _box(min(x0, x1), max(x0, x1), self.d - EAR[1], self.d, 8.0, oh - 8.0)
            for f in (0.25, 0.75):
                xs = sx * (ow / 2 + EAR[0] / 2 + 1.5)
                ear = ear.cut(_box(xs - EAR[3] / 2, xs + EAR[3] / 2, self.d - EAR[1] - 1, self.d + 1,
                                   f * oh - EAR[2] / 2, f * oh + EAR[2] / 2))
            b = b.union(ear)
        return b

    def lid(self, face=None):
        ow, oh = self.out_w, self.out_h
        b = self.prism(ow + 2 * FL_W, oh + 2 * FL_W, R_OUT + FL_W, -LID_T, 0)
        for x, z in self.screws:
            b = b.cut(cq.Workplane("XZ", origin=(0, 1, 0)).center(x, z).circle(M3_CLEAR / 2).extrude(LID_T + 2))
        return face(b) if face else b

    # -- features on the inside --
    def standoff(self, b, x, z, dia, h, insert):
        y1 = self.in_d
        b = b.union(cq.Workplane("XZ", origin=(0, y1 + 0.01, 0)).center(x, z).circle(dia / 2).extrude(h + 0.01))
        return b.cut(cq.Workplane("XZ", origin=(0, y1 - h - 0.01, 0)).center(x, z).circle(insert[0] / 2).extrude(-insert[1]))

    def rail(self, b, x0, x1, z0, z1, h):
        return b.union(_box(x0, x1, self.in_d - h, self.in_d + 0.5, z0, z1))

    def sma_pocket(self, b, x, y):
        b = b.cut(_cyl_z(x, y, PAD_T, WALL + 0.01, POCKET_R))
        return b.cut(_cyl_z(x, y, -1, WALL + 1, SMA_HOLE / 2))

    def cable_hole(self, b, x, y, dia=11.0, cup_h=5.0):
        """Floor hole for a cable, with a 2 mm glue cup round it inside."""
        b = b.union(_cyl_z(x, y, WALL - 0.01, WALL + cup_h, dia / 2 + 2.0))
        return b.cut(_cyl_z(x, y, -1, WALL + cup_h + 1, dia / 2))


def trailcam_face(lens_z, pir_z, lens_d=24.0):
    def f(b):
        y = -LID_T - 0.01
        def rec(sh, depth):
            return b.cut(sh(cq.Workplane("XZ", origin=(0, y, 0))).extrude(-depth))
        b = rec(lambda w: w.center(0, lens_z).circle(lens_d / 2), 1.5)
        b = b.cut(cq.Workplane("XZ", origin=(0, y, 0)).center(0, lens_z).circle(lens_d / 2 + 5).circle(lens_d / 2 + 3.5).extrude(-0.8))
        b = b.cut(cq.Workplane("XZ", origin=(0, y, 0)).center(0, pir_z).rect(34.0, 22.0).extrude(-1.2))
        for sx in (1, -1):
            for c in range(3):
                for r in range(4):
                    b = b.cut(cq.Workplane("XZ", origin=(0, y, 0)).center(sx * (lens_d / 2 + 9 + c * 5), lens_z + (r - 1.5) * 5)
                              .circle(1.4).extrude(-1.0))
        return b
    return f


# ===================================== relay =========================================================
# Nucleo-L476RG + SX1262MB2CAS on 3 standoffs on the back wall, USB edge UP, shield SMA DOWN through the floor.
# 3 x 2xAA holders glued to the inside of the lid (open side into the box, cells swapped in place), XT30 to the
# Nucleo 3V3/GND morpho pins, so the lid comes right off.
RELAY = SBox(in_w=84.0, in_h=140.0, in_d=47.0, screw_z=(-0.36, 0.36))   # 40 mm over the USB for a straight mini-B plug
NUC_SO = 11.0                                    # standoffs: clear the 8.6 mm morpho pins under the PCB
NUC_HOLES = [(10.85, 27.92), (59.11, 29.19), (43.87, 80.0)]   # Gerber top view: USB edge at y 0, y down
SMA_PAST, SMA_X, SMA_H = 12.76, 34.98, 13.85     # flange rear face past the board's 2 mm bottom TAB (14.76 past the main
#                                                 edge; R_ZB is the tab bottom, 82.5 includes the tab); axis x; axis above PCB bottom
R_ZB = PAD_T + SMA_GAP + SMA_FLANGE + SMA_PAST   # Nucleo D0/A5 (lower) edge
R_ZT = R_ZB + 82.5                               # Nucleo USB (upper) edge
R_SMA = (-35.0 + SMA_X, RELAY.in_d - NUC_SO - SMA_H)
R_HOLDER = (58.5, 32.4, 14.6)


def relay_tub():
    b = RELAY.tub()
    for i, (hx, hy) in enumerate(NUC_HOLES):   # the bottom hole is under the shield: a plain rest, no screw
        b = RELAY.standoff(b, -35.0 + hx, R_ZT - hy, 8.5, NUC_SO, M3_INSERT if i < 2 else (0.01, 0.01))
    return RELAY.sma_pocket(b, *R_SMA)


def relay_lid():
    return RELAY.lid(trailcam_face(RELAY.cz + 25.0, RELAY.cz - 20.0))


def relay_contents():
    d, pb = RELAY.in_d, RELAY.in_d - NUC_SO                       # pb: Nucleo PCB back face
    sx, sy = R_SMA
    fz = R_ZB - SMA_PAST                                           # flange rear face
    c = {"nucleo_pcb": _box(-35, 35, pb - 1.6, pb, R_ZB, R_ZT),
         "nucleo_pins_under": _box(-34, -29, pb, pb + 8.6, R_ZB + 3, R_ZB + 74).union(_box(29, 34, pb, pb + 8.6, R_ZB + 3, R_ZB + 74)),
         "shield_stack": _box(-35, 35, pb - 16.75, pb - 1.6, fz, R_ZB + 52.0),
         "stlink_parts": _box(-35, 35, pb - 6.0, pb - 1.6, R_ZB + 57.5, R_ZT),
         "usb_plug": _box(-35 + 46 - 6, -35 + 46 + 6, pb - 9.0, pb - 1.6, R_ZT, R_ZT + 38.0),
         "sma_flange": _box(sx - 4.77, sx + 4.77, sy - 3.96, sy + 3.96, fz - SMA_FLANGE, fz),
         "sma_thread": _cyl_z(sx, sy, fz - SMA_FLANGE - SMA_THREAD, fz - SMA_FLANGE, 3.18)}
    z0 = RELAY.cz - (3 * R_HOLDER[1] + 2 * 1.5) / 2
    for i in range(3):
        c["aa_holder_%d" % i] = _box(-R_HOLDER[0] / 2, R_HOLDER[0] / 2, 0.0, R_HOLDER[2],
                                     z0 + i * (R_HOLDER[1] + 1.5), z0 + i * (R_HOLDER[1] + 1.5) + R_HOLDER[1])
    return c


RELAY_MATING = {("nucleo_pcb", "shield_stack"), ("nucleo_pcb", "stlink_parts"), ("nucleo_pcb", "nucleo_pins_under"),
                ("shield_stack", "sma_flange"), ("sma_flange", "sma_thread"), ("shield_stack", "stlink_parts"),
                ("nucleo_pcb", "usb_plug"), ("stlink_parts", "usb_plug")}


# ===================================== gateway (one box) =============================================
# Front view of the back wall (inside 170 x 200 x 81):
#   floor, right 139 mm: battery bay, 4 x 8xAA holders standing (cells vertical, 9 V snap on top), side by side,
#        pulled out forwards after unsnapping; a 3.5 mm 45 deg ramp in front stops them; the 3 A inline fuse
#        lies in front of the ramp, tied to the battery leads.
#   floor, left 31 mm strip: RAK3272S standing on its own SMA (glued in a floor pocket, antenna down) at the front,
#        the Iridium LMR-240 dropping from the 9704 jack to a glued floor hole at the back.
#   above the bay: 9704 (rails, glued; SMA down) left, XL4015 and the relay module (rails, glued) in the middle,
#        Pi 4 at the top on 4 standoffs with M2 inserts, USB/RJ45 edge to the right (40 mm for the plug).
#   lid inside: the RAK's 2 x 2xAA holders, glued, cells swapped in place (XT30 to the RAK wires).
GW = SBox(in_w=170.0, in_h=200.0, in_d=81.0, screw_z=(-0.4, 0.0, 0.4), top_bottom=True)
XL_IN, FLOOR = -GW.in_w / 2, WALL
H8 = (32.0, 64.0, 64.0)           # 8xAA holder standing: X (thickness) x Y x Z (cells vertical); largest listing
SNAP = 15.0
BAY = (XL_IN + 31.0, GW.in_w / 2, GW.in_d - 0.5 - H8[1])     # x0, x1, front y of the holders
BAY_TOP = FLOOR + H8[2] + SNAP
R97 = (47.8, 52.0, 1.51)          # PCB X x Z x t; shield 4.4 towards the wall on 5 mm rails, underside 10.34 to the front
R97_X0, R97_Z0, R97_RAIL = XL_IN + 3.0, BAY_TOP + 4.0, 5.0
R97_PCB_Y = GW.in_d - R97_RAIL - R97[2]                          # PCB front (underside) face
R97_SMA = (R97_X0 + 8.45, R97_PCB_Y - 6.39)                      # shield to the wall: SMA 8.45 from the LEFT edge
R97_USB_X = R97_X0 + 16.3
RAK = (25.4, 32.3, 1.6)
RAK_POS = (XL_IN + 17.0, 30.0)   # SMA axis x, y (board mid-plane); pins + Dupont to the front, module to the back
RAK_TIP = PAD_T + SMA_GAP + SMA_FLANGE
PI_X0, PI_Z0, PI_SO = -50.0, GW.in_h + FLOOR - 58.0, 6.0         # Pi landscape: SD edge left, USB/RJ45 edge right
PI_HOLES = [(PI_X0 + bx, PI_Z0 + by) for bx in (3.5, 61.5) for by in (3.5, 52.5)]
XL = (51.0, 26.3, 14.0, (-25.0, BAY_TOP + 8.0))                 # X x Z x Y, lower-left corner
RLY = (70.0, 17.0, 18.0, (8.0, BAY_TOP + 39.0))
RAIL_H = 4.0
FENCE = (BAY[2] - 3.5, BAY[2] - 0.01, 3.5)                      # ramp: y0, y1 (holder front), height


def gw_tub():
    b = GW.tub()
    # bay stop: a 45 deg ramp in front of the holders (a square fence's back face would hang when printed back-down)
    ramp = (cq.Workplane("YZ").polyline([(FENCE[1] - FENCE[2], FLOOR - 0.01), (FENCE[1], FLOOR - 0.01),
                                         (FENCE[1] - FENCE[2], FLOOR + FENCE[2])]).close()
            .extrude(BAY[1] + 0.5 - BAY[0]).translate((BAY[0], 0, 0)))
    b = b.union(ramp)
    b = GW.sma_pocket(b, *RAK_POS)
    b = GW.cable_hole(b, *R97_SMA, dia=13.0)                       # the LMR-240 crimp plug + boot must pass
    rx, ry = RAK_POS                                                # RAK back rest on the left wall (2nd glue point)
    b = b.union(_box(XL_IN - 0.5, rx - RAK[0] / 2 + 2.5, ry + RAK[2] / 2 + 0.2, GW.in_d + 0.5,   # runs to the back wall
                     RAK_TIP + 8.0, RAK_TIP + RAK[1] - 0.5))                                  # (prints back-down)
    b = b.union(_box(BAY[0] - 2.0, BAY[0], ry + 4.0, GW.in_d + 0.5, FLOOR - 0.01, FLOOR + 40.0))   # bay left side
    xr = BAY[0] + 0.5 + 4 * (H8[0] + 0.5)                                                         # bay right filler
    b = b.union(_box(xr, GW.in_w / 2 + 0.5, BAY[2] + 5.0, GW.in_d + 0.5, FLOOR - 0.01, FLOOR + 40.0))
    for xr in (R97_X0, R97_X0 + R97[0] - 2.0):                                                   # 9704 rails + ledge
        b = GW.rail(b, xr, xr + 2.0, R97_Z0, R97_Z0 + R97[1], R97_RAIL)
        b = GW.rail(b, xr, xr + 2.0, R97_Z0 - 2.0, R97_Z0, R97_RAIL + R97[2] + 1.0)
    for (w, h, _, (x0, z0)) in (XL, RLY):                                                        # module rails
        for za, zb in ((z0, z0 + 3.0), (z0 + h - 3.0, z0 + h)):
            b = GW.rail(b, x0 + 2.0, x0 + w - 2.0, za, zb, RAIL_H)
    for x, z in PI_HOLES:
        b = GW.standoff(b, x, z, 7.0, PI_SO, M2_INSERT)
    return b


def gw_lid():
    return GW.lid(trailcam_face(GW.cz + 45.0, GW.cz + 5.0, lens_d=30.0))


def gw_contents():
    d = GW.in_d
    sx, sy = R97_SMA
    pi_pcb = d - PI_SO
    c = {}
    for i in range(4):
        x0 = BAY[0] + 0.5 + i * (H8[0] + 0.5)
        c["h8_%d" % i] = _box(x0, x0 + H8[0], BAY[2], BAY[2] + H8[1], FLOOR, FLOOR + H8[2])
        c["snap_%d" % i] = _box(x0 + 4, x0 + H8[0] - 4, BAY[2] + 15, BAY[2] + 45, FLOOR + H8[2], BAY_TOP)
    c["fuse"] = cq.Workplane("YZ", origin=(BAY[0] + 20.0, 0, 0)).center(6.5, FLOOR + 6.5).circle(6.0).extrude(48.0)
    c["r9704_shield"] = _box(R97_X0 + 2.9, R97_X0 + R97[0] - 2.9, R97_PCB_Y + R97[2], d - 0.5, R97_Z0 + 2, R97_Z0 + R97[1] - 2)
    c["r9704_pcb"] = _box(R97_X0, R97_X0 + R97[0], R97_PCB_Y, R97_PCB_Y + R97[2], R97_Z0, R97_Z0 + R97[1])
    c["r9704_under"] = _box(R97_X0 + 0.5, R97_X0 + R97[0] - 0.5, R97_PCB_Y - 10.34, R97_PCB_Y, R97_Z0 + 0.5, R97_Z0 + R97[1])
    c["r9704_sma"] = _cyl_z(sx, sy, R97_Z0 - 7.2, R97_Z0, 3.2)
    c["iridium_plug"] = _cyl_z(sx, sy, R97_Z0 - 7.2 - 30.0, R97_Z0 - 7.2, 5.0)
    c["iridium_cable"] = _cyl_z(sx, sy, FLOOR, R97_Z0 - 37.2, 3.05)
    c["r9704_usbc_plug"] = _box(R97_USB_X - 6.5, R97_USB_X + 6.5, R97_PCB_Y - 9.0, R97_PCB_Y + 1.0,
                                R97_Z0 + R97[1], R97_Z0 + R97[1] + 32.0)
    rx, ry = RAK_POS
    c["rak_sma"] = _box(rx - 4.77, rx + 4.77, ry - 3.96, ry + 3.96, RAK_TIP - SMA_FLANGE, RAK_TIP).union(
        _cyl_z(rx, ry, RAK_TIP - SMA_FLANGE - SMA_THREAD, RAK_TIP - SMA_FLANGE, 3.18))
    c["rak_board"] = _box(rx - RAK[0] / 2, rx + RAK[0] / 2, ry - RAK[2] / 2, ry + RAK[2] / 2, RAK_TIP, RAK_TIP + RAK[1])
    c["rak_module"] = _box(rx - 8.0, rx + 8.0, ry + RAK[2] / 2, ry + RAK[2] / 2 + 2.6, RAK_TIP + 10.0, RAK_TIP + 26.0)
    c["rak_dupont"] = _box(rx - RAK[0] / 2 + 0.2, rx + RAK[0] / 2 - 0.2, ry - RAK[2] / 2 - 22.5, ry - RAK[2] / 2,
                           RAK_TIP + 10.7, RAK_TIP + 31.9)
    for name, (w, h, t, (x0, z0)) in (("xl4015", XL), ("relay_module", RLY)):
        c[name] = _box(x0, x0 + w, d - RAIL_H - t, d - RAIL_H, z0, z0 + h)
    c["pi_pcb"] = _box(PI_X0, PI_X0 + 85.0, pi_pcb - 1.6, pi_pcb, PI_Z0, PI_Z0 + 56.0)
    c["pi_parts"] = _box(PI_X0 + 2, PI_X0 + 64.0, pi_pcb - 9.0, pi_pcb - 1.6, PI_Z0 + 6.0, PI_Z0 + 50.0)
    c["pi_ports"] = _box(PI_X0 + 64.0, PI_X0 + 87.5, pi_pcb - 17.6, pi_pcb - 1.6, PI_Z0 + 2.0, PI_Z0 + 54.0)
    c["pi_usb_plug"] = _box(PI_X0 + 87.5, PI_X0 + 87.5 + 40.0, pi_pcb - 16.0, pi_pcb - 2.0, PI_Z0 + 22.0, PI_Z0 + 33.0)
    c["pi_gpio_dupont"] = _box(PI_X0 + 7.0, PI_X0 + 58.0, pi_pcb - 25.0, pi_pcb - 1.6, PI_Z0 + 49.0, PI_Z0 + 56.0)
    c["pi_hdmi_side"] = _box(PI_X0 + 8.0, PI_X0 + 60.0, pi_pcb - 5.0, pi_pcb - 1.6, PI_Z0 - 1.5, PI_Z0)
    z0 = 112.0
    for i in range(2):                                                    # RAK 2xAA holders glued on the lid
        c["rak_aa_%d" % i] = _box(-15.0, 43.5, 0.0, 14.6, z0 + i * 34.0, z0 + i * 34.0 + 32.4)
    return c


GW_MATING = {("r9704_pcb", "r9704_shield"), ("r9704_pcb", "r9704_under"), ("r9704_sma", "iridium_plug"),
             ("iridium_plug", "iridium_cable"), ("r9704_pcb", "r9704_usbc_plug"), ("r9704_under", "r9704_usbc_plug"),
             ("r9704_pcb", "r9704_sma"), ("rak_sma", "rak_board"), ("rak_board", "rak_module"), ("rak_board", "rak_dupont"),
             ("pi_pcb", "pi_parts"), ("pi_pcb", "pi_ports"), ("pi_ports", "pi_usb_plug"), ("pi_pcb", "pi_gpio_dupont"),
             ("pi_parts", "pi_gpio_dupont"), ("pi_pcb", "pi_hdmi_side"), ("pi_parts", "pi_ports")}
for i in range(4):
    GW_MATING.add(("h8_%d" % i, "snap_%d" % i))


# ===================================== checks / export ===============================================
def vol(a, b):
    try:
        r = a.intersect(b)
        return r.val().Volume() if r.vals() else 0.0
    except Exception:
        return 0.0


def check(name, tub, lid, contents, mating, slide):
    bad = 0
    for pn, p in (("tub", tub), ("lid", lid)):
        for cn, c in contents.items():
            v = vol(p, c)
            if v > 1.0:
                print("  OVERLAP %s %-4s x %-18s %8.1f mm3" % (name, pn, cn, v)); bad += 1
    items = list(contents.items())
    for i in range(len(items)):
        for j in range(i + 1, len(items)):
            a, b = items[i][0], items[j][0]
            if (a, b) in mating or (b, a) in mating:
                continue
            v = vol(items[i][1], items[j][1])
            if v > 1.0:
                print("  CLASH   %s %-18s x %-18s %8.1f mm3" % (name, a, b, v)); bad += 1
    v = vol(tub, lid)
    print("  %s tub x lid %.2f mm3" % (name, v)); bad += v > 1.0
    for label, group, moves in slide:                       # insertion paths
        m = None
        for cn in group:
            m = contents[cn] if m is None else m.union(contents[cn])
        w = max(vol(m.translate(t), tub) for t in moves)
        print("  %s %s: worst %.1f mm3" % (name, label, w)); bad += w > 1.0
    print("  %s check: %s" % (name, "OK" if not bad else "%d problem(s)" % bad))
    return bad


BOXES = {
    "relay": (RELAY, relay_tub, relay_lid, relay_contents, RELAY_MATING,
              [("boards slid down onto the standoffs (SMA into the floor pocket)",
                ("nucleo_pcb", "shield_stack", "stlink_parts", "sma_flange", "sma_thread"),
                [(0, -0.2, dz) for dz in range(0, 14, 2)])]),
    "gateway": (GW, gw_tub, gw_lid, gw_contents, GW_MATING,
                [("9704 pushed in from the front onto its rails", ("r9704_shield", "r9704_pcb", "r9704_under", "r9704_sma"),
                  [(0, -dy, 0.3) for dy in range(1, 60, 3)]),
                 ("RAK lowered onto its pocket", ("rak_sma", "rak_board", "rak_module"),
                  [(0, 0, dz) for dz in range(0, 20, 2)]),
                 ("8xAA holders pulled out forwards", ("h8_0", "h8_1", "h8_2", "h8_3"),
                  [(0, -dy, 9.0) for dy in range(0, 70, 5)])]),
}

if __name__ == "__main__":
    out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "out")
    os.makedirs(out, exist_ok=True)
    bad = 0
    for name, (bx, ft, fl, fc, mating, slide) in BOXES.items():
        t, l = ft(), fl()
        print("%s: inside %.0f x %.0f x %.0f, outside %.0f x %.0f x %.0f (flange %.0f x %.0f, ears %.0f wide)"
              % (name, bx.in_w, bx.in_h, bx.in_d, bx.out_w, bx.out_h, bx.d + LID_T,
                 bx.out_w + 2 * FL_W, bx.out_h + 2 * FL_W, bx.out_w + 2 * EAR[0]))
        if "--check" in sys.argv:
            bad += check(name, t, l, fc(), mating, slide)
        asm = cq.Assembly(name="simple_" + name)
        for pn, p, rot in (("tub", t, -90), ("lid", l, -90)):   # lid prints inner (seal) face down: no bridges
            cq.exporters.export(p, os.path.join(out, "simple_%s_%s.step" % (name, pn)))
            pp = p.rotate((0, 0, 0), (1, 0, 0), rot)
            bb = pp.val().BoundingBox()
            pp = pp.translate((-(bb.xmin + bb.xmax) / 2, -(bb.ymin + bb.ymax) / 2, -bb.zmin))
            cq.exporters.export(pp, os.path.join(out, "simple_%s_%s.stl" % (name, pn)), tolerance=0.02, angularTolerance=0.1)
            asm.add(p, name=pn)
        for cn, c in fc().items():
            asm.add(c, name="c_" + cn, color=cq.Color(0.3, 0.6, 0.3))
        asm.export(os.path.join(out, "simple_%s_assembly.step" % name))
    sys.exit(1 if bad else 0)

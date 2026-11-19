"""PangoMesh gateway: a Pi 4 + RockBLOCK 9704 + RAK3272S gate disguised as a (cellular) trail camera,
with a separate strap-on battery box (brief: docs/mesh/ENCLOSURE_BRIEF.md; parts: PART_DIMENSIONS.md).

v0.6 (2026-11-11, bought parts):
  camera body, removable tray screwed to 4 bosses in the tub:
    tray front (lid open): Pi 4 B on printed pegs + M3 clamps (USB/RJ45 edge down), powered on the GPIO 5 V
      pins from the XL4015; RAK3272S standing in two grooved guides, top right, its own screw SMA up through
      the top wall (slot +-1 mm), no pigtail.
    tray back: RockBLOCK 9704 (SMA variant) on two rails, top shield towards the tray, SMA down; the 1 m
      Iridium cable drops straight through a floor grommet under the jack.
    back wall: Songle 3 V relay module (70 x 17 x 20) and XL4015 buck (51 x 26.3 x 14) in cradles with a
      zip-tie bridge (no hole positions needed).
    exits: 2 x 5/8" rubber grommets in the floor (Iridium cable, link to the battery box), in 3.2 mm patches.
  battery box: 4 x 8xAA holders (2 layers of 4, 9 V snap; 64 x 61 x 32 envelope) in 2 rows x 2 layers on
    floor ribs, the RAK's 2 x 2xAA holders (2S2P) and the Nilight 5x20 fuse holder in the front layer;
    1 floor grommet between the ribs.
(v0.5 printed holders + relay wing + car charger: gateway_box_v0_5.py; older versions _v0_1.._v0_4)

Same construction and seal as relay_box.py (tub + lid + TPU gasket + saddle); the shell code is a
copy of relay_box.py's functions turned into a Box class so both boxes share it.

Coordinates: X = width (right as seen from the front), Y = depth (0 = seam, lid towards -Y,
tub towards +Y), Z = height (0 = outside bottom). Units mm.
Run with: cadenv/bin/python gateway_box.py [--check] [--views]
"""
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cadquery as cq

# ---------------- shared shell / seal parameters (same values as relay_box.py) --------------------
WALL = 3.0                        # <= 3 mm walls
R_OUT = 10.0                      # outer corner radius (front view)
FL_W = 10.0                       # flange width outside the wall
FL_T_TUB, FL_T_LID = 8.0, 6.0     # flange thickness along Y
TONGUE_W, TONGUE_H = 1.6, 0.3     # tongue on the tub rim
GROOVE_W, GROOVE_D = 2.6, 2.2     # gasket groove in the lid rim
GASKET_W, GASKET_H = 2.4, 2.8     # printed TPU gasket
SQUEEZE = GASKET_H - GROOVE_D + TONGUE_H   # 0.9 mm = 32 %
SEAL_OFF = WALL + 1.8             # seal centre line, measured outward from the inner wall
M3_INSERT = (4.0, 6.0)            # M3 heat-set insert hole: dia x depth
M3_CLEAR, M3_HEAD = 3.4, (6.2, 3.2)
SCREW_INSET = WALL + FL_W - 4.2   # screw centre from the inner wall (clear of the groove)
PG7_HOLE = 12.7                   # PG7 gland thread
VENT_HOLE = 12.3                  # M12 x 1.5 vent plug
SMA_HOLE = 6.6                    # SMA bulkhead (1/4-36)
SMA_PAD_T = 2.5                   # bulkheads take panels up to ~2.8 mm: thin pad around the hole
ROOF = 5.0                        # rain roof reaching forward over the lid flange
ROOF_T, ROOF_GAP = 3.0, 0.4       # roof thickness, clearance above the lid flange
LUG = (9.0, 12.0, 12.0)           # saddle lugs on the tub sides (X x Y x Z), flush with the back
SAD_T, V_DEPTH = 14.0, 5.0        # saddle thickness, depth of the concave V
STRAP = (28.0, 4.5)               # strap tunnel for 25 mm webbing: height x thickness
QUARTER20_OD, QUARTER20_L = 8.0, 6.0   # 1/4"-20 brass insert on the order list ("6x8", ZWMSSLL): measure on arrival
QUARTER20_INSERT = (QUARTER20_OD - 0.6, QUARTER20_L + 1.0)   # hole = OD - 0.6 (same rule as M3 4.6 -> 4.0), blind depth L + 1
TIE_SLOT = (2.4, 4.6)             # zip-tie slot (for 3.6 mm ties): thickness x width
STAPLE = (12.0, 8.0, 7.0)         # zip-tie staple on a wall (X x Y x Z), tunnel for the tie


class Box:
    """Tub + lid + gasket + saddle shell, generalised from relay_box.py."""

    def __init__(self, in_w, in_h, in_d_tub, in_d_lid, face_t=WALL, screws_side=2, screws_top=2,
                 lug_z=(0.22, 0.85), strap_z=(0.5,), insert_dz=-30.0):
        self.in_w, self.in_h, self.in_d_tub, self.in_d_lid = in_w, in_h, in_d_tub, in_d_lid
        self.face_t = face_t
        self.out_w, self.out_h = in_w + 2 * WALL, in_h + 2 * WALL
        self.cz = self.out_h / 2
        self.d_tub = in_d_tub + WALL                     # tub back (outside) at y = d_tub
        self.d_lid = in_d_lid + face_t                   # lid face (outside) at y = -d_lid
        self.screws_side, self.screws_top = screws_side, screws_top
        self.strap_z = strap_z                           # strap tunnels (fractions of the outside height)
        self.insert_dz = insert_dz                       # 1/4"-20 insert, relative to the box centre
        self.sad_screws = [(sx * (in_w / 2 + WALL + LUG[0] / 2), f * self.out_h)
                           for sx in (1, -1) for f in lug_z]

    # -- primitives (front view sizes) --
    def prism(self, w, h, r, y0, y1):
        """Rounded rectangle extruded from y0 to y1 (y1 > y0)."""
        return (cq.Workplane("XZ", origin=(0, y0, 0)).center(0, self.cz).rect(w, h)
                .extrude(-(y1 - y0)).edges("|Y").fillet(r))

    def frustum(self, w1, h1, r1, y1, w2, h2, r2, y2):
        s1 = cq.Sketch().rect(w1, h1).vertices().fillet(r1)
        s2 = cq.Sketch().rect(w2, h2).vertices().fillet(r2)
        return (cq.Workplane("XZ", origin=(0, y1, self.cz))
                .placeSketch(s1, s2.moved(cq.Location(cq.Vector(0, 0, y1 - y2)))).loft())

    def ring(self, off, width, y0, y1):
        """Seal-line ring (tongue, groove, gasket) centred SEAL_OFF + off outside the inner wall."""
        r0 = R_OUT - WALL + SEAL_OFF
        o = self.prism(self.in_w + 2 * (SEAL_OFF + width / 2), self.in_h + 2 * (SEAL_OFF + width / 2),
                       r0 + width / 2, y0, y1)
        return o.cut(self.prism(self.in_w + 2 * (SEAL_OFF - width / 2), self.in_h + 2 * (SEAL_OFF - width / 2),
                                r0 - width / 2, y0 - 1, y1 + 1))

    def screw_points(self):
        hw, hz = self.in_w / 2 + SCREW_INSET, self.in_h / 2 + SCREW_INSET
        n, m = self.screws_side, self.screws_top
        pts = [(sx * hw, self.cz + (-0.55 + 1.1 * i / (n - 1)) * hz) for sx in (1, -1) for i in range(n)]
        pts += [(sx * hw * 0.5, self.cz + sz * hz) for sx in (1, -1) for sz in (1, -1)][:2 * m]
        return pts

    # -- parts --
    def tub(self):
        d = self.d_tub
        ow, oh = self.out_w, self.out_h
        body = self.prism(ow, oh, R_OUT, 0, d)
        body = body.cut(self.prism(self.in_w, self.in_h, R_OUT - WALL, -1, self.in_d_tub))
        fl = self.prism(ow + 2 * FL_W, oh + 2 * FL_W, R_OUT + FL_W, 0, FL_T_TUB)
        fl = fl.union(self.frustum(ow + 2 * FL_W, oh + 2 * FL_W, R_OUT + FL_W, FL_T_TUB - 0.01,
                                   ow, oh, R_OUT, FL_T_TUB + FL_W))           # 45 deg under the flange
        fl = fl.cut(self.prism(self.in_w, self.in_h, R_OUT - WALL, -1, FL_T_TUB + FL_W + 1))
        body = body.union(fl)
        body = body.union(self.ring(0, TONGUE_W, -TONGUE_H, 0.01))              # tongue
        # rain roof: sits on the flat top of the flange, reaches forward over the lid flange
        top = oh + FL_W
        rw = ow - 2 * R_OUT                                                    # over the flat part of the top only
        yf = -(ROOF + FL_T_LID)            # profile in (y, z): the back edge runs down the flange ramp at 45 deg
        prof = [(yf, top + ROOF_GAP), (0, top + ROOF_GAP), (0, top - 1), (FL_T_TUB, top - 1),
                (FL_T_TUB + FL_W, oh - 1), (FL_T_TUB + FL_W + ROOF_T + 1, oh - 1),   # 1 mm inside: no coincident faces
                (FL_T_TUB, top + ROOF_T), (yf, top + ROOF_T)]
        body = body.union(cq.Workplane("YZ").polyline(prof).close().extrude(rw / 2, both=True))
        for x, z in self.screw_points():                                      # M3 inserts in the flange
            body = body.cut(cq.Workplane("XZ", origin=(0, 0.01, 0)).center(x, z)
                            .circle(M3_INSERT[0] / 2).extrude(-M3_INSERT[1]))
        for x, z in self.sad_screws:                                          # saddle lugs (sealed back never drilled)
            sx = 1 if x > 0 else -1
            body = body.union(cq.Workplane("XY").box(LUG[0] + 1.0, LUG[1], LUG[2])
                              .translate((x - 0.5 * sx, d - LUG[1] / 2, z)))
            body = body.cut(cq.Workplane("XZ", origin=(0, d + 0.01, 0)).center(x, z)
                            .circle(M3_INSERT[0] / 2).extrude(M3_INSERT[1]))   # +extrude = -Y: into the lug
        return body

    def lid(self):
        d = self.d_lid
        ow, oh = self.out_w, self.out_h
        body = self.prism(ow, oh, R_OUT, -d, 0)
        body = body.cut(self.prism(self.in_w, self.in_h, R_OUT - WALL, -self.in_d_lid, 1))
        fl = self.prism(ow + 2 * FL_W, oh + 2 * FL_W, R_OUT + FL_W, -FL_T_LID, 0)
        ch = min(d - FL_T_LID, FL_W + R_OUT - 1)                                # 45 deg bevel towards the face
        fl = fl.union(self.frustum(ow + 2 * FL_W, oh + 2 * FL_W, R_OUT + FL_W, -FL_T_LID + 0.01,
                                   ow + 2 * (FL_W - ch), oh + 2 * (FL_W - ch), R_OUT + FL_W - ch, -FL_T_LID - ch))
        fl = fl.cut(self.prism(self.in_w, self.in_h, R_OUT - WALL, -d - 1, 1))
        body = body.union(fl)
        body = body.cut(self.ring(0, GROOVE_W, -GROOVE_D, 1))                   # gasket groove
        for x, z in self.screw_points():
            body = body.cut(cq.Workplane("XZ", origin=(0, 1, 0)).center(x, z)
                            .circle(M3_CLEAR / 2).extrude(FL_T_LID + 2))
            body = body.cut(cq.Workplane("XZ", origin=(0, -FL_T_LID + M3_HEAD[1], 0)).center(x, z)
                            .circle(M3_HEAD[0] / 2).extrude(d + 1))             # counterbore, open to the front
        return body

    def gasket(self):
        """TPU gasket, placed in the lid groove (uncompressed)."""
        return self.ring(0, GASKET_W, -GROOVE_D, -GROOVE_D + GASKET_H)

    def saddle(self):
        d0 = self.d_tub
        w, h = self.out_w + 2 * LUG[0], self.out_h
        s = cq.Workplane("XY").box(w, SAD_T, h, centered=(True, False, False)).translate((0, d0, 0))
        v = (cq.Workplane("XY").polyline([(-w / 2 - 1, d0 + SAD_T + 0.01), (0, d0 + SAD_T - V_DEPTH),
                                          (w / 2 + 1, d0 + SAD_T + 0.01)]).close()
             .extrude(h + 2).translate((0, 0, -1)))
        s = s.cut(v)
        for f in self.strap_z:                                                # strap tunnels
            s = s.cut(cq.Workplane("XY").box(w + 2, STRAP[1], STRAP[0])
                      .translate((0, d0 + 2.0 + STRAP[1] / 2, f * self.out_h)))
        s = s.cut(cq.Workplane("XZ", origin=(0, d0 + SAD_T - V_DEPTH + 0.01, 0)).center(0, self.cz + self.insert_dz)
                  .circle(QUARTER20_INSERT[0] / 2).extrude(QUARTER20_INSERT[1]))  # 1/4"-20 insert, into -Y
        for x, z in self.sad_screws:
            s = s.cut(cq.Workplane("XZ", origin=(0, d0 - 0.01, 0)).center(x, z)
                      .circle(M3_CLEAR / 2).extrude(-SAD_T - 1))
            s = s.cut(cq.Workplane("XZ", origin=(0, d0 + 4.0, 0)).center(x, z)
                      .circle(M3_HEAD[0] / 2).extrude(-SAD_T))
        return s

    # -- features --
    def floor_hole(self, body, x, y, dia, pad=False):
        if pad:   # thin the floor to SMA_PAD_T around a bulkhead
            body = body.cut(cq.Workplane("XY").workplane(offset=SMA_PAD_T).center(x, y)
                            .rect(16, 14).extrude(WALL - SMA_PAD_T + 0.01))
        return body.cut(cq.Workplane("XY").workplane(offset=-1).center(x, y).circle(dia / 2).extrude(WALL + 2))

    def roof_hole(self, body, x, y, dia):
        top_in = WALL + self.in_h
        body = body.cut(cq.Workplane("XY").workplane(offset=top_in - 0.01).center(x, y)
                        .rect(16, 14).extrude(WALL - SMA_PAD_T))
        return body.cut(cq.Workplane("XY").workplane(offset=top_in - 1).center(x, y)
                        .circle(dia / 2).extrude(WALL + 2))

    def staple(self, body, x, z):
        """Zip-tie staple on the inside of the back wall; the tie runs through a tunnel along X."""
        sx, sy, sz = STAPLE
        y1 = self.in_d_tub
        st = cq.Workplane("XY").box(sx, sy + 0.5, sz).translate((x, y1 - sy / 2 + 0.25, z))
        st = st.cut(cq.Workplane("XY").box(sx + 2, TIE_SLOT[0], TIE_SLOT[1])
                    .translate((x, y1 - sy / 2, z)))
        return body.union(st)

    def strap_loops(self, body, half_w, zc, h=26.0):
        """Velcro-strap loops on the back wall beside a battery holder."""
        for sx in (1, -1):
            loop = cq.Workplane("XY").box(4.0, 6.0, h).translate((sx * (half_w + 2.5), self.in_d_tub - 3.0, zc))
            loop = loop.cut(cq.Workplane("XY").box(5.0, 2.6, h - 4).translate((sx * (half_w + 2.5), self.in_d_tub - 3.4, zc)))
            body = body.union(loop)
        return body


def face_recess(body, y_face, x, z, shape, depth):
    """Recess cut into a lid face (face at y_face, recess going +Y into the wall)."""
    wp = cq.Workplane("XZ", origin=(0, y_face - 0.01, 0)).center(x, z)
    return body.cut(shape(wp).extrude(-depth))


def inner_pad(body, y_inner, x, z, w, h, t):
    """Thickening pad on the inside of the lid face (behind a recess)."""
    return body.union(cq.Workplane("XZ", origin=(0, y_inner - 0.01, 0)).center(x, z)
                      .rect(w, h).extrude(-t))


def slot_pair(body, y_front, t, x, z, across="x", pitch=None):
    """Two zip-tie slots through a plate (plate from y_front to y_front + t).
    across='x': slots side by side (tie wraps a cable/board running along Z);
    across='z': slots above and below (tie wraps along Z)."""
    pitch = pitch or 9.0
    for s in (-1, 1):
        if across == "x":
            cx, cz, w, h = x + s * pitch / 2, z, TIE_SLOT[0], TIE_SLOT[1]
        else:
            cx, cz, w, h = x, z + s * pitch / 2, TIE_SLOT[1], TIE_SLOT[0]
        body = body.cut(cq.Workplane("XZ", origin=(0, y_front - 1, 0)).center(cx, cz).rect(w, h).extrude(-(t + 2)))
    return body


# ===================================== shared v0.6 features ========================================
SMA_THREAD, SMA_FLANGE = 7.88, 1.65   # edge/end-launch SMA jack: flange + 1/4-36 thread (9.53 past the board edge)
SMA_GAP, SMA_WALL, SMA_SLACK = 0.5, 2.0, 1.0   # flange under the thinned roof pad, pad thickness, slot +-Y
GROMMET = dict(hole=15.9, od=22.2, id=9.5, h=11.0, panel=3.2)   # 5/8" rubber grommet (Lawson 52646 / Heyco G1133)
GROMMET_PAD = 26.0                # floor patch round the hole, brought to the grommet's 3.2 mm panel thickness


def grommet_floor(body, x, y):
    """5/8" grommet hole in the floor, the floor locally thickened from WALL to the 3.2 mm panel."""
    body = body.union(cq.Workplane("XY").workplane(offset=WALL - 0.01).center(x, y)
                      .circle(GROMMET_PAD / 2).extrude(GROMMET["panel"] - WALL + 0.01))
    return body.cut(cq.Workplane("XY").workplane(offset=-1).center(x, y).circle(GROMMET["hole"] / 2).extrude(WALL + 3))


def grommet_env(x, y, cable_d, cable_h):
    """Grommet inner flange (inside the box) + the cable rising through it, for the checks."""
    fl_h = (GROMMET["h"] - GROMMET["panel"]) / 2
    fl = cq.Workplane("XY").workplane(offset=GROMMET["panel"]).center(x, y).circle(GROMMET["od"] / 2).extrude(fl_h)
    cab = cq.Workplane("XY").workplane(offset=GROMMET["panel"] + fl_h).center(x, y).circle(cable_d / 2).extrude(cable_h)
    return fl, cab


def sma_roof_slot(body, box, x, y, width=7.0):
    """A board's own SMA jack through the top wall: pad thinned to SMA_WALL, hole slotted +-SMA_SLACK along Y."""
    top_in = WALL + box.in_h
    body = body.cut(cq.Workplane("XY").workplane(offset=top_in - 0.01).center(x, y)
                    .slot2D(14.0 + 2 * SMA_SLACK, 14.0, 90).extrude(WALL - SMA_WALL))
    return body.cut(cq.Workplane("XY").workplane(offset=top_in - 1).center(x, y)
                    .slot2D(width + 2 * SMA_SLACK, width, 90).extrude(WALL + 2))


def cradle(body, box, xc, zc, w, l, so):
    """Module cradle on the inside of the back wall, for boards without known hole positions:
    2 split rails (so high) under the long edges, 4 side guides, and a zip-tie bridge in the middle;
    the tie runs behind the board through the bridge and round its front."""
    y1 = box.in_d_tub
    for sx in (1, -1):
        for z0, z1 in ((zc - l / 2, zc - 4.0), (zc + 4.0, zc + l / 2)):
            body = body.union(cq.Workplane("XY").box(3.0, so + 0.5, z1 - z0)
                              .translate((xc + sx * (w / 2 - 1.5), y1 - so / 2 + 0.25, (z0 + z1) / 2)))
        for zz in (zc - l / 3, zc + l / 3):
            body = body.union(cq.Workplane("XY").box(2.0, so + 3.5, 8.0)
                              .translate((xc + sx * (w / 2 + 1.4), y1 - (so + 3.0) / 2 + 0.25, zz)))
    br = cq.Workplane("XY").box(8.0, so - 0.4 + 0.5, TIE_SLOT[1] + 2.4).translate((xc, y1 - (so - 0.4) / 2 + 0.25, zc))
    br = br.cut(cq.Workplane("XY").box(10.0, TIE_SLOT[0], TIE_SLOT[1]).translate((xc, y1 - TIE_SLOT[0] / 2, zc)))
    return body.union(br)


def sma_boot(box, x, y):
    """TPU washer between the top wall and the antenna; covers the +-1 mm slot."""
    return cq.Workplane("XY").workplane(offset=box.out_h).center(x, y).circle(7.0).circle(6.5 / 2).extrude(1.5)


# ===================================== gateway camera body =========================================
GW = Box(in_w=110.0, in_h=160.0, in_d_tub=66.0, in_d_lid=16.0, screws_side=3, screws_top=2)
FLOOR, TOP_IN = WALL, WALL + GW.in_h            # inside floor / ceiling (z)

# tray (plate in the XZ plane): back face rests on 4 bosses in the tub, 4 x M3 x 8 from the front
TRAY_T = 3.0
TRAY_BACK = 40.0                  # 26 mm behind the tray: 9704 (16.9 incl. rails) on the tray, modules on the back wall
TRAY_FRONT = TRAY_BACK - TRAY_T
TRAY_Z = (FLOOR + 19.0, TOP_IN - 2.0)   # 19 mm cable plenum under the tray (grommets, USB loop, Iridium plug)
TRAY_CH = 9.0                     # top corner chamfers (inner corner radius 7)
TRAY_HW = GW.in_w / 2 - 0.4
BOSS_W = 9.0                      # tray bosses on the side walls
TRAY_SCREWS = [(sx * (GW.in_w / 2 - BOSS_W / 2), z) for sx in (1, -1) for z in (30.0, 153.0)]

# Raspberry Pi 4 B on the tray front: board turned so its USB/RJ45 edge points down; powered on the GPIO 5 V pins.
# Board coords (official drawing, top view): x 0..85 from the SD-card edge to the USB edge,
# y 0..56 from the USB-C/HDMI edge to the GPIO edge; holes at x 3.5/61.5, y 3.5/52.5, M2.5.
# Front view: X = PI_X0 + y_board (USB-C on the left, GPIO on the right), Z = PI_ZTOP - x_board.
PI_X0, PI_ZTOP = -GW.in_w / 2 + 12.0, TOP_IN - 20.0
PI_HOLES = [(PI_X0 + yb, PI_ZTOP - xb) for xb in (3.5, 61.5) for yb in (3.5, 52.5)]
PI_BOSS = (7.5, 6.0)              # tray boss dia x height: the Pi sits 6 mm off the tray
PI_PEG = (2.45, 3.0)              # printed locating peg into the Pi's 2.7 mm holes (no M2.5 hardware)
PCB_T = 1.6
CLAMP_T, CLAMP_POST = 4.0, 8.0    # clamp bar thickness, post dia (M3 insert in the post top)
CLAMP_TOP_W = 9.0                 # top bar: presses the 4 mm board strip at the SD edge (GPIO header starts at x 7)
FINGER_W = 6.0                    # bottom finger on the left hole (61.5, 3.5): clears the audio jack (x <= 58)
PI_STACK = 35.0                   # space kept in front of the Pi (bench PiSugar, Dupont wires)
PI_USB_YB = 27.0                  # USB-A pair used for the 9704 cable (pairs at 9 / 27, RJ45 at 45.75)
CLAMP_POSTS_TOP = [(PI_X0 - 5.0, PI_ZTOP + 1.0), (PI_X0 + 56.0 + 5.0, PI_ZTOP + 1.0)]
CLAMP_POST_BOT = (PI_X0 - 5.5, PI_ZTOP - 61.5)   # on the hole row; clear of the audio jack (x <= 58) and RJ45 (x >= 66)

# RAK3272S breakout with its own screw SMA on the tip (25.4 x 32.3 board, 41.8 with the SMA, no holes): stands in
# two grooved guides on the tray front, top right, pin side to the front (Dupont), RAK3172 module side to the tray;
# slides up from below until the SMA flange meets the roof pad; the antenna nut then clamps it.
RAK_B = (25.4, 32.3, 1.6)         # board w x l x t (RAK datasheet)
RAK_SO = 3.5                      # board back (module side) off the tray front
RAK_FRONT = 22.5                  # header pins + Dupont housings in front of the board
RAK_X = 37.8                      # board centre; SMA 12.2 from one edge = 0.5 off centre -> 7.8 mm wide slot
RAK_Y = TRAY_FRONT - RAK_SO - RAK_B[2] / 2        # board mid-plane = SMA axis
RAK_TIP = TOP_IN + (WALL - SMA_WALL) - SMA_GAP - SMA_FLANGE
RAK_Z0 = RAK_TIP - RAK_B[1]
RAK_GUIDE = (2.25, 0.4, 0.25)     # guide wall width, lip over the board edge, groove beyond the edge (pins at 1.27)
RAK_DROP = 9.0                    # the board goes in this much low (SMA thread below the ceiling), then slides up

# RockBLOCK 9704 SMA variant (Ground Control STEP): PCB 47.8 x 52.0 x 1.51, top shield 4.4 high, underside
# (module, header, USB-C, SMA) 10.34 deep; SMA on a short edge, axis 6.39 below the PCB bottom face, 8.45 from a
# long edge, 7.2 past the PCB; USB-C on the other short edge, 16.3 from the same long edge.
# Mounted on the tray back: shield towards the tray on 2 rails, SMA edge down, SMA long edge on the right.
R97 = (47.8, 52.0, 1.51)
R97_X0, R97_Z0 = -GW.in_w / 2 + 2.0, 48.0       # left edge, SMA (bottom) edge
R97_RAIL = 5.0                    # PCB top face off the tray back (shield 4.4)
R97_PCB_Y = TRAY_BACK + R97_RAIL                # PCB top face
R97_SMA = (R97_X0 + R97[0] - 8.45, R97_PCB_Y + R97[2] + 6.39)
R97_USB_X = R97_X0 + R97[0] - 16.3
R97_TIES = (R97_X0 + 8.0, R97_X0 + 21.0)       # tie straps through the tray: clear of the SMA and the USB-C plug
SMA_PLUG = (10.0, 28.0)           # Iridium cable SMA plug: dia x length below the jack tip (LMR-240, OD 6.1)

# back-wall modules (cradles, zip-tie bridge)
XL = (26.3, 51.0, 14.0)           # XL4015 5 A buck: X x Z x Y (Handsontec datasheet)
XL_C = (9.0, 85.5)                # centre x, z
RLY = (17.0, 70.0, 18.0)          # Songle 3 V relay module: X x Z x height above the board (20 incl. pins)
RLY_C = (35.5, 95.0)
MOD_SO = 4.0                      # rails under the boards (solder pins hang beside the tie bridge)

# floor exits: 5/8" grommets in 3.2 mm patches; no vent (sealed + silica gel)
EXITS = {"iridium": R97_SMA,      # straight under the 9704 jack: the 1 m LMR-240 drops through it
         "link": (22.0, 24.0)}    # battery-box link (single-core wires twisted, heat-shrunk), under the tray front


def gw_tub():
    b = GW.tub()
    for x, y in EXITS.values():
        b = grommet_floor(b, x, y)
    b = sma_roof_slot(b, GW, RAK_X, RAK_Y, width=7.8)
    # tray bosses: on the side walls behind the tray, full depth to the back wall (print from the back)
    for x, z in TRAY_SCREWS:
        sx = 1 if x > 0 else -1
        b = b.union(cq.Workplane("XY").box(BOSS_W + 0.5, GW.in_d_tub - TRAY_BACK + 0.5, 12.0)
                    .translate((x + 0.25 * sx, (TRAY_BACK + GW.in_d_tub + 0.5) / 2, z)))
        b = b.cut(cq.Workplane("XZ", origin=(0, TRAY_BACK - 0.01, 0)).center(x, z)
                  .circle(M3_INSERT[0] / 2).extrude(-M3_INSERT[1]))
    b = cradle(b, GW, XL_C[0], XL_C[1], XL[0], XL[1], MOD_SO)
    b = cradle(b, GW, RLY_C[0], RLY_C[1], RLY[0], RLY[1], MOD_SO)
    b = GW.staple(b, EXITS["link"][0], FLOOR + 21.0)          # strain relief for the link wires
    return b


def gw_lid():
    b = GW.lid()
    yf, yi = -GW.d_lid, -GW.in_d_lid
    lens_z, pir_z = 128.0, 95.0
    lens_d = 24.0
    # pads behind the recesses keep >= 2 mm of wall everywhere
    b = inner_pad(b, yi, 0, lens_z, 72.0, 30.0, 2.0)
    b = inner_pad(b, yi, 0, pir_z, 42.0, 30.0, 2.0)
    b = face_recess(b, yf, 0, lens_z, lambda w: w.circle(lens_d / 2), 3.0)               # dummy lens
    b = face_recess(b, yf, 0, lens_z, lambda w: w.circle(lens_d / 2 + 5).circle(lens_d / 2 + 3.5), 1.0)
    b = face_recess(b, yf, 0, pir_z, lambda w: w.rect(36.0, 24.0), 2.0)                 # PIR window
    for i in range(4):                       # Fresnel look: grooves into the window floor (ridges would be islands)
        b = face_recess(b, yf, 0, pir_z - 12 + 4.8 + i * (24 - 9.6) / 3, lambda w: w.rect(34.0, 1.6), 3.0)
    for sx in (1, -1):                                                                   # IR-LED grids
        for c in range(3):
            for r in range(5):
                b = face_recess(b, yf, sx * (lens_d / 2 + 9 + c * 5), lens_z + (r - 2) * 5,
                                lambda w: w.circle(1.5), 1.5)
    b = face_recess(b, yf, 32.0, pir_z + 8, lambda w: w.circle(2.0), 1.5)               # status "LED"
    return b


def gw_tray():
    hw, (z0, z1), ch = TRAY_HW, TRAY_Z, TRAY_CH
    pts = [(-hw, z0), (hw, z0), (hw, z1 - ch), (hw - ch, z1), (-hw + ch, z1), (-hw, z1 - ch)]
    t = cq.Workplane("XZ", origin=(0, TRAY_FRONT, 0)).polyline(pts).close().extrude(-TRAY_T)
    for x, z in TRAY_SCREWS:
        t = t.cut(cq.Workplane("XZ", origin=(0, TRAY_FRONT - 1, 0)).center(x, z).circle(M3_CLEAR / 2).extrude(-TRAY_T - 2))
    # cable notch, right edge: RAK Dupont wires to the relay / XL4015 / link behind the tray
    t = t.cut(cq.Workplane("XY").box(7.0, TRAY_T + 2, 14.0, centered=False).translate((hw - 6, TRAY_FRONT - 1, 92.0)))
    # Pi bosses with printed locating pegs (no M2.5 hardware)
    for x, z in PI_HOLES:
        t = t.union(cq.Workplane("XZ", origin=(0, TRAY_FRONT + 0.01, 0)).center(x, z)
                    .circle(PI_BOSS[0] / 2).extrude(PI_BOSS[1]))
        t = t.union(cq.Workplane("XZ", origin=(0, TRAY_FRONT - PI_BOSS[1] + 0.01, 0)).center(x, z)
                    .circle(PI_PEG[0] / 2).extrude(PI_PEG[1]))
    # clamp posts: top face flush with the Pi's front face, M3 heat-set insert from the front
    post_h = PI_BOSS[1] + PCB_T
    for x, z in CLAMP_POSTS_TOP + [CLAMP_POST_BOT]:
        t = t.union(cq.Workplane("XZ", origin=(0, TRAY_FRONT + 0.01, 0)).center(x, z)
                    .circle(CLAMP_POST / 2).extrude(post_h))
        t = t.cut(cq.Workplane("XZ", origin=(0, TRAY_FRONT - post_h - 0.01, 0)).center(x, z)
                  .circle(M3_INSERT[0] / 2).extrude(-M3_INSERT[1]))
    # RAK3272S guides: a back block (behind the board edge), an outer wall, and a front lip only in the band above
    # the header pins (board z 21.8..24.15: the Dupont housings reach the board edge below that). The board goes in
    # from the front RAK_DROP low (SMA clear of the roof), then slides up into the lips and the roof slot.
    gw_, lip, gr = RAK_GUIDE
    gz0, gz1 = RAK_Z0 - RAK_DROP - 2.0, RAK_Z0 + 24.15         # top kept inside the tray's corner chamfer
    yb_back, yb_front = TRAY_FRONT - RAK_SO, TRAY_FRONT - RAK_SO - RAK_B[2]
    ylip = yb_front - 0.15 - 1.2                               # lip front face
    for sx in (1, -1):
        xe = RAK_X + sx * RAK_B[0] / 2                         # board edge
        xo = xe + sx * (gr + gw_)                              # outer face of the guide
        def blk(xa, xb, ya, yb, za, zb):
            return cq.Workplane("XY").box(abs(xb - xa), yb - ya, zb - za, centered=False) \
                .translate((min(xa, xb), ya, za))
        g = blk(xe - sx * 0.3, xo, yb_back + 0.15, TRAY_FRONT + 0.01, gz0, gz1)          # back block
        g = g.union(blk(xe + sx * gr, xo, ylip, yb_back + 0.16, gz0, gz1))              # outer wall
        g = g.union(blk(xe - sx * lip, xe + sx * gr + sx * 0.01, ylip, yb_front - 0.15,
                        RAK_Z0 + 21.8, gz1))                                            # front lip (top band)
        t = t.union(g)
    # zip-tie slots (through the plate, usable from both sides)
    yf, tt = TRAY_FRONT, TRAY_T
    t = slot_pair(t, yf, tt, PI_X0 + PI_USB_YB, z0 + 6.0)                # Pi USB-A -> 9704 cable, under the plug
    t = slot_pair(t, yf, tt, hw - 9.0, 84.0)                            # RAK wires, right side
    t = slot_pair(t, yf, tt, hw - 9.0, 112.0)
    for x in R97_TIES:                                                  # straps round the 9704
        t = slot_pair(t, yf, tt, x, R97_Z0 + R97[1] / 2, across="z", pitch=R97[1] + 4.0)
    for z in (112.0, 128.0):                                            # spare tie slots (harness wiring)
        t = slot_pair(t, yf, tt, 10.0, z, across="z", pitch=12.0)
    return t


def _bar(x0, x1, zc, w, holes, peg_reliefs):
    """Flat clamp bar lying on the Pi's front face (y = PCB front), M3 counterbored holes, peg-tip reliefs."""
    yf = TRAY_FRONT - PI_BOSS[1] - PCB_T
    b = cq.Workplane("XY").box(x1 - x0, CLAMP_T, w).translate(((x0 + x1) / 2, yf - CLAMP_T / 2, zc))
    b = b.edges("|Y").fillet(2.0)
    for x, z in holes:
        b = b.cut(cq.Workplane("XZ", origin=(0, yf + 0.01, 0)).center(x, z).circle(M3_CLEAR / 2).extrude(CLAMP_T + 1))
        b = b.cut(cq.Workplane("XZ", origin=(0, yf - 1.2, 0)).center(x, z).circle(M3_HEAD[0] / 2).extrude(CLAMP_T))
    for x, z in peg_reliefs:   # the peg tips stand 1.4 mm proud of the board
        b = b.cut(cq.Workplane("XZ", origin=(0, yf + 0.01, 0)).center(x, z).circle(1.8).extrude(PI_PEG[1] - PCB_T + 0.6))
    return b


def gw_pi_clamp_top():
    (xa, z), (xb, _) = CLAMP_POSTS_TOP
    return _bar(xa - 5.0, xb + 5.0, PI_ZTOP, CLAMP_TOP_W, CLAMP_POSTS_TOP,
                [(x, zz) for x, zz in PI_HOLES if zz > PI_ZTOP - 10])


def gw_pi_clamp_bottom():
    xp, zp = CLAMP_POST_BOT
    hole = (PI_X0 + 3.5, PI_ZTOP - 61.5)
    return _bar(xp - 5.0, hole[0] + 4.0, hole[1], FINGER_W, [CLAMP_POST_BOT], [hole])


def gw_r9704_frame():
    """Spacer frame between the tray back and the 9704: 2 rails under the long edges (clear of the top shield),
    a ledge under the SMA edge, 2 crossbars outside the tie slots. Held by the 2 module ties (+ VHB if wanted);
    a separate part because rails on the tray back would lift the tray off the bed. Prints flat, tray side down."""
    y0 = TRAY_BACK
    f = None
    for xr in (R97_X0, R97_X0 + R97[0] - 2.0):
        r = _box(xr, xr + 2.0, y0, y0 + R97_RAIL, R97_Z0, R97_Z0 + R97[1])
        r = r.union(_box(xr, xr + 2.0, y0, y0 + R97_RAIL + R97[2] + 1.0, R97_Z0 - 2.0, R97_Z0))     # ledge
        f = r if f is None else f.union(r)
    xa, xb = R97_X0, R97_X0 + R97[0]
    for za, zb in ((R97_Z0 - 10.0, R97_Z0 - 4.5), (R97_Z0 + R97[1] + 4.5, R97_Z0 + R97[1] + 10.0)):
        f = f.union(_box(xa, xb, y0, y0 + 3.0, za, zb))                                            # crossbars
    f = f.union(_box(xa, xa + 2.0, y0, y0 + 3.0, R97_Z0 - 10.0, R97_Z0 + R97[1] + 10.0))           # side bars
    f = f.union(_box(xb - 2.0, xb, y0, y0 + 3.0, R97_Z0 - 10.0, R97_Z0 + R97[1] + 10.0))
    return f


def gw_rak_boot():
    return sma_boot(GW, RAK_X, RAK_Y)


# ===================================== battery box (v0.6, bought holders) ==========================
# Pi + 9704 pack: 4 x 8xAA holders (2 layers of 4 cells, 12 V, 9 V snap), the 4 x 8S strings in parallel
# -> Nilight 5x20 fuse (3 A) -> link -> relay COM in the camera body. 2 rows (Z) x 2 layers (Y) against the back
# wall, snaps assumed on the top end (14 mm kept above each holder). Front layer: the RAK's 2 x 2xAA (2S2P) in front
# of the lower row, the fuse holder in front of the upper row. Everything sits on 2 floor ribs; the link grommet is
# in the floor between them and the wires run forward under the holders and up the front layer.
H8 = (61.0, 64.0, 32.0)           # 8xAA holder envelope: X x Z x Y (consensus of listings, PART_DIMENSIONS.md)
SNAP_ZONE = 14.0                  # 9 V snap + leads above each holder
H2 = (58.5, 32.4, 14.6)           # WAYLLSHINE 2xAA: X x Z x Y
FUSE5 = (48.0, 12.0)              # Nilight 5x20 inline holder: length (X) x dia (+ 16 AWG leads)
GROM_ZONE = 10.0                  # floor ribs: cable space under the holders
H_GAP = 0.6
MARGIN = 5.5                      # velcro loops beside the holders
BB = Box(in_w=round(H8[0] + 2 * MARGIN), in_h=round(GROM_ZONE + 2 * (H8[1] + SNAP_ZONE) + 2.0 + 3.0),
         in_d_tub=round(2 * (H8[2] + H_GAP) + H2[2] + 2.0), in_d_lid=8.0, screws_side=3, screws_top=2,
         lug_z=(0.15, 0.88), strap_z=(0.3, 0.72), insert_dz=0.0)
ROW_Z = (WALL + GROM_ZONE, WALL + GROM_ZONE + H8[1] + SNAP_ZONE + 2.0)          # holder bottoms
LAYER_Y = (BB.in_d_tub - 0.3 - H8[2], BB.in_d_tub - 0.3 - 2 * H8[2] - H_GAP)   # holder front faces (back, front layer)
FRONT_Y = (LAYER_Y[1] - H_GAP - H2[2], LAYER_Y[1] - H_GAP)                     # front layer y range
RAK_HZ = (ROW_Z[0], ROW_Z[0] + H2[1] + 1.0)                                    # 2xAA holder bottoms
FUSE_C = (0.0, (FRONT_Y[0] + FRONT_Y[1]) / 2, ROW_Z[1] + H8[1] / 2)
RIB_X = 22.0
BB_GROMMET = (0.0, BB.in_d_tub / 2)


def _loop(body, box, x, zc, h=40.0):
    """Velcro / tie loop on the back wall, centred at x."""
    lp = cq.Workplane("XY").box(4.0, 6.0, h).translate((x, box.in_d_tub - 3.0, zc))
    lp = lp.cut(cq.Workplane("XY").box(5.0, 2.6, h - 4).translate((x, box.in_d_tub - 3.4, zc)))
    return body.union(lp)


def bb_tub():
    b = BB.tub()
    b = grommet_floor(b, *BB_GROMMET)
    for sx in (1, -1):                                         # floor ribs the holders stand on
        b = b.union(cq.Workplane("XY").box(4.0, BB.in_d_tub - 1.0, GROM_ZONE + 0.01, centered=(True, False, False))
                    .translate((sx * RIB_X, 1.0, WALL - 0.01)))
    for z0 in ROW_Z:                                           # velcro bands round each row (both layers)
        for f in (0.3, 0.72):
            for sx in (1, -1):
                b = _loop(b, BB, sx * (H8[0] / 2 + 2.5), z0 + f * H8[1], h=30.0)
    for sx in (1, -1):                                         # tie loops on the side walls for the fuse leads
        x = sx * (BB.in_w / 2 - 2.5)
        st = cq.Workplane("XY").box(5.5, 8.0, 10.0).translate((x, FUSE_C[1], FUSE_C[2]))
        st = st.cut(cq.Workplane("XY").box(2.6, 4.6, 12.0).translate((x - sx * 0.6, FUSE_C[1], FUSE_C[2])))
        b = b.union(st)
    return b


def bb_lid():
    b = BB.lid()
    yf = -BB.d_lid
    for i in range(4):                                         # grip ribs look (recessed grooves)
        b = face_recess(b, yf, 0, BB.cz - 24 + i * 16, lambda w: w.rect(BB.in_w - 16, 3.0), 1.0)
    return b


# ===================================== contents (for checks) ======================================
def _box(x0, x1, y0, y1, z0, z1):
    return cq.Workplane("XY").box(x1 - x0, y1 - y0, z1 - z0, centered=False).translate((x0, y0, z0))


def gw_contents():
    pi_y0 = TRAY_FRONT - PI_BOSS[1]
    sx, sy = R97_SMA
    c = {
        # field Pi: board, ports, GPIO header + Dupont wires (5 V in, UART), low left-edge parts
        "pi_pcb": _box(PI_X0, PI_X0 + 56, pi_y0 - PCB_T, pi_y0, PI_ZTOP - 85, PI_ZTOP).cut(
            cq.Workplane("XZ", origin=(0, pi_y0 + 1, 0)).pushPoints(PI_HOLES).circle(1.35).extrude(PCB_T + 2)),
        "pi_ports": _box(PI_X0, PI_X0 + 56, pi_y0 - PCB_T - 16.0, pi_y0 - PCB_T, PI_ZTOP - 88, PI_ZTOP - 66),
        "pi_gpio": _box(PI_X0 + 49.2, PI_X0 + 55.8, pi_y0 - PCB_T - 8.5, pi_y0 - PCB_T, PI_ZTOP - 59.3, PI_ZTOP - 5.8),
        "pi_gpio_wires": _box(PI_X0 + 49.2, PI_X0 + 55.8, pi_y0 - PCB_T - 25.0, pi_y0 - PCB_T - 8.5, PI_ZTOP - 59.3, PI_ZTOP - 5.8),
        "pi_left_parts": _box(PI_X0 - 1.0, PI_X0 + 15.0, pi_y0 - PCB_T - 7.0, pi_y0 - PCB_T, PI_ZTOP - 58.0, PI_ZTOP - 7.0),
        "pi_spare_space": _box(PI_X0, PI_X0 + 56, pi_y0 - PI_STACK, pi_y0 - PCB_T - 25.0, PI_ZTOP - 58, PI_ZTOP - 7),
        "pi_usba_plug": _box(PI_X0 + PI_USB_YB - 8, PI_X0 + PI_USB_YB + 8, pi_y0 - 33, pi_y0 - 17,
                             PI_ZTOP - 85 - 30, PI_ZTOP - 85),
        "sd_finger_space": _box(PI_X0, PI_X0 + 56, pi_y0 - PCB_T, TRAY_FRONT, PI_ZTOP + 0.5, TOP_IN - 2),
        # RAK3272S: board (square part + taper), pins + Dupont in front, SMA flange + thread through the roof
        "rak_board": _box(RAK_X - RAK_B[0] / 2, RAK_X + RAK_B[0] / 2, RAK_Y - RAK_B[2] / 2, RAK_Y + RAK_B[2] / 2,
                          RAK_Z0, RAK_Z0 + 24.7).union(
                     _box(RAK_X - 5.1, RAK_X + 5.1, RAK_Y - RAK_B[2] / 2, RAK_Y + RAK_B[2] / 2, RAK_Z0 + 24.7, RAK_TIP)),
        "rak_module": _box(RAK_X - 8.0, RAK_X + 8.0, RAK_Y + RAK_B[2] / 2, TRAY_FRONT - 0.5, RAK_Z0 + 4.0, RAK_Z0 + 20.0),
        "rak_dupont": _box(RAK_X - RAK_B[0] / 2 + 0.2, RAK_X + RAK_B[0] / 2 - 0.2, RAK_Y - RAK_B[2] / 2 - RAK_FRONT,
                           RAK_Y - RAK_B[2] / 2, RAK_Z0 + 0.4, RAK_Z0 + 21.6),   # 2 x 9 pins: 1.72..20.32 + 1.27
        "rak_sma": _box(RAK_X - 4.8, RAK_X + 4.8, RAK_Y - 3.96, RAK_Y + 3.96, RAK_TIP, RAK_TIP + SMA_FLANGE).union(
                   cq.Workplane("XY").workplane(offset=RAK_TIP + SMA_FLANGE).center(RAK_X, RAK_Y).circle(3.2).extrude(SMA_THREAD)),
        # RockBLOCK 9704: shield side (tray), PCB, underside; SMA jack + Iridium plug straight down; USB-C plug on top
        "r9704_shield": _box(R97_X0 + 2.9, R97_X0 + R97[0] - 2.9, TRAY_BACK + 0.5, R97_PCB_Y, R97_Z0 + 2.0, R97_Z0 + R97[1] - 2.0),
        "r9704_pcb": _box(R97_X0, R97_X0 + R97[0], R97_PCB_Y, R97_PCB_Y + R97[2], R97_Z0, R97_Z0 + R97[1]),
        "r9704_under": _box(R97_X0 + 0.5, R97_X0 + R97[0] - 0.5, R97_PCB_Y + R97[2], R97_PCB_Y + R97[2] + 10.34,
                            R97_Z0 + 0.5, R97_Z0 + R97[1]),
        "r9704_sma": cq.Workplane("XY").workplane(offset=R97_Z0 - 7.2).center(sx, sy).circle(3.2).extrude(7.2),
        "iridium_plug": cq.Workplane("XY").workplane(offset=R97_Z0 - 7.2 - SMA_PLUG[1]).center(sx, sy)
                        .circle(SMA_PLUG[0] / 2).extrude(SMA_PLUG[1]),
        "r9704_usbc_plug": _box(R97_USB_X - 6.5, R97_USB_X + 6.5, R97_PCB_Y - 1.0, R97_PCB_Y + 7.5,
                                R97_Z0 + R97[1], R97_Z0 + R97[1] + 30.0),
        # back-wall modules
        "xl4015": _box(XL_C[0] - XL[0] / 2, XL_C[0] + XL[0] / 2, GW.in_d_tub - MOD_SO - XL[2], GW.in_d_tub - MOD_SO,
                       XL_C[1] - XL[1] / 2, XL_C[1] + XL[1] / 2),
        "relay_module": _box(RLY_C[0] - RLY[0] / 2, RLY_C[0] + RLY[0] / 2, GW.in_d_tub - MOD_SO - RLY[2], GW.in_d_tub - MOD_SO,
                             RLY_C[1] - RLY[1] / 2, RLY_C[1] + RLY[1] / 2),
    }
    c["grommet_iridium"], c["iridium_cable"] = grommet_env(sx, sy, 6.1, R97_Z0 - 7.2 - SMA_PLUG[1] - FLOOR - 4.0)
    c["grommet_link"], c["link_cable"] = grommet_env(*EXITS["link"], 9.0, 10.0)
    return c


GW_MATING = {("r9704_pcb", "r9704_sma"), ("r9704_sma", "iridium_plug"), ("grommet_iridium", "iridium_cable"),
             ("iridium_plug", "iridium_cable"), ("grommet_link", "link_cable"), ("pi_ports", "pi_usba_plug"),
             ("pi_gpio", "pi_gpio_wires"), ("r9704_pcb", "r9704_usbc_plug"), ("r9704_under", "r9704_usbc_plug"),
             ("rak_board", "rak_sma"), ("rak_board", "rak_module"), ("rak_board", "rak_dupont"),
             ("r9704_shield", "r9704_pcb"), ("r9704_pcb", "r9704_under")}


def bb_contents():
    c = {}
    for r, z0 in enumerate(ROW_Z):
        for l, yf in enumerate(LAYER_Y):
            c["h8_r%d_l%d" % (r, l)] = _box(-H8[0] / 2, H8[0] / 2, yf, yf + H8[2], z0, z0 + H8[1])
            c["snap_r%d_l%d" % (r, l)] = _box(-15.0, 15.0, yf, yf + H8[2], z0 + H8[1], z0 + H8[1] + SNAP_ZONE)
    for i, z0 in enumerate(RAK_HZ):
        c["h2_%d" % i] = _box(-H2[0] / 2, H2[0] / 2, FRONT_Y[0], FRONT_Y[1], z0, z0 + H2[1])
    c["fuse"] = (cq.Workplane("YZ", origin=(-FUSE5[0] / 2, 0, 0)).center(FUSE_C[1], FUSE_C[2])
                 .circle(FUSE5[1] / 2).extrude(FUSE5[0]))
    c["grommet"], c["link_cable"] = grommet_env(*BB_GROMMET, 9.0, GROM_ZONE - (GROMMET["h"] - GROMMET["panel"]) / 2 - 0.5)
    return c


BB_MATING = {("grommet", "link_cable")}


PARTS = {
    "tub": gw_tub, "lid": gw_lid, "gasket_TPU": GW.gasket, "saddle": GW.saddle, "tray": gw_tray,
    "pi_clamp_top": gw_pi_clamp_top, "pi_clamp_bottom": gw_pi_clamp_bottom, "r9704_frame": gw_r9704_frame, "rak_sma_boot_TPU": gw_rak_boot,
    "batt_tub": bb_tub, "batt_lid": bb_lid, "batt_gasket_TPU": BB.gasket, "batt_saddle": BB.saddle,
}
# print orientation: rotation about X (deg), then dropped onto the bed
#   tubs: back down; lids: face down (all face details are recesses); saddles: flat face down;
#   tray: back down (bosses up); gaskets: flat
PRINT_ROT = {"tub": -90, "lid": 90, "gasket_TPU": 90, "saddle": 90, "tray": -90,
             "pi_clamp_top": 90, "pi_clamp_bottom": 90, "r9704_frame": 90, "rak_sma_boot_TPU": 0,
             "batt_tub": -90, "batt_lid": 90, "batt_gasket_TPU": 90, "batt_saddle": 90}
# the battery box hangs under the camera body on the same tree (assembly only)
BB_OFFSET = (0.0, GW.d_tub - BB.d_tub, -(BB.out_h + 2 * FL_W + 40.0))


def print_pose(name, b):
    p = b.rotate((0, 0, 0), (1, 0, 0), PRINT_ROT[name])
    bb = p.val().BoundingBox()
    return p.translate((-(bb.xmin + bb.xmax) / 2, -(bb.ymin + bb.ymax) / 2, -bb.zmin))


def vol(a, b):
    try:
        r = a.intersect(b)
        return r.val().Volume() if r.vals() else 0.0
    except Exception:
        return 0.0


def check(parts):
    """Overlap checks: parts vs contents, contents vs contents, part vs part, and the tray path (all ~0 mm3)."""
    bad = 0
    gwc, bbc = gw_contents(), bb_contents()
    tray_side = ("rak_board", "rak_module", "rak_dupont", "rak_sma", "r9704_shield", "r9704_pcb", "r9704_under",
                 "r9704_sma", "r9704_usbc_plug")
    groups = [(("tub", "lid", "tray", "pi_clamp_top", "pi_clamp_bottom", "r9704_frame"), gwc, GW_MATING),
              (("batt_tub", "batt_lid"), bbc, BB_MATING)]
    for names, contents, _ in groups:
        for pn in names:
            for cn, c in contents.items():
                if pn == "tray" and cn == "rak_board":
                    continue                                   # the board edges sit in the guide grooves (checked below)
                v = vol(parts[pn], c)
                if v > 1.0:
                    print("  OVERLAP %-15s x %-16s %8.1f mm3" % (pn, cn, v))
                    bad += 1
    for names, contents, mating in groups:                     # contents must not collide with each other either
        items = list(contents.items())
        for i in range(len(items)):
            for j in range(i + 1, len(items)):
                a, b = items[i][0], items[j][0]
                if (a, b) in mating or (b, a) in mating:
                    continue
                v = vol(items[i][1], items[j][1])
                if v > 1.0:
                    print("  CLASH   %-16s x %-16s %8.1f mm3" % (a, b, v))
                    bad += 1
    # RAK board in its guides: only the 0.4 mm edge strips may touch the grooves (no solid overlap)
    v = vol(parts["tray"], gwc["rak_board"])
    print("  tray guides x rak_board %.2f mm3" % v)
    bad += v > 0.5
    for a, b in (("tub", "lid"), ("tub", "tray"), ("lid", "tray"), ("tub", "saddle"),
                 ("pi_clamp_top", "tray"), ("pi_clamp_bottom", "tray"), ("pi_clamp_top", "lid"), ("pi_clamp_bottom", "lid"),
                 ("tub", "rak_sma_boot_TPU"), ("r9704_frame", "tray"), ("r9704_frame", "tub"),
                 ("batt_tub", "batt_lid"), ("batt_tub", "batt_saddle")):
        v = vol(parts[a], parts[b])
        print("  %-15s x %-16s %8.2f mm3" % (a, b, v))
        bad += v > 1.0
    # tray with the 9704 (and its cable plug) slides in from the front; the RAK goes in afterwards
    m = parts["tray"].union(parts["r9704_frame"])
    for cn in ("r9704_shield", "r9704_pcb", "r9704_under", "r9704_sma", "iridium_plug", "r9704_usbc_plug"):
        m = m.union(gwc[cn])
    fixed = parts["tub"].union(gwc["xl4015"]).union(gwc["relay_module"])
    worst = max(vol(m.translate((0, -dy, 0)), fixed) for dy in range(0, 75, 3))
    print("  tray + 9704 slid in from the front: worst %.1f mm3" % worst)
    bad += worst > 1.0
    # RAK (with its Dupont housings) goes in from the front RAK_DROP low, then slides up into the lips and the roof slot
    rak = gwc["rak_board"].union(gwc["rak_module"]).union(gwc["rak_sma"]).union(gwc["rak_dupont"])
    fixed = parts["tub"].union(parts["tray"])
    w_in = max(vol(rak.translate((0, -dy, -RAK_DROP)), fixed) for dy in range(3, 40, 3))
    w_up = max(vol(rak.translate((0, 0, -RAK_DROP * f / 6)), fixed) for f in range(7))
    print("  RAK in from the front %.0f mm low: worst %.1f mm3; slid up: worst %.1f mm3 (board edges in the grooves)"
          % (RAK_DROP, w_in, w_up))
    bad += (w_in > 1.0) + (w_up > 1.0)
    print("check: %s" % ("OK" if not bad else "%d problem(s)" % bad))
    return bad


def views(parts, outdir):
    """SVG views of the assembly (front without lid, side, back, battery box open) for a visual check."""
    os.makedirs(outdir, exist_ok=True)
    body = parts["tub"].union(parts["tray"])
    for cn, c in gw_contents().items():
        body = body.union(c)
    batt = parts["batt_tub"]
    for cn, c in bb_contents().items():
        batt = batt.union(c)
    opts = {"showAxes": False, "strokeWidth": 0.3, "showHidden": False, "width": 700, "height": 700}
    for name, shape, pdir in (
            ("front_open", body, (0, -1, 0)), ("back", parts["tub"].union(parts["saddle"]), (0, 1, 0)),
            ("side", body.union(parts["lid"]).union(parts["saddle"]), (1, 0, 0)),
            ("iso", body.union(parts["saddle"]), (-1, -1.2, 0.8)), ("lid_face", parts["lid"], (0, -1, 0)),
            ("tray", parts["tray"], (-0.6, -1, 0.5)), ("tray_back", parts["tray"], (0.6, 1, 0.5)),
            ("batt_open", batt, (0, -1, 0)), ("batt_iso", batt, (-1, -1.2, 0.8))):
        cq.exporters.export(shape, os.path.join(outdir, "gateway_%s.svg" % name),
                            opt=dict(opts, projectionDir=pdir))


if __name__ == "__main__":
    here = os.path.dirname(os.path.abspath(__file__))
    out = os.path.join(here, "out")
    os.makedirs(out, exist_ok=True)
    print("gateway body: outside %.0f x %.0f mm, depth %.0f mm + saddle %.0f; inside %.0f x %.0f x %.0f"
          % (GW.out_w, GW.out_h, GW.d_lid + GW.d_tub, SAD_T, GW.in_w, GW.in_h, GW.in_d_lid + GW.in_d_tub))
    print("battery box : outside %.0f x %.0f mm, depth %.0f mm + saddle %.0f; inside %.0f x %.0f x %.0f"
          % (BB.out_w, BB.out_h, BB.d_lid + BB.d_tub, SAD_T, BB.in_w, BB.in_h, BB.in_d_lid + BB.in_d_tub))
    print("gasket squeeze %.1f mm (%.0f %%)" % (SQUEEZE, 100 * SQUEEZE / GASKET_H))
    parts = {}
    for name, fn in PARTS.items():
        b = fn()
        parts[name] = b
        bb = b.val().BoundingBox()
        print("%-16s %6.1f x %6.1f x %6.1f mm, %6.1f cm3" % (name, bb.xlen, bb.ylen, bb.zlen, b.val().Volume() / 1000))
    if "--check" in sys.argv:
        check(parts)
    if "--views" in sys.argv:
        views(parts, os.path.join(out, "views"))
    asm = cq.Assembly(name="pangomesh_gateway")
    for name, b in parts.items():
        cq.exporters.export(b, os.path.join(out, f"gateway_{name}.step"))
        pp = print_pose(name, b)
        cq.exporters.export(pp, os.path.join(out, f"gateway_{name}_print.step"))
        cq.exporters.export(pp, os.path.join(out, f"gateway_{name}.stl"), tolerance=0.02, angularTolerance=0.1)
        asm.add(b, name=name, loc=cq.Location(cq.Vector(*BB_OFFSET)) if name.startswith("batt") else None)
    for cn, c in gw_contents().items():
        asm.add(c, name="c_" + cn, color=cq.Color(0.3, 0.6, 0.3))
    for cn, c in bb_contents().items():
        asm.add(c, name="cb_" + cn, loc=cq.Location(cq.Vector(*BB_OFFSET)), color=cq.Color(0.3, 0.3, 0.7))
    asm.export(os.path.join(out, "gateway_assembly.step"))

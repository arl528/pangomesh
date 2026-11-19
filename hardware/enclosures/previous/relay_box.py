"""PangoMesh relay box: a LoRa relay disguised as a trail camera (brief: docs/mesh/ENCLOSURE_BRIEF.md).

Contents: Nucleo-L476RG + SX1262 shield (on a removable tray), 4 x 18650 1S4P holder against
the back, 3.3 V regulator. Antenna on an SMA bulkhead on top ("cellular antenna"), 2 x PG7
glands + 1 vent in the bottom only.

Parts (all PETG for the prototype, ASA for the field; gasket in TPU):
  tub      back shell, holds everything; tongue on the rim, M3 heat-set inserts in the flange,
           rain roof over the top seam, PG7 + vent holes in the bottom, SMA hole on top.
  lid      front shell: dummy lens, PIR window, IR-LED grid, brow; gasket groove in the rim.
  gasket   TPU ring that sits in the lid groove.
  saddle   trunk side: concave V, 25 mm strap tunnel, 1/4"-20 insert; screwed to the tub back.
  tray     removable board tray, slid in from the front and screwed to 4 side bosses.

v0.3 (2026-10-16, defects found in a design review): 2 mm pad behind the face recesses (the
lens recess went through the 3 mm face), PIR grooves instead of ridges (islands face down), rain roof
0.4 mm clear of the lid flange (it overlapped), tray on side bosses (the front rails blocked it).

Coordinates: X = width (right as seen from the front), Y = depth (0 = seam, lid towards -Y,
tub towards +Y), Z = height (0 = outside bottom). Units mm.
Run with: cadenv/bin/python relay_box.py   (needs cadquery)
"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cadquery as cq

# ---------------- interior / contents ----------------------------------------------------------
# v0.7 (2026-11-11, bought parts, PART_DIMENSIONS.md): 6 AA as 2S3P = 3 WAYLLSHINE 2xAA holders (58.5 x 32.4 x 14.6,
# leads 145 mm) lying flat against the back wall, one above the other, held by velcro bands; the 3 holders are
# wired in parallel. Shield SMA position from the Semtech design files (axis on the Nucleo centre line, 13.85 above
# the Nucleo PCB bottom +-1, thread tip 24.3 past the Nucleo end). Interior 32 mm lower than v0.6.
# ST-LINK stays on the Nucleo: full board footprint, USB/SWD with the lid off.
# (v0.6 printed-holder version kept as relay_box_v0_6.py, v0.5 D cells as relay_box_v0_5.py)
IN_W, IN_H = 90.0, 120.0          # interior width, height: ~22 under the USB (90 deg mini-B), SMA through the top wall
PREFIX = "relay"
HOLDER2 = (58.5, 32.4, 14.6)      # 2xAA holder body: L (X) x W (Z) x T (Y), listing
N_HOLDERS = 3                     # 2S3P
HOLDER_GAP = 1.5                  # between the holders (Z)
TRAY_BACK_Y = 41.0                # tray back face (tray centre 39.75 + 1.25)
IN_D_TUB = round(TRAY_BACK_Y + 2.0 + HOLDER2[2] + 0.3, 1)    # tray, 2 mm gap, holders against the back wall
IN_D_LID = 12.0
WALL = 3.0                        # <= 3 mm walls (RF-friendly)
R_OUT = 10.0                      # outer corner radius (front view)

# seam flange, seal, screws
FL_W = 10.0                       # flange width outside the wall
FL_T_TUB, FL_T_LID = 8.0, 6.0     # flange thickness along Y
TONGUE_W, TONGUE_H = 1.6, 0.3     # tongue on the tub rim: gasket squeeze = 2.8 - 2.2 + 0.3 = 0.9 mm (32 %)
GROOVE_W, GROOVE_D = 2.6, 2.2     # gasket groove in the lid rim
GASKET_W, GASKET_H = 2.4, 2.8     # printed TPU gasket (0.6 mm squeeze)
SEAL_OFF = WALL + 1.8             # seal centre line, measured outward from the inner wall
M3_INSERT = (4.0, 6.0)            # M3 heat-set insert hole: dia x depth (short CNC-kitchen style)
M3_CLEAR, M3_HEAD = 3.4, (6.2, 3.2)
SCREW_INSET = WALL + FL_W - 4.2   # screw centre from the inner wall (clear of the groove)

# exits
PG7_HOLE = 12.7                   # PG7 gland thread
BOTTOM_EXITS = []                 # v0.5: no vent (none sold locally): sealed box + silica gel; no glands
VENT_HOLE = 12.3                  # M12 x 1.5 vent plug
SMA_HOLE = 7.0                    # the shield's own SMA jack (1/4-36, 6.35) passes the top wall; no pigtail
SMA_SLACK = 1.0                   # hole is a slot, +-1 mm along Y: SMA height above the Nucleo is +-1 (pin seating)
SMA_THREAD = 7.88                 # Cinch 142-0701-841 end-launch: 9.53 past the shield edge = 1.65 flange + thread
SMA_FLANGE = 1.65
SMA_TIP = 106.8                   # thread tip above the Nucleo USB edge (82.5 board + 24.3 past the D0/A5 end)
SMA_GAP = 0.5                     # flange face below the inside of the top wall
SMA_WALL = 2.0                    # top wall thinned round the hole: 7.9 - 0.5 - 2 = 5.4 mm of thread outside
SHIELD_SMA_H = 13.85              # SMA axis above the Nucleo PCB bottom face (Semtech design files, +-1)
SHIELD_SMA_X = 34.98              # SMA axis, Nucleo top-view x (on the board centre line)
ROOF = 5.0                        # rain roof: tub top lip reaching over the lid's top flange
ROOF_GAP = 0.4                    # roof clearance above the lid flange

# trail-cam face (on the lid)
LENS_D, LENS_DEPTH = 22.0, 3.0
FACE_PAD = 2.0                    # inner pad behind the face details
PIR = (34.0, 22.0, 2.0)           # w x h x depth
IR_GRID = (3, 4, 3.0, 5.0)        # cols, rows, hole dia, pitch
BROW = (IN_W + 2 * WALL - 10, 9.0, 4.0)   # width, projection, thickness

# saddle (trunk side)
SAD_T = 14.0                      # saddle thickness at the edges
V_DEPTH = 5.0                     # depth of the concave V at the centre
STRAP = (28.0, 4.5)               # strap tunnel (for 25 mm webbing): height x thickness
QUARTER20_OD, QUARTER20_L = 8.0, 6.0   # 1/4"-20 brass insert on the order list ("6x8", ZWMSSLL): measure on arrival
QUARTER20_INSERT = (QUARTER20_OD - 0.6, QUARTER20_L + 1.0)   # hole = OD - 0.6 (same rule as M3 4.6 -> 4.0), blind depth L + 1
SAD_BOSS = 0.0                    # saddle sits flat on the tub back
LUG = (9.0, 12.0, 12.0)           # side lugs (X x Y x Z) flush with the tub back, M3 insert from behind
SAD_SCREWS = [(sx * (IN_W / 2 + WALL + LUG[0] / 2), f * (IN_H + 2 * WALL)) for sx in (1, -1) for f in (0.22, 0.85)]

# tray
TRAY_T = 2.5
TRAY_W = 80.0                     # narrower than the inside so it passes the zip-tie anchors
BOSS_X0 = 39.5                    # bosses from here to the side wall (battery is +-39)
BOSS_XC = 42.3                    # tray screw / insert axis
TRAY_Y = TRAY_BACK_Y - 1.25      # tray centre
NUCLEO = (70.0, 82.5)             # board w x h
# Nucleo-64 MB1136 holes (Gerber, top view: origin top-left, USB edge at the top, y down), 3.25 mm
NUCLEO_HOLES_TOP = [(10.85, 27.92), (59.11, 29.19), (43.87, 80.00)]
# board raised so the jack flange sits SMA_GAP under the ceiling
BOARD_Z0 = IN_H + (WALL - SMA_WALL) - SMA_GAP - SMA_TIP + SMA_THREAD   # flange SMA_GAP under the thinned pad
TRAY_LIFT = SMA_THREAD + (WALL - SMA_WALL) - SMA_GAP + 1.0              # tray goes in this much low, then lifts
STANDOFF = (7.0, 11.0)            # dia x height: clears the ~8.6 mm morpho pins under the PCB
BATT_Z0 = 4.0                     # lowest holder above the inside floor

OUT_W = IN_W + 2 * WALL
OUT_H = IN_H + 2 * WALL
CX, CZ = 0.0, OUT_H / 2           # body centre (front view)


def _rrect(w, h, r):
    return cq.Workplane("XZ").center(CX, CZ).rect(w, h).extrude(1).edges("|Y").fillet(r)


def _prism(w, h, r, y0, y1):
    """Rounded rectangle (front view) extruded from y0 to y1 (y1 > y0)."""
    return (cq.Workplane("XZ", origin=(0, y0, 0)).center(CX, CZ).rect(w, h)
            .extrude(-(y1 - y0)).edges("|Y").fillet(r))


def _frustum(w1, h1, r1, y1, w2, h2, r2, y2):
    """Rounded-rectangle loft from plane y1 to plane y2 (front view sizes)."""
    s1 = cq.Sketch().rect(w1, h1).vertices().fillet(r1)
    s2 = cq.Sketch().rect(w2, h2).vertices().fillet(r2)
    return (cq.Workplane("XZ", origin=(CX, y1, CZ))
            .placeSketch(s1, s2.moved(cq.Location(cq.Vector(0, 0, y1 - y2)))).loft())


def tub():
    d = IN_D_TUB + WALL
    body = _prism(OUT_W, OUT_H, R_OUT, 0, d)
    body = body.cut(_prism(IN_W, IN_H, R_OUT - WALL, 0 - 1, IN_D_TUB))
    # flange at the seam
    fl = _prism(OUT_W + 2 * FL_W, OUT_H + 2 * FL_W, R_OUT + FL_W, 0, FL_T_TUB)
    fl = fl.union(_frustum(OUT_W + 2 * FL_W, OUT_H + 2 * FL_W, R_OUT + FL_W, FL_T_TUB - 0.01,
                           OUT_W, OUT_H, R_OUT, FL_T_TUB + FL_W))       # 45 deg: prints without support
    fl = fl.cut(_prism(IN_W, IN_H, R_OUT - WALL, -1, FL_T_TUB + FL_W + 1))
    body = body.union(fl)
    # tongue on the rim, pressing into the lid groove
    t_out = IN_W + 2 * (SEAL_OFF + TONGUE_W / 2)
    t_in = IN_W + 2 * (SEAL_OFF - TONGUE_W / 2)
    h_out = IN_H + 2 * (SEAL_OFF + TONGUE_W / 2)
    h_in = IN_H + 2 * (SEAL_OFF - TONGUE_W / 2)
    tongue = _prism(t_out, h_out, R_OUT - WALL + SEAL_OFF + TONGUE_W / 2, -TONGUE_H, 0.01)
    tongue = tongue.cut(_prism(t_in, h_in, R_OUT - WALL + SEAL_OFF - TONGUE_W / 2, -TONGUE_H - 1, 1))
    body = body.union(tongue)
    # rain roof over the top seam (reaches forward over the lid flange)
    # v0.7: same profile as gateway_box.Box: sits on the flat top of the flange, its back edge runs down the flange
    # ramp at 45 deg (the old flat slab hung 3.4 mm out past the ramp when printed back down)
    z_top = CZ + OUT_H / 2 + FL_W                    # top edge of both flanges
    rw = OUT_W - 2 * R_OUT                           # over the flat part of the top only
    yf = -(ROOF + FL_T_LID)
    prof = [(yf, z_top + ROOF_GAP), (0, z_top + ROOF_GAP), (0, z_top - 1), (FL_T_TUB, z_top - 1),
            (FL_T_TUB + FL_W, OUT_H - 1), (FL_T_TUB + FL_W + 3.0 + 1, OUT_H - 1),
            (FL_T_TUB, z_top + 3.0), (yf, z_top + 3.0)]
    body = body.union(cq.Workplane("YZ").polyline(prof).close().extrude(rw / 2, both=True))
    # M3 inserts in the flange (from the seam face)
    for x, z in screw_points():
        body = body.cut(cq.Workplane("XZ", origin=(0, 0.01, 0)).center(x, z)
                        .circle(M3_INSERT[0] / 2).extrude(-M3_INSERT[1]))
    # bottom exits: 2 x PG7 + vent
    for x, dia in BOTTOM_EXITS:
        body = body.cut(cq.Workplane("XY").workplane(offset=-1).center(x, d * 0.55)
                        .circle(dia / 2).extrude(WALL + 2))
    # shield SMA through the top wall: thinned pad inside, 7 mm hole slotted +-SMA_SLACK along Y
    sx, sy = sma_xy()
    body = body.cut(cq.Workplane("XY").workplane(offset=OUT_H - WALL - 0.01).center(sx, sy)
                    .slot2D(14.0 + 2 * SMA_SLACK, 14.0, 90).extrude(WALL - SMA_WALL))
    body = body.cut(cq.Workplane("XY").workplane(offset=OUT_H - WALL - 1).center(sx, sy)
                    .slot2D(SMA_HOLE + 2 * SMA_SLACK, SMA_HOLE, 90).extrude(WALL + 2))
    # spot-face in the flange chamfer round the jack (antenna nut + TPU boot), flush with the top wall and
    # open towards the back so rain runs off; the seal zone of the flange (y < FL_T_TUB) is not touched
    sf = (cq.Workplane("XY").workplane(offset=OUT_H).center(sx, sy).circle(7.5).extrude(FL_W + 2)
          .union(cq.Workplane("XY").box(15.0, 12.0, FL_W + 2, centered=(True, False, False)).translate((sx, sy, OUT_H))))
    body = body.cut(sf.intersect(cq.Workplane("XY").box(200, 200, 50, centered=(True, False, False))
                                 .translate((0, FL_T_TUB + 0.5, OUT_H))))
    # zip-tie anchors (strain relief): on both side walls next to the glands and under the bulkhead
    for sxw in (1, -1):
        for za in (WALL + 14.0, WALL + IN_H - 16.0):
            a = cq.Workplane("XY").box(4.0, 10.0, 8.0).translate((sxw * (IN_W / 2 - 2.0), 12.0, za))
            a = a.cut(cq.Workplane("XY").box(5.0, 4.5, 2.2).translate((sxw * (IN_W / 2 - 2.0), 12.0, za)))
            xw = sxw * IN_W / 2      # 45 deg gusset behind the anchor: its back face is an overhang when printed back down
            a = a.union(cq.Workplane("XY").polyline([(xw, 16.99), (xw - sxw * 4.0, 16.99), (xw, 21.0)]).close()
                        .extrude(8.0).translate((0, 0, za - 4.0)))
            body = body.union(a)
    # velcro-strap loops beside each 2xAA holder on the back wall (one band per holder, up to 20 mm wide)
    for i in range(N_HOLDERS):
        zc = holder_z(i) + HOLDER2[1] / 2
        for sxl in (1, -1):
            loop = (cq.Workplane("XY").box(4.0, 6.0, 26.0).translate((sxl * (HOLDER2[0] / 2 + 3.0), IN_D_TUB - 3.0, zc)))
            loop = loop.cut(cq.Workplane("XY").box(5.0, 2.6, 22.0).translate((sxl * (HOLDER2[0] / 2 + 3.0), IN_D_TUB - 3.4, zc)))
            body = body.union(loop)
    # tray bosses on the side walls (behind the tray), M3 insert facing the front, 45 deg underside
    y0 = TRAY_Y + TRAY_T / 2
    for x, z in tray_screws():
        sx = 1 if x > 0 else -1
        bw = IN_W / 2 - BOSS_X0 + 0.5
        boss = (cq.Workplane("YZ", origin=(sx * (BOSS_X0 + bw / 2) - bw / 2, 0, 0))
                .polyline([(y0, z - 6), (y0 + 8, z - 6), (y0 + 8 + 6, z), (y0 + 8, z + 6), (y0, z + 6)]).close()
                .extrude(bw))
        body = body.union(boss)
        body = body.cut(cq.Workplane("XZ", origin=(0, y0 - 0.01, 0)).center(x, z)
                        .circle(M3_INSERT[0] / 2).extrude(-M3_INSERT[1]))
    # saddle screw inserts on the back (blind, from outside)
    for x, z in SAD_SCREWS:   # lugs on the side walls, flush with the back: the sealed wall is never drilled
        lug = cq.Workplane("XY").box(LUG[0] + 1.0, LUG[1], LUG[2]).translate((x - (0.5 if x > 0 else -0.5), d - LUG[1] / 2, z))
        body = body.union(lug)
        body = body.cut(cq.Workplane("XZ", origin=(0, d + 0.01, 0)).center(x, z)
                        .circle(M3_INSERT[0] / 2).extrude(M3_INSERT[1]))
    return body


def screw_points():
    """M3 screw positions on the seam flange (front view)."""
    hw = IN_W / 2 + SCREW_INSET
    hz = IN_H / 2 + SCREW_INSET
    pts = [(sx * hw, CZ + sz * hz * 0.55) for sx in (1, -1) for sz in (1, -1)]
    pts += [(sx * hw * 0.5, CZ + sz * hz) for sx in (1, -1) for sz in (1, -1)]
    return pts


def lid():
    d = IN_D_LID + WALL
    body = _prism(OUT_W, OUT_H, R_OUT, -d, 0)
    body = body.cut(_prism(IN_W, IN_H, R_OUT - WALL, -IN_D_LID, 1))
    fl = _prism(OUT_W + 2 * FL_W, OUT_H + 2 * FL_W, R_OUT + FL_W, -FL_T_LID, 0)
    ch = d - FL_T_LID                                                  # bevel down to the face
    fl = fl.union(_frustum(OUT_W + 2 * FL_W, OUT_H + 2 * FL_W, R_OUT + FL_W, -FL_T_LID + 0.01,
                           OUT_W + 2 * (FL_W - ch), OUT_H + 2 * (FL_W - ch), R_OUT + FL_W - ch, -d))
    fl = fl.cut(_prism(IN_W, IN_H, R_OUT - WALL, -d - 1, 1))
    body = body.union(fl)
    # gasket groove in the rim
    g_out_w = IN_W + 2 * (SEAL_OFF + GROOVE_W / 2)
    g_out_h = IN_H + 2 * (SEAL_OFF + GROOVE_W / 2)
    g_in_w = IN_W + 2 * (SEAL_OFF - GROOVE_W / 2)
    g_in_h = IN_H + 2 * (SEAL_OFF - GROOVE_W / 2)
    groove = _prism(g_out_w, g_out_h, R_OUT - WALL + SEAL_OFF + GROOVE_W / 2, -GROOVE_D, 1)
    groove = groove.cut(_prism(g_in_w, g_in_h, R_OUT - WALL + SEAL_OFF - GROOVE_W / 2, -GROOVE_D - 1, 2))
    body = body.cut(groove)
    # screw clearance + counterbored heads (from the front)
    for x, z in screw_points():
        body = body.cut(cq.Workplane("XZ", origin=(0, 1, 0)).center(x, z).circle(M3_CLEAR / 2).extrude(FL_T_LID + 2))
        body = body.cut(cq.Workplane("XZ", origin=(0, -FL_T_LID + M3_HEAD[1], 0)).center(x, z)
                        .circle(M3_HEAD[0] / 2).extrude(d + 1))     # open through the bevel to the front
    # trail-cam face; a pad inside keeps >= 2 mm of wall behind every recess
    face_y = -d
    body = body.union(cq.Workplane("XZ", origin=(0, -IN_D_LID - 0.01, 0)).center(0, CZ + 4)
                      .rect(IN_W - 8, 78).extrude(-FACE_PAD).edges("|Y").fillet(4))
    lens_z = CZ + 22
    body = body.cut(cq.Workplane("XZ", origin=(0, face_y - 0.01, 0)).center(0, lens_z)
                    .circle(LENS_D / 2).extrude(-LENS_DEPTH))
    body = body.cut(cq.Workplane("XZ", origin=(0, face_y - 0.01, 0)).center(0, lens_z)
                    .circle(LENS_D / 2 + 5).circle(LENS_D / 2 + 3.5).extrude(-1.0))   # bezel ring groove
    pir_z = CZ - 14
    body = body.cut(cq.Workplane("XZ", origin=(0, face_y - 0.01, 0)).center(0, pir_z)
                    .rect(PIR[0], PIR[1]).extrude(-PIR[2]))
    for i in range(4):   # Fresnel-like grooves in the PIR floor (no ridges: they float face down)
        body = body.cut(cq.Workplane("XZ", origin=(0, face_y + PIR[2] - 0.01, 0))
                        .center(0, pir_z - PIR[1] / 2 + 3.5 + i * (PIR[1] - 7.0) / 3)
                        .rect(PIR[0] - 4, 1.2).extrude(-1.0))
    cols, rows, hd, pitch = IR_GRID
    for sx in (1, -1):
        for c in range(cols):
            for r in range(rows):
                x = sx * (LENS_D / 2 + 10 + c * pitch)
                z = lens_z + (r - (rows - 1) / 2) * pitch
                body = body.cut(cq.Workplane("XZ", origin=(0, face_y - 0.01, 0)).center(x, z)
                                .circle(hd / 2).extrude(-1.5))
    return body


def gasket():
    o_w = IN_W + 2 * (SEAL_OFF + GASKET_W / 2)
    o_h = IN_H + 2 * (SEAL_OFF + GASKET_W / 2)
    i_w = IN_W + 2 * (SEAL_OFF - GASKET_W / 2)
    i_h = IN_H + 2 * (SEAL_OFF - GASKET_W / 2)
    g = _prism(o_w, o_h, R_OUT - WALL + SEAL_OFF + GASKET_W / 2, 0, GASKET_H)
    return g.cut(_prism(i_w, i_h, R_OUT - WALL + SEAL_OFF - GASKET_W / 2, -1, GASKET_H + 1))


def saddle():
    d0 = IN_D_TUB + WALL + SAD_BOSS       # tub back incl. bosses
    w, h = OUT_W + 2 * LUG[0], OUT_H
    s = cq.Workplane("XY").box(w, SAD_T, h, centered=(True, False, False)).translate((0, d0, 0))
    # concave V on the trunk face
    v = (cq.Workplane("XY").polyline([(-w / 2 - 1, d0 + SAD_T + 0.01), (0, d0 + SAD_T - V_DEPTH),
                                      (w / 2 + 1, d0 + SAD_T + 0.01)]).close()
         .extrude(h + 2).translate((0, 0, -1)))
    s = s.cut(v)
    # strap tunnel (horizontal, through the full width) at mid height
    s = s.cut(cq.Workplane("XY").box(w + 2, STRAP[1], STRAP[0])
              .translate((0, d0 + 2.0 + STRAP[1] / 2, CZ)))      # 2.5 mm left in front of the V centre
    # 1/4"-20 insert from the trunk face, below the tunnel, with a boss towards the tub
    zq = CZ - 30
    s = s.cut(cq.Workplane("XZ", origin=(0, d0 + SAD_T - V_DEPTH + 0.01, 0)).center(0, zq)
              .circle(QUARTER20_INSERT[0] / 2).extrude(QUARTER20_INSERT[1]))   # into the saddle (-Y)
    # screws to the tub back (counterbored from the trunk face)
    for x, z in SAD_SCREWS:
        s = s.cut(cq.Workplane("XZ", origin=(0, d0 - 0.01, 0)).center(x, z).circle(M3_CLEAR / 2).extrude(-SAD_T - 1))
        s = s.cut(cq.Workplane("XZ", origin=(0, d0 + 4.0, 0)).center(x, z).circle(M3_HEAD[0] / 2).extrude(-SAD_T))
    return s


def tray_screws():
    """M3 screws holding the tray (front view x, z): 2 per side, clear of the zip-tie anchors."""
    z0, z1 = WALL + 10, WALL + 10 + IN_H - 22
    return [(sx * BOSS_XC, z) for sx in (1, -1) for z in (z0 + 30, z1 - 30)]


def sma_xy():
    """Shield SMA axis in the top view: x from the board (USB down, so mirrored), y from the Nucleo PCB bottom."""
    nucleo_bottom = TRAY_Y - TRAY_T / 2 - STANDOFF[1]
    return 35.0 - SHIELD_SMA_X, nucleo_bottom - SHIELD_SMA_H


def holder_z(i):
    """Bottom z of 2xAA holder i (0 = lowest)."""
    return WALL + BATT_Z0 + i * (HOLDER2[1] + HOLDER_GAP)


def batt_placed():
    """The 3 holders (with cells) as envelopes, for checks and the assembly."""
    out = None
    for i in range(N_HOLDERS):
        h = (cq.Workplane("XY").box(HOLDER2[0], HOLDER2[2], HOLDER2[1], centered=(True, False, False))
             .translate((0, IN_D_TUB - HOLDER2[2], holder_z(i))))
        out = h if out is None else out.union(h)
    return out


def nucleo_holes():
    """Nucleo holes in the front view: board rotated 180 deg (USB at the bottom, SMA up)."""
    return [(35.0 - x, WALL + BOARD_Z0 + y) for x, y in NUCLEO_HOLES_TOP]


def tray():
    w = TRAY_W
    h = IN_H - 22
    t = (cq.Workplane("XY").box(w, TRAY_T, h, centered=(True, True, False))
         .translate((0, TRAY_Y, WALL + 10)))
    for x, z in tray_screws():   # ears out to the bosses, M3 clearance
        sx = 1 if x > 0 else -1
        ear = cq.Workplane("XY").box(IN_W / 2 - 0.5 - w / 2 + 2, TRAY_T, 12 + TRAY_LIFT).translate((sx * ((IN_W / 2 - 0.5 + w / 2 - 2) / 2), TRAY_Y, z + TRAY_LIFT / 2))
        t = t.union(ear)
        t = t.cut(cq.Workplane("XZ", origin=(0, TRAY_Y + TRAY_T, 0)).center(x, z + TRAY_LIFT / 2)
                  .slot2D(TRAY_LIFT + M3_CLEAR, M3_CLEAR, 90).extrude(TRAY_T + 2))   # slot: tray goes in low, then lifts
    t = t.cut(cq.Workplane("XZ", origin=(0, TRAY_Y + 2, 0)).center(0, WALL + 10 + h / 2).rect(36, 46).extrude(5))
    for x, z in nucleo_holes():   # standoffs towards the front (-Y), M3 inserts from the front
        so = (cq.Workplane("XZ", origin=(0, TRAY_Y - TRAY_T / 2 + 0.01, 0)).center(x, z)
              .circle(STANDOFF[0] / 2).extrude(STANDOFF[1]))
        t = t.union(so)
        t = t.cut(cq.Workplane("XZ", origin=(0, TRAY_Y - TRAY_T / 2 - STANDOFF[1] - 0.01, 0)).center(x, z)
                  .circle(M3_INSERT[0] / 2).extrude(-M3_INSERT[1]))
    return t


def sma_boot():
    """TPU washer between the top wall and the antenna's coupling nut (plus a bead of silicone)."""
    sx, sy = sma_xy()     # covers the +-1 mm slot (half length 4.5 < 7)
    return (cq.Workplane("XY").workplane(offset=OUT_H).center(sx, sy).circle(7.0).circle(6.5 / 2).extrude(1.5))


PARTS = {"tub": tub, "lid": lid, "gasket_TPU": gasket, "saddle": saddle, "tray": tray, "sma_boot_TPU": sma_boot}
# print orientation: rotation about X (deg), then dropped onto the bed
#   tub: back face down; lid: face down (all face details are recesses); saddle: flat face down (V up);
#   tray: back down (standoffs up); gasket: flat
PRINT_ROT = {"tub": -90, "lid": 90, "gasket_TPU": 90, "saddle": 90, "tray": -90, "sma_boot_TPU": 0}


def print_pose(name, b):
    p = b.rotate((0, 0, 0), (1, 0, 0), PRINT_ROT[name])
    bb = p.val().BoundingBox()
    return p.translate((-(bb.xmin + bb.xmax) / 2, -(bb.ymin + bb.ymax) / 2, -bb.zmin))

if __name__ == "__main__":
    out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "out")
    os.makedirs(out, exist_ok=True)
    asm = cq.Assembly(name="pangomesh_%s_box" % PREFIX)
    for name, fn in PARTS.items():
        b = fn()
        bb = b.val().BoundingBox()
        print("%-11s %.1f x %.1f x %.1f mm, %.1f cm3" % (name, bb.xlen, bb.ylen, bb.zlen, b.val().Volume() / 1000))
        cq.exporters.export(b, os.path.join(out, f"{PREFIX}_{name}.step"))
        pp = print_pose(name, b)
        cq.exporters.export(pp, os.path.join(out, f"{PREFIX}_{name}_print.step"))
        cq.exporters.export(pp, os.path.join(out, f"{PREFIX}_{name}.stl"), tolerance=0.02, angularTolerance=0.1)
        asm.add(b, name=name)
    asm.add(batt_placed(), name="aa_holders_2s3p")
    asm.export(os.path.join(out, "%s_box_assembly.step" % PREFIX))

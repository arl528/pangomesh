"""Printed holder for D alkaline cells (IEC LR20), n strings of 2 cells in series, side by side.

Contacts (no store-bought holder): the + end of each string presses on an M3 pan-head screw head in
the top cap, the - end on a compression spring around an M3 screw in the bottom cap; ring terminals
under the nuts outside the caps. Strings are paralleled by wiring (2S2P = 2 strings).
Local frame: X across the strings, Y = 0 at the back face (cells towards -Y), Z along the cells
(0 = outside of the bottom cap). Print with the back face on the bed (channels open upwards).
All "measure" values are parameters: check them when the cells/springs are bought.
"""
import cadquery as cq

D_CELL_D, D_CELL_L = 34.2, 61.5    # LR20 nominal, + pip included (measure)
CH_D = D_CELL_D + 1.0              # channel
PITCH = CH_D + 2.0                 # string spacing
BACK_T = 2.5                       # back plate
SIDE_H = 0.72                      # side walls rise to this fraction of the channel diameter
CAP_T = 6.0                        # end caps
HEAD_T = 2.4                       # M3 pan head (+ contact)
SPRING_OD, SPRING_COMP = 7.0, 5.0  # spring OD and compressed length in use (measure the bought springs)
PLAY = 1.0
M3_CLEAR, M3_NUT_AF, M3_NUT_H = 3.4, 5.6, 2.6
INNER_L = 2 * D_CELL_L + SPRING_COMP + HEAD_T + PLAY
LENGTH = INNER_L + 2 * CAP_T


def width(n):
    return n * PITCH + 2.0


def depth():
    return BACK_T + CH_D          # back face to the front of the cells (caps cover the full cell end)


def axes(n):
    """Cell axis x positions and y."""
    return [(i - (n - 1) / 2) * PITCH for i in range(n)], -(BACK_T + CH_D / 2)


def holder(n=2):
    w, ycell = width(n), axes(n)[1]
    side_d = BACK_T + CH_D * SIDE_H
    body = cq.Workplane("XY").box(w, side_d, LENGTH, centered=(True, False, False)).translate((0, -side_d, 0))
    for zc in (0.0, LENGTH - CAP_T):                                   # end caps cover the whole cell end
        body = body.union(cq.Workplane("XY").box(w, depth(), CAP_T, centered=(True, False, False))
                          .translate((0, -depth(), zc)))
    xs, _ = axes(n)
    for x in xs:
        ch = cq.Workplane("XY").workplane(offset=CAP_T).center(x, ycell).circle(CH_D / 2).extrude(INNER_L)
        body = body.cut(ch)
        for z0, inward in ((0.0, 1), (LENGTH - CAP_T, -1)):            # M3 contact screw through each cap
            body = body.cut(cq.Workplane("XY").workplane(offset=z0 - 1).center(x, ycell)
                            .circle(M3_CLEAR / 2).extrude(CAP_T + 2))
            zo = z0 - 0.01 if inward > 0 else z0 + CAP_T - M3_NUT_H + 0.01
            body = body.cut(cq.Workplane("XY").workplane(offset=zo).center(x, ycell)
                            .polygon(6, M3_NUT_AF / 0.866).extrude(M3_NUT_H))   # nut pocket outside
        body = body.cut(cq.Workplane("XY").workplane(offset=CAP_T - 2.0).center(x, ycell)
                        .circle(SPRING_OD / 2 + 0.4).extrude(2.01))     # spring seat in the bottom cap
    # wire slots in the caps' outer edges (ring-terminal leads run up the back corner)
    for zc in (0.0, LENGTH - CAP_T):
        body = body.cut(cq.Workplane("XY").box(4.0, 3.0, CAP_T + 2).translate((w / 2 - 2.0, -depth() + 1.5, zc + CAP_T / 2)))
    return body


def cells(n=2):
    xs, ycell = axes(n)
    c = None
    for x in xs:
        s = cq.Workplane("XY").workplane(offset=CAP_T + SPRING_COMP).center(x, ycell).circle(D_CELL_D / 2).extrude(2 * D_CELL_L)
        c = s if c is None else c.union(s)
    return c


if __name__ == "__main__":
    for n in (1, 2):
        b = holder(n).val().BoundingBox()
        print("holder %dS%dP: %.1f x %.1f x %.1f mm" % (2, n, b.xlen, b.ylen, b.zlen))

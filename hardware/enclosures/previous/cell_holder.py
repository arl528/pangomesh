"""Printed holder for cylindrical cells (AA by default; D kept as a preset), generalised from dcell_holder.py.

A holder has `channels` side by side; each channel holds `per_channel` cells end to end (in series inside
the channel). Every channel has its own contacts: + end on an M3 pan-head screw head (top cap), - end on a
compression spring round an M3 screw (bottom cap), M3 nuts + ring terminals outside the caps. Channels are
then wired in series or parallel outside, e.g. relay 2S4P = 4 channels of 2 AA in parallel; an 8S string =
4 channels of 2 AA wired in series.
Local frame: X across the channels, Y = 0 at the back face (cells towards -Y), Z along the cells
(0 = outside of the bottom cap). Print with the back face on the bed (channels open upwards).
"""
import cadquery as cq

AA = dict(d=14.5, l=50.5, spring_od=5.0, spring_comp=4.0, cap_t=5.0)    # LR6 nominal (measure)
D = dict(d=34.2, l=61.5, spring_od=7.0, spring_comp=5.0, cap_t=6.0)     # LR20 nominal
CLEAR = 0.8                        # channel clearance on the diameter
WALL_BETWEEN = 2.0
BACK_T = 2.5
SIDE_H = 0.72                      # side walls rise to this fraction of the channel diameter
HEAD_T = 2.4                       # M3 pan head (+ contact)
PLAY = 1.0
M3_CLEAR, M3_NUT_AF, M3_NUT_H = 3.4, 5.6, 2.6


def ch_d(c):
    return c["d"] + CLEAR


def pitch(c):
    return ch_d(c) + WALL_BETWEEN


def width(n, c=AA):
    return n * pitch(c) + 2.0


def depth(c=AA):
    return BACK_T + ch_d(c)


def inner_l(c=AA, k=2):
    return k * c["l"] + c["spring_comp"] + HEAD_T + PLAY


def length(c=AA, k=2):
    return inner_l(c, k) + 2 * c["cap_t"]


def axes(n, c=AA):
    return [(i - (n - 1) / 2) * pitch(c) for i in range(n)], -(BACK_T + ch_d(c) / 2)


def holder(n=4, c=AA, k=2):
    w, L, t = width(n, c), length(c, k), c["cap_t"]
    xs, ycell = axes(n, c)
    side_d = BACK_T + ch_d(c) * SIDE_H
    body = cq.Workplane("XY").box(w, side_d, L, centered=(True, False, False)).translate((0, -side_d, 0))
    for zc in (0.0, L - t):                                            # end caps cover the whole cell end
        body = body.union(cq.Workplane("XY").box(w, depth(c), t, centered=(True, False, False))
                          .translate((0, -depth(c), zc)))
    for x in xs:
        body = body.cut(cq.Workplane("XY").workplane(offset=t).center(x, ycell).circle(ch_d(c) / 2)
                        .extrude(inner_l(c, k)))
        for z0, bottom in ((0.0, True), (L - t, False)):               # M3 contact screw through each cap
            body = body.cut(cq.Workplane("XY").workplane(offset=z0 - 1).center(x, ycell)
                            .circle(M3_CLEAR / 2).extrude(t + 2))
            zo = z0 - 0.01 if bottom else z0 + t - M3_NUT_H + 0.01
            body = body.cut(cq.Workplane("XY").workplane(offset=zo).center(x, ycell)
                            .polygon(6, M3_NUT_AF / 0.866).extrude(M3_NUT_H))   # nut pocket outside
        body = body.cut(cq.Workplane("XY").workplane(offset=t - 1.5).center(x, ycell)
                        .circle(c["spring_od"] / 2 + 0.4).extrude(1.51))       # spring seat (bottom cap)
    for zc in (0.0, L - t):                                            # wire slot at one front corner of each cap
        body = body.cut(cq.Workplane("XY").box(4.0, 3.0, t + 2).translate((w / 2 - 2.0, -depth(c) + 1.5, zc + t / 2)))
    return body


def cells(n=4, c=AA, k=2):
    xs, ycell = axes(n, c)
    out = None
    for x in xs:
        s = (cq.Workplane("XY").workplane(offset=c["cap_t"] + c["spring_comp"]).center(x, ycell)
             .circle(c["d"] / 2).extrude(k * c["l"]))
        out = s if out is None else out.union(s)
    return out


if __name__ == "__main__":
    for name, c, n in (("AA x4ch", AA, 4), ("AA x2ch", AA, 2), ("D x2ch", D, 2)):
        b = holder(n, c).val().BoundingBox()
        print("%-8s %.1f x %.1f x %.1f mm" % (name, b.xlen, b.ylen, b.zlen))

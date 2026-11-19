"""Printability check for STL files in print orientation (bed = z 0).

For each STL: watertight, bed contact, area of down-facing faces steeper than 45 deg above the bed,
and 'islands' (regions that start in mid-air with nothing below them).
Usage: python print_check.py out/relay_tub.stl out/relay_lid.stl ...   (needs trimesh, shapely)
"""
import sys
import numpy as np
import trimesh
from shapely.ops import unary_union

for path in sys.argv[1:]:
    m = trimesh.load(path)
    n, z, a = m.face_normals, m.triangles_center[:, 2], m.area_faces
    over = (n[:, 2] < -0.71) & (z > 0.3)
    zs = np.arange(0.1, m.bounds[1, 2], 0.25)
    prev, islands = None, []
    for zz, sec in zip(zs, m.section_multiplane([0, 0, 0], [0, 0, 1], zs)):
        if sec is None:
            continue
        polys = list(sec.polygons_full)
        if prev is not None:
            for q in polys:
                if q.area > 0.5 and not q.buffer(0.3).intersects(prev):
                    islands.append((round(float(zz), 1), round(q.area, 1)))
        prev = unary_union(polys)
    print("%-40s %s watertight=%s bed=%.0f mm2 overhang>45=%.0f mm2 (z %s) islands=%s"
          % (path, np.round(m.extents, 1), m.is_watertight, a[(n[:, 2] < -0.99) & (z < 0.05)].sum(),
             a[over].sum(), np.unique(np.round(z[over][a[over] > 5]))[:10], islands[:10]))

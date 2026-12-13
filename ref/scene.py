"""Reference for the ship scene (step C). ship.asm must match it bit for bit.

Original low poly ship design (working name "Jastrab"). The hull is convex, so back
face culling is enough inside one object; flat details ("decals") are drawn right
after the face they lie on. Objects are drawn far to near (painter's algorithm).
Polygons are clipped to the screen while walking the edges: rows outside are
skipped and x is clamped. Objects never cross the near plane (by scene design,
checked by assert).
"""
import itertools
import math

import raster as R

W, H = R.W, R.H
FOCAL = 160
ZMIN, ZMAX = 161, 1023

RECIP = [min(255, FOCAL * 256 // max(z, 1)) for z in range(1024)]

# ---------------------------------------------------------------- model
# x right, y down, z away from the camera; the nose points to -z

POINTS = [
    (0, 6, -92),     # 0 nose
    (0, -24, 4),     # 1 top ridge
    (0, -20, 52),    # 2 stern top
    (-40, -8, 52),   # 3 stern upper left
    (-34, 16, 52),   # 4 stern lower left
    (34, 16, 52),    # 5 stern lower right
    (40, -8, 52),    # 6 stern upper right
    (-86, 6, 34),    # 7 left wing tip
    (86, 6, 34),     # 8 right wing tip
    (0, 22, 0),      # 9 keel
]


def _sub(a, b):
    return tuple(a[k] - b[k] for k in range(3))


def _cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def _dot(a, b):
    return sum(a[k] * b[k] for k in range(3))


def _order(points, ids, normal):
    """Order the vertices of a face so that a visible face has positive screen cross."""
    centre = [sum(points[i][k] for i in ids) / len(ids) for k in range(3)]
    u = _sub(points[ids[0]], centre)
    v = _cross(normal, u)

    def angle(i):
        d = _sub(points[i], centre)
        return math.atan2(_dot(d, v) / math.sqrt(_dot(v, v)), _dot(d, u) / math.sqrt(_dot(u, u)))

    ring = sorted(ids, key=angle)
    a, b, c = (points[i] for i in ring[:3])
    if _dot(_cross(_sub(b, a), _sub(c, a)), normal) > 0:
        ring.reverse()
    return tuple(ring)


def _unit127(v):
    n = math.sqrt(_dot(v, v))
    return tuple(int(round(127 * c / n)) for c in v)


def _hull(points):
    """Convex hull faces (vertex ids, outward normal), exact integer arithmetic."""
    faces = {}
    for i, j, k in itertools.combinations(range(len(points)), 3):
        n = _cross(_sub(points[j], points[i]), _sub(points[k], points[i]))
        if n == (0, 0, 0):
            continue
        sides = [_dot(n, _sub(p, points[i])) for p in points]
        if all(s <= 0 for s in sides):
            pass
        elif all(s >= 0 for s in sides):
            n = tuple(-c for c in n)
        else:
            continue
        ids = tuple(m for m, s in enumerate(sides) if s == 0)
        faces[ids] = n
    return [(_order(points, list(ids), n), _unit127(n)) for ids, n in sorted(faces.items())]


def _blend(a, b, c, wa, wb, wc):
    return tuple(int(round(wa * a[k] + wb * b[k] + wc * c[k])) for k in range(3))


def _model():
    verts = list(POINTS)
    hull = _hull(verts)
    used = {i for ids, _ in hull for i in ids}
    assert used == set(range(len(POINTS))), "a model point is inside the hull: %s" % used
    faces = [(ids, n, None, 0) for ids, n in hull]

    def face_with(*wanted):
        found = [f for f, (ids, _) in enumerate(hull) if set(wanted) <= set(ids)]
        assert len(found) == 1, (wanted, found)
        return found[0]

    def decal(parent, pts, level):
        ids = list(range(len(verts), len(verts) + len(pts)))
        verts.extend(pts)
        normal = hull[parent][1]
        faces.append((_order(verts, ids, normal), normal, parent, level))

    stern = face_with(2, 3, 4)
    for side in (-1, 1):                       # engine glow
        decal(stern, [(side * 10, -4, 52), (side * 28, -4, 52),
                      (side * 28, 8, 52), (side * 10, 8, 52)], 12)
    for wing in (7, 8):                        # cockpit windows either side of the ridge
        parent = face_with(0, 1, wing)
        nose, ridge, tip = POINTS[0], POINTS[1], POINTS[wing]
        decal(parent, [_blend(nose, ridge, tip, 0.56, 0.38, 0.06),
                       _blend(nose, ridge, tip, 0.30, 0.64, 0.06),
                       _blend(nose, ridge, tip, 0.30, 0.48, 0.22)], 5)
    return verts, faces


VERTS, FACES = _model()

# ---------------------------------------------------------------- objects
# per axis: value(t) = base + (sin(phase + rate * t) * amp >> 7); angles = start + step * t

OBJECTS = [
    dict(base=(0, 0, 300), amp=(70, 18, 40), rate=(1, 2, 1), phase=(0, 0, 64),
         start=(12, 20, 0), step=(1, 2, 0)),
    dict(base=(0, -90, 560), amp=(255, 60, 120), rate=(1, 2, 1), phase=(40, 0, 96),
         start=(250, 64, 10), step=(0, 255, 1)),
    dict(base=(0, 100, 700), amp=(255, 40, 200), rate=(255, 3, 1), phase=(128, 64, 200),
         start=(8, 192, 240), step=(2, 1, 0)),
    dict(base=(-120, -60, 820), amp=(200, 50, 150), rate=(2, 1, 255), phase=(10, 90, 0),
         start=(0, 100, 0), step=(1, 1, 1)),
    dict(base=(120, 70, 760), amp=(220, 80, 180), rate=(254, 1, 2), phase=(200, 30, 120),
         start=(64, 0, 128), step=(255, 2, 0)),
    dict(base=(-180, 120, 800), amp=(220, 70, 120), rate=(3, 1, 254), phase=(170, 220, 40),
         start=(30, 40, 90), step=(1, 254, 1)),
    dict(base=(200, -130, 780), amp=(180, 90, 130), rate=(1, 254, 2), phase=(96, 160, 210),
         start=(100, 200, 30), step=(2, 1, 255)),
    dict(base=(0, 20, 830), amp=(250, 130, 90), rate=(253, 2, 1), phase=(220, 80, 170),
         start=(180, 30, 200), step=(254, 1, 2)),
]


def state(i, t, objects=None):
    """(angles, position) of object i in frame t."""
    o = (objects or OBJECTS)[i]
    angles = tuple((o["start"][k] + o["step"][k] * t) & 255 for k in range(3))
    pos = tuple(o["base"][k] + ((R.SIN[(o["phase"][k] + o["rate"][k] * t) & 255] * o["amp"][k]) >> 7)
                for k in range(3))
    return angles, pos


# Back faces are found in model space, before any vertex is transformed: a face is
# visible if the camera is in front of its plane, n . camera > n . vertex.
CULL_MARGIN = 512       # also draw a face this close to edge on: the filler rejects back faces


def planes(verts, faces):
    """Per face n . vertex (mean of the face, rounded); 0 for decals, which follow their parent."""
    out = []
    for ids, normal, parent, _ in faces:
        d = [_dot(normal, verts[i]) for i in ids]
        out.append(0 if parent is not None else (2 * sum(d) + len(d)) // (2 * len(d)))
    return out


def camera(cols, pos):
    """The camera in model space, divided by 2**shift so that all of it stays in bytes.

    The position is shifted before the rotation: |camera| <= 111 and n . camera
    fits 16 bits.
    """
    p = [-c for c in pos]
    shift = 0
    while not all(-64 <= c >> shift <= 63 for c in p):
        shift += 1
    return [R.dot3(cols[j], [c >> shift for c in p]) for j in range(3)], shift


def used_vertices(faces, levels):
    """Vertices of the visible faces: the only ones the engine transforms."""
    return sorted({i for (ids, _, _, _), level in zip(faces, levels) if level for i in ids})


def transform(angles, pos, model=None):
    """Screen coordinates of all vertices and the level of every face (0 = hidden).

    model is (vertices, faces), default the ship of this file.
    """
    verts, faces = model or (VERTS, FACES)
    cols = R.matrix(*angles)
    rows = [[cols[j][i] for j in range(3)] for i in range(3)]
    sx, sy = [], []
    for v in verts:
        x, y, z = (pos[i] + R.dot3(rows[i], v) for i in range(3))
        assert ZMIN <= z <= ZMAX and abs(x) <= 511 and abs(y) <= 511, (pos, x, y, z)
        r = RECIP[z]
        sx.append(R.SCR_CX + R.project(x, r))
        sy.append(R.SCR_CY + R.project(y, r))
    light_model = [R.dot3(cols[j], R.LIGHT) for j in range(3)]
    eye, shift = camera(cols, pos)
    levels = []
    for (ids, normal, parent, fixed), d in zip(faces, planes(verts, faces)):
        if parent is not None:
            levels.append(fixed if levels[parent] else 0)
            continue
        seen = _dot(normal, eye) > (d >> shift) - CULL_MARGIN
        levels.append(R.SHADE[R.dot3(normal, light_model) & 255] if seen else 0)
    return sx, sy, levels


# ---------------------------------------------------------------- rasterizer

def draw_poly(img, pts, level, spans=None):
    """Like raster.draw_poly, but vertices may lie outside the screen, and the side
    of an edge follows from its direction: a visible polygon runs clockwise on
    screen, so edges going down bound it on the right, edges going up on the left.
    The last edge to write a row wins (only matters for degenerate polygons).

    spans, if given, collects per character row the first and last column touched.
    """
    ys = [p[1] for p in pts]
    ymin, ymax = max(0, min(ys)), min(H, max(ys))
    if ymin >= ymax:
        return
    left = [255] * H
    right = [0] * H
    for i in range(len(pts)):
        (x0, y0), (x1, y1) = pts[i], pts[(i + 1) % len(pts)]
        if y0 == y1:
            continue
        side = right if y1 > y0 else left
        if y0 > y1:
            x0, y0, x1, y1 = x1, y1, x0, y0
        slope = (abs(x1 - x0) << 8) // (y1 - y0)
        if x1 < x0:
            slope = -slope
        x = (x0 << 8) + 128
        if y0 < 0:
            x += slope * -y0
        for y in range(max(y0, 0), min(y1, H)):
            side[y] = max(0, min(W, x >> 8))
            x += slope
    for y in range(ymin, ymax):
        if spans is not None and left[y] < right[y]:
            first, last = spans.get(y // 4, (255, 0))
            spans[y // 4] = (min(first, left[y] // 4), max(last, (right[y] - 1) // 4))
        for px in range(left[y], right[y]):
            img[y][px] = R.dither(level, px, y)


def draw_order(nobj, t):
    return sorted(range(nobj), key=lambda i: (-state(i, t)[1][2], i))


# Colour: color RAM stays white, the two other colours of a cell come from screen
# RAM, which is double buffered. Each ship has a ramp (dark << 4 | light).
RAMPS = [0xBF,   # grey
         0x6E,   # blue
         0x2A,   # red
         0x5D,   # green
         0x87,   # orange, yellow
         0x4A,   # purple, pink
         0xE3,   # light blue, cyan
         0x98]   # brown, orange
WHITE = 1


def render(poses, ids=None, models=None, ramps=None):
    """Draw objects given as (angles, position), already in drawing order.

    ids are the ship numbers (for the colour), default 0, 1, ... Returns the
    logical image, the number of polygons and {screen offset: colour byte} for
    every cell that gets written; a later (nearer) ship overwrites earlier ones.
    models (one per pose) replace the ship, ramps (one per pose) the colours of ids.
    """
    img = R.blank()
    polygons = 0
    cells = {}
    for n, (angles, pos) in enumerate(poses):
        model = models[n] if models else (VERTS, FACES)
        sx, sy, levels = transform(angles, pos, model)
        spans = {}
        for (idx, _, _, _), level in zip(model[1], levels):
            if level:
                draw_poly(img, [(sx[k], sy[k]) for k in idx], level, spans)
                polygons += 1
        ramp = ramps[n] if ramps else RAMPS[ids[n] if ids else n]
        for row, (first, last) in spans.items():
            for col in range(first, last + 1):
                cells[row * 40 + col] = ramp
    return img, polygons, cells


def frame(nobj, t):
    order = draw_order(nobj, t)
    return render([state(i, t) for i in order], order)


def colour_image(img, cells):
    """VIC colour number of every logical pixel."""
    out = []
    for y in range(H):
        line = []
        for x in range(W):
            v = img[y][x]
            byte = cells.get((y // 4) * 40 + x // 4, 0)
            line.append((0, byte >> 4, byte & 15, WHITE)[v])
        out.append(line)
    return out

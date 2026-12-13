"""Run the TEST build of ship.asm in py65 and compare it with ref/scene.py.

    python run_ship_test.py            all checks
    python run_ship_test.py --profile  cycles by routine (3 ships)
    python run_ship_test.py --quick    short run while optimising
"""
import math
import random
import sys

import run_test as T  # sets up the py65 and ref paths
import scene as S

R = T.R


SCREENS = (0x4000, 0xC000)


def build(name, nobj=3):
    prg, labels = T.build(name, "ship.asm", TEST=1, NOBJ=nobj)
    machine = T.Machine(prg, labels)
    # what screen RAM of the two buffers should hold: only painted cells change
    machine.screens = {a: list(machine.mem[a:a + 1000]) for a in SCREENS}
    return machine


def screen_coords(machine):
    mem, labels = machine.mem, machine.labels
    out = []
    for axis in ("scrx", "scry"):
        lo, hi = labels[axis + "lo"], labels[axis + "hi"]
        values = [mem[lo + i] | mem[hi + i] << 8 for i in range(len(S.VERTS))]
        out.append([v - 65536 if v >= 32768 else v for v in values])
    return out


def bitmap(machine):
    base = machine.mem[T.BACKHI] << 8
    return bytes(machine.mem[base:base + 8000])


def frame(machine, poses, what, poke=False, ids=None):
    """Render one frame, check every ship's vertices and the final bitmap."""
    labels, mem = machine.labels, machine.mem
    cycles = 0
    for k, (angles, pos) in enumerate(poses):
        cycles += machine.run_to(labels["object_ready"])
        if poke:
            mem[T.ANG:T.ANG + 3] = list(angles)
            for axis, name in enumerate(("posx", "posy", "posz")):
                mem[labels[name]], mem[labels[name] + 1] = pos[axis] & 255, (pos[axis] >> 8) & 255
        cycles += machine.run_to(labels["object_done"])
        sx, sy, levels = S.transform(angles, pos)
        lvl = list(mem[labels["facelvl"]:labels["facelvl"] + len(S.FACES)])
        if lvl != levels:
            raise AssertionError("%s ship %d: face visibility or shade differs\n got  %s\n want %s"
                                 % (what, k, lvl, levels))
        used = S.used_vertices(S.FACES, levels)     # the others are not computed
        got = [[axis[i] for i in used] for axis in screen_coords(machine)]
        want = [[axis[i] for i in used] for axis in (sx, sy)]
        if got != want:
            raise AssertionError("%s ship %d: vertices differ\n got  %s\n want %s" % (what, k, got, want))
    cycles += machine.run_to(labels["frame_done"])
    img, polygons, cells = S.render(poses, ids)
    want = bytes(R.to_bitmap(img))
    got = bitmap(machine)
    if got != want:
        raise AssertionError(T.diff_report(what, got, want))
    back = SCREENS[1 if mem[T.BACKHI] == 0xE0 else 0]
    for offset, byte in cells.items():
        machine.screens[back][offset] = byte
    for base in SCREENS:
        got_screen = list(mem[base:base + 1000])
        if got_screen != machine.screens[base]:
            bad = [i for i in range(1000) if got_screen[i] != machine.screens[base][i]]
            raise AssertionError("%s: screen RAM $%04x differs in %d cells, first %d (got $%02x, want $%02x)"
                                 % (what, base, len(bad), bad[0], got_screen[bad[0]], machine.screens[base][bad[0]]))
    return cycles, polygons


def clipped(poses):
    edges = set()
    for angles, pos in poses:
        sx, sy, _ = S.transform(angles, pos)
        if min(sx) < 0:
            edges.add("left")
        if max(sx) > S.W:
            edges.add("right")
        if min(sy) < 0:
            edges.add("top")
        if max(sy) > S.H:
            edges.add("bottom")
    return edges


def report(cycles, polygons):
    avg, worst = sum(cycles) // len(cycles), max(cycles)
    print("    cycles/frame min %d avg %d max %d (py65, 1 MHz, no VIC cycle stealing)" % (min(cycles), avg, worst))
    print("    polygons/frame avg %d max %d; turbo needed for the worst frame: PAL %.1fx, NTSC %.1fx"
          % (sum(polygons) // len(polygons), max(polygons), worst / T.PAL_FRAME, worst / T.NTSC_FRAME))


def animation(nobj, frames):
    print("%d ship(s), %d animation frames" % (nobj, frames))
    machine = build("ship%d_test" % nobj, nobj)
    cycles, polygons, counts = [], [], {}
    for t in range(frames):
        order = S.draw_order(nobj, t)
        poses = [S.state(i, t) for i in order]
        c, n = frame(machine, poses, "%d ships, frame %d" % (nobj, t), ids=order)
        cycles.append(c)
        polygons.append(n)
        for edge in clipped(poses):
            counts[edge] = counts.get(edge, 0) + 1
    print("    vertices, pixels and colours exact; frames clipped per screen edge: %s" % counts)
    report(cycles, polygons)


def random_poses(count=600):
    print("1 ship, %d random positions and orientations (clipping)" % count)
    machine = build("ship1_test", 1)
    rnd = random.Random(11)
    counts = {}
    for n in range(count):
        near = n % 2 == 0      # every other one close and straddling an edge
        z = rnd.randrange(260, 340) if near else rnd.randrange(260, 920)
        reach = 170 if near else 400
        pose = (tuple(rnd.randrange(256) for _ in range(3)),
                (rnd.randrange(-reach, reach + 1), rnd.randrange(-reach, reach + 1), z))
        frame(machine, [pose], "pose %s" % (pose,), poke=True)
        for edge in clipped([pose]):
            counts[edge] = counts.get(edge, 0) + 1
    print("    vertices and pixels exact; clipped per screen edge: %s" % counts)


def clockwise(pts):
    """Order points as a visible face runs on screen (y down)."""
    cx, cy = sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts)
    return sorted(pts, key=lambda p: math.atan2(p[1] - cy, p[0] - cx))


def polygon_cases(count):
    rnd = random.Random(5)
    yield [(-400, -400), (500, -400), (500, 500), (-400, 500)], 9    # covers the screen
    yield [(-50, -50), (-10, -40), (-20, 60)], 5                     # fully left of it
    yield [(170, 10), (400, 20), (200, 90)], 5                       # fully right
    yield [(10, -90), (90, -10), (40, 0)], 5                         # fully above
    yield [(10, 100), (90, 140), (40, 200)], 5                       # fully below
    yield [(80, -430), (81, 530), (79, 50)], 11                      # very tall sliver
    yield [(-430, 49), (590, 50), (80, 51)], 11                      # very wide, flat
    for dy in (129, 200, 254, 255, 256, 257):       # both sides of the 8 bit division
        for dx in (1, 127, 128, 200, 255, 256, 257):
            yield [(10, -100), (10 + dx, dy - 100), (10, dy - 100)], 7
            yield [(150, -90), (150, dy - 90), (150 - dx, dy - 90)], 4
    for i in range(count):
        n = rnd.randrange(3, 9)
        cx, cy = rnd.randrange(-20, 181), rnd.randrange(-20, 121)
        if i % 4 == 0:          # convex, on an ellipse
            a, b = rnd.randrange(2, 200), rnd.randrange(2, 200)
            pts = clockwise([(cx + int(a * math.cos(w)), cy + int(b * math.sin(w)))
                             for w in (rnd.random() * 6.283 for _ in range(n))])
        elif i % 4 == 1:        # far off screen vertices
            pts = clockwise([(rnd.randrange(-430, 591), rnd.randrange(-430, 531)) for _ in range(n)])
        elif i % 4 == 2:
            pts = clockwise([(cx + rnd.randrange(-60, 61), cy + rnd.randrange(-60, 61)) for _ in range(n)])
        else:                   # any order: not a polygon the scene makes, must still match
            pts = [(cx + rnd.randrange(-60, 61), cy + rnd.randrange(-60, 61)) for _ in range(n)]
        yield pts, rnd.randrange(1, 13)


def polygon_unit(count=700):
    print("rasterizer: polygons with 3..8 vertices, on and off screen, through draw_polyn")
    machine = build("ship1_test", 1)
    machine.run_to(machine.labels["main_loop"])
    mem, mpu, labels = machine.mem, machine.mpu, machine.labels
    for dy in range(1, 32):         # the slope table built at start
        for dx in range(64):
            a = 0x8000 + dy * 64 + dx
            assert mem[a] | mem[a + 0x800] << 8 == (dx << 8) // dy, ("slope table", dx, dy)
    print("    slope table of %d entries exact" % (31 * 64))
    total = drawn = 0
    for pts, level in polygon_cases(count):
        mem[0x6000:0x6000 + 8000] = [0] * 8000
        mem[T.BACKHI] = 0x60
        mem[labels["pfirst"]], mem[labels["plimit"]] = 0, len(pts)
        mem[labels["face_index"]:labels["face_index"] + len(pts)] = range(len(pts))
        mem[T.LEVEL] = level
        for i, (x, y) in enumerate(pts):
            mem[labels["scrxlo"] + i], mem[labels["scrxhi"] + i] = x & 255, (x >> 8) & 255
            mem[labels["scrylo"] + i], mem[labels["scryhi"] + i] = y & 255, (y >> 8) & 255
        mpu.sp = 0xFD
        mem[0x01FE], mem[0x01FF] = 0xFF, 0x03          # return to $0400
        mpu.pc = labels["draw_polyn"]
        machine.run_to(0x0400)
        img = R.blank()
        S.draw_poly(img, pts, level)
        got, want = bytes(mem[0x6000:0x6000 + 8000]), bytes(R.to_bitmap(img))
        if got != want:
            raise AssertionError(T.diff_report("polygon %s level %d" % (pts, level), got, want))
        total += 1
        drawn += any(want)
    assert drawn > total // 2, "most test polygons are empty: the test is weak"
    print("    %d polygons pixel exact, %d of them with visible pixels" % (total, drawn))


def clear_unit(count=300):
    """clear_dirty alone: every run width 1..40, in both buffers."""
    print("clearing: lists of runs through clear_dirty")
    machine = build("ship1_test", 1)
    machine.run_to(machine.labels["main_loop"])
    mem, mpu, labels = machine.mem, machine.mpu, machine.labels
    rnd = random.Random(3)
    runs = [(n % 25, c0, c0 + n - 1) for n in range(1, 41) for c0 in (0, 40 - n)]
    for _ in range(count):
        c0 = rnd.randrange(40)
        runs.append((rnd.randrange(25), c0, rnd.randrange(c0, 40)))
    for k, run in enumerate(runs):
        buf = k % 2
        base = (0x6000, 0xE000)[buf]
        batch = [run] + ([runs[k - 1]] if k % 3 == 0 else [])
        mem[base:base + 8000] = [0xFF] * 8000
        mem[T.BACKHI] = base >> 8
        mem[labels["ncells"] + buf] = len(batch)
        page = 0x200 + 0x300 * buf
        for i, (row, first, last) in enumerate(batch):
            mem[page + i], mem[page + 0x100 + i], mem[page + 0x200 + i] = row, first, last
        mpu.sp = 0xFD
        mem[0x01FE], mem[0x01FF] = 0xFF, 0x03          # return to $0400
        mpu.pc = labels["clear_dirty"]
        machine.run_to(0x0400)
        want = [0xFF] * 8000
        for row, first, last in batch:
            want[row * 320 + first * 8:row * 320 + last * 8 + 8] = [0] * ((last - first + 1) * 8)
        got = list(mem[base:base + 8000])
        if got != want:
            raise AssertionError(T.diff_report("runs %s in $%04x" % (batch, base), bytes(got), bytes(want)))
        assert mem[labels["ncells"] + buf] == 0, "the list was not emptied"
    print("    %d lists cleared exactly" % len(runs))


def selftest():
    print("self test: corrupt dither, colour, clearing, culling and slopes, expect mismatches")
    machine = build("ship_test_broken", 3)
    for level in range(13):
        machine.mem[machine.labels["pat_even"] + level] ^= 0x01
    order = S.draw_order(3, 0)

    def must_fail(broken):
        try:
            frame(broken, [S.state(i, 0) for i in order], "corrupted", ids=order)
        except AssertionError as e:
            print("    detected: %s" % e)
            return
        raise AssertionError("corrupted build still passes: the test is vacuous")

    must_fail(machine)
    machine = build("ship_test_broken", 3)
    machine.mem[machine.labels["obj_color"] + 1] ^= 0x11
    must_fail(machine)
    # break the clearing: skip every other cell, so old pixels stay behind
    machine = build("ship_test_broken", 3)
    step = machine.labels["cstores"] + 8 * 3 + 2    # operand of sbc #8
    assert machine.mem[step] == 8
    machine.mem[step] = 16
    try:
        for t in range(8):
            order = S.draw_order(3, t)
            frame(machine, [S.state(i, t) for i in order], "broken clear, frame %d" % t, ids=order)
    except AssertionError as e:
        print("    detected: %s" % e)
    else:
        raise AssertionError("broken clearing still passes: the test is vacuous")
    # the culling distances, then the slope table (built by the program itself)
    machine = build("ship_test_broken", 3)
    start = machine.labels["face_dhi"]
    for f in range(len(S.FACES)):
        machine.mem[start + f] ^= 0x20
    must_fail(machine)
    machine = build("ship_test_broken", 3)
    machine.run_to(machine.labels["main_loop"])
    for a in range(0x8000, 0x8800):
        machine.mem[a] ^= 0x80
    must_fail(machine)


GROUPS = [
    ("start", "setup and main loop"), ("clear_back", "clear"), ("build_matrix", "matrix"),
    ("smul", "multiply 8x8 (all callers)"), ("acc_load", "dot product helpers"),
    ("draw_scene", "scene: depth, sort, animation"), ("transform", "vertex transform"), ("facedot", "faces: cull, light"), ("camera", "faces: cull, light"), ("cull_faces", "faces: cull, light"),
    ("draw_faces", "face loop"), ("clear_dirty", "clear"), ("clear_spans", "colour cells"),
    ("draw_polyn", "polygon y range"), ("set_side", "edge setup and division"), ("qtab_init", "data"), ("clamp_row", "polygon y range"), ("fwalk", "edge walk"), ("above", "edge setup and division"), ("walk", "edge walk"),
    ("fill", "row setup"), ("fedge", "masked edge bytes"), ("ffull", "full byte stores: setup"), ("chain", "full byte stores"),
    ("chain_lo", "data"),
]


def profile(nobj=3, frames=64):
    machine = build("ship%d_test" % nobj, nobj)
    machine.run_to(machine.labels["main_loop"])
    machine.cycles_by_pc = {}
    total = sum(machine.run_to(machine.labels["frame_done"]) for _ in range(frames))
    starts = sorted((machine.labels[name], group) for name, group in GROUPS)
    sums = {}
    for pc, c in machine.cycles_by_pc.items():
        group = "data"
        for addr, g in starts:
            if pc >= addr:
                group = g
        sums[group] = sums.get(group, 0) + c
    whole = sum(sums.values())
    print("profile, %d ships, %d frames, avg %d cycles/frame (py65)" % (nobj, frames, total // frames))
    for group, c in sorted(sums.items(), key=lambda kv: -kv[1]):
        print("    %-32s %7d cycles/frame %5.1f %%" % (group, c // frames, 100 * c / whole))


def main():
    if "--profile" in sys.argv:
        profile()
        return
    if "--quick" in sys.argv:
        animation(3, 48)
        random_poses(120)
        polygon_unit(200)
        profile()
        print("OK")
        return
    animation(3, 256)
    animation(1, 128)
    animation(5, 128)
    animation(8, 256)
    random_poses()
    polygon_unit()
    clear_unit()
    selftest()
    print("OK")


if __name__ == "__main__":
    main()

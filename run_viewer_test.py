"""Run the TEST build of the model viewer (ship.asm -D VIEWER=1) in py65 and
compare it with ref/models.py. The keys are emulated as the C64 keyboard matrix:
a key reads low on $dc01 only while its column is selected on $dc00.

    python run_viewer_test.py            all models, 256 frames each, then ship counts
    python run_viewer_test.py --quick    16 frames of each
"""
import sys

import run_test as T  # sets up the py65 and ref paths
from py65.memory import ObservableMemory
import models as M
import scene as S

R = T.R
SCREENS = (0x4000, 0xC000)
VBL, FRAMECNT = 0x09, 0x03
# (column bit on $dc00, row bit on $dc01)
KEYS = {"F1": (0, 4), "+": (5, 0), "-": (5, 3), "SPACE": (7, 4), "DEL": (0, 0), "F7": (0, 3), ".": (5, 4)}


def build(name, **defines):
    prg, labels = T.build(name, "ship.asm", TEST=1, VIEWER=1, **defines)
    machine = T.Machine(prg, labels)
    machine.screens = {a: list(machine.mem[a:a + 1000]) for a in SCREENS}
    machine.held, machine.columns = set(), 0xFF
    memory = ObservableMemory(subject=machine.mem)

    def select(address, value):
        machine.columns = value

    def rows(address):
        value = 0xFF
        for key in machine.held:
            column, row = KEYS[key]
            if not machine.columns >> column & 1:
                value &= ~(1 << row)
        return value & 0xFF

    memory.subscribe_to_write([0xDC00], select)
    memory.subscribe_to_read([0xDC01], rows)
    machine.mpu.memory = machine.mem = memory
    machine.run_to(labels["main_loop"])
    return machine


def state(machine):
    return machine.mem[machine.labels["curmodel"]], machine.mem[machine.labels["nships"]]


def frame(machine, keys=(), tick=True):
    """Render one frame and check it; then the keyboard is sampled with keys held."""
    mem, labels = machine.mem, machine.labels
    m, n = state(machine)
    cycles = 0
    for k in range(n):
        cycles += machine.run_to(labels["object_done"])
        if k == 0:
            t = mem[FRAMECNT]
            order = M.draw_order(n, t)
            machine.held = set(keys)
            if tick:
                mem[VBL] = (mem[VBL] + 1) & 255
        i = order[k]
        name, verts, faces = M.MODELS[(m + i) % len(M.MODELS)]
        sx, sy, levels = S.transform(*S.state(i, t, M.VIEW_OBJECTS), model=(verts, faces))
        if list(mem[labels["facelvl"]:labels["facelvl"] + len(faces)]) != levels:
            raise AssertionError("%s as ship %d, frame %d: face visibility or shade differs" % (name, i, t))
        used = S.used_vertices(faces, levels)       # the others are not computed
        for axis, want in (("scrx", sx), ("scry", sy)):
            lo, hi = labels[axis + "lo"], labels[axis + "hi"]
            got = [mem[lo + v] | mem[hi + v] << 8 for v in used]
            if got != [want[v] & 0xFFFF for v in used]:
                raise AssertionError("%s as ship %d, frame %d: vertices differ (%s)" % (name, i, t, axis))
    cycles += machine.run_to(labels["frame_done"])
    what = "%s, %d ships, frame %d" % (M.MODELS[m][0], n, t)
    img, polygons, cells = M.view(m, t, n)
    base = mem[T.BACKHI] << 8
    got, want = bytes(mem[base:base + 8000]), bytes(R.to_bitmap(img))
    if got != want:
        raise AssertionError(T.diff_report(what, got, want))
    back = SCREENS[1 if mem[T.BACKHI] == 0xE0 else 0]
    for offset, byte in cells.items():
        machine.screens[back][offset] = byte
    for screen in SCREENS:
        if list(mem[screen:screen + 1000]) != machine.screens[screen]:
            raise AssertionError("%s: screen RAM $%04x differs" % (what, screen))
    return cycles, polygons


def all_models(frames):
    machine = build("viewer_test")
    count = len(M.MODELS)
    print("viewer: %d models, %d frames each, one ship, switched with F1" % (count, frames))
    worst = []
    for m in range(count):
        cycles, polygons = [], []
        for n in range(frames):
            # hold F1 for the first three frames: it must have advanced only once
            keys = ["F1"] if (n < 3 and m > 0) or n == frames - 1 else []
            c, p = frame(machine, keys)
            cycles.append(c)
            polygons.append(p)
            want = ((m + 1) % count if n == frames - 1 else m), 1
            assert state(machine) == want, "%s frame %d: %s, want %s" % (M.MODELS[m][0], n, state(machine), want)
        worst.append(max(cycles))
        print("    %-12s cycles avg %6d max %6d, polygons max %2d, pixels and colours exact"
              % (M.MODELS[m][0], sum(cycles) // len(cycles), max(cycles), max(polygons)))
    print("    F1 wraps from the last model to the first; worst frame %d cycles" % max(worst))


def ship_counts(frames):
    """+ up to the limit and - back down, with F1 in between; every count checked."""
    machine = build("viewer_test")
    print("ship counts: + up to %d, %d frames with all of them, - back to 1" % (M.MAXSHIPS, frames))
    worst = {}

    def run(length, keys=()):
        for f in range(length):
            n = state(machine)[1]
            c, _ = frame(machine, keys if f == 0 else ())
            worst[n] = max(worst.get(n, 0), c)

    def press(key, want):
        run(1, [key])
        run(1)                  # release
        assert state(machine)[1] == want, "after %s: %d ships, want %d" % (key, state(machine)[1], want)
        run(6)

    for n in range(2, M.MAXSHIPS + 1):
        press("+", n)
    press("+", M.MAXSHIPS)      # limit
    for _ in range(3):
        run(frames // 3)
        before = state(machine)[0]
        press("F1", M.MAXSHIPS)
        assert state(machine)[0] == (before + 1) % len(M.MODELS)
    held = state(machine)
    for f in range(4):          # holding - removes one ship only
        frame(machine, ["-"])
        assert state(machine) == (held[0], M.MAXSHIPS - 1), "- held for %d frames: %s" % (f + 1, state(machine))
    run(1)
    for n in range(M.MAXSHIPS - 2, 0, -1):
        press("-", n)
    press("-", 1)               # limit
    run(2)
    for n in sorted(worst):
        print("    %d ships: worst frame %7d cycles, turbo needed PAL %4.1fx, NTSC %4.1fx"
              % (n, worst[n], worst[n] / T.PAL_FRAME, worst[n] / T.NTSC_FRAME))


def other_keys():
    """Keys that share a row or a column with ours change nothing; nor does a held
    key without a new video frame."""
    machine = build("viewer_test")
    for key in ("SPACE", "DEL", "F7", "."):
        frame(machine, [key])
        assert state(machine) == (0, 1), "%s changed %s" % (key, state(machine))
        frame(machine)
    for key in ("F1", "+"):
        frame(machine, [key], tick=False)
        assert state(machine) == (0, 1), "%s sampled without a new video frame" % key
    print("keys: SPACE, DEL, F7 and . change nothing; no sampling without a new video frame")


def start_values():
    last = len(M.MODELS) - 1
    machine = build("viewer_test_start", MODEL=last, STARTN=M.MAXSHIPS)
    for _ in range(3):
        frame(machine)
    assert state(machine) == (last, M.MAXSHIPS)
    print("MODEL=n and STARTN=n: start on that model (jastrab) with that many ships")


def selftest():
    print("self test: corrupt a normal, a name glyph and a ship count, expect mismatches")
    for what in ("normal", "name", "count"):
        machine = build("viewer_test_broken", STARTN=2)
        mem, labels = machine.mem, machine.labels
        if what == "normal":
            record = labels["mrec0"]
            verts, faces = mem[record], mem[record + 1]
            start = record + 16 + 3 * verts + faces             # face_bny of the model
            for i in range(faces):
                mem[start + i] ^= 0x40
        elif what == "name":
            mem[labels["mrec0"] + 4] = 26 * 5
        try:
            for f in range(8):
                frame(machine)
                if what == "count":                             # engine draws one ship more
                    mem[labels["nships"]] = 3
                    machine.run_to(labels["frame_done"])
                    img = M.view(0, mem[FRAMECNT], 2)[0]
                    base = mem[T.BACKHI] << 8
                    assert bytes(mem[base:base + 8000]) == bytes(R.to_bitmap(img)), "picture with 3 ships"
        except AssertionError as e:
            print("    detected: %s" % str(e).split("\n")[0])
        else:
            raise AssertionError("corrupted %s still passes: the test is vacuous" % what)


def main():
    quick = "--quick" in sys.argv
    all_models(16 if quick else 256)
    ship_counts(48 if quick else 256)
    other_keys()
    start_values()
    selftest()
    print("OK")


if __name__ == "__main__":
    main()

# c64poly

Flat shaded, dithered 3D polygons on the Commodore 64 (made for the turbo of the
Commodore 64 Ultimate): rotation, perspective, back face culling and lighting all
computed by the 6510, one render per buffer flip.
Design notes and rules are in `CLAUDE.md`.

Branch `engine-demo-001` keeps the engine demo (ship scenes and model viewer) with
the built `.prg` files. The first build, before the second round of speed work, is
commit `10a92b4`.

## Programs

- `cube.prg` (`main.asm`, spec `ref/raster.py`): one cube, steps A and B.
- `ship.prg` (`ship.asm`, spec `ref/scene.py`): step C, three ships of an original
  design ("Jastrab"), 16 bit screen coordinates, clipping at all four screen edges,
  ships sorted far to near. `ship5.prg` and `ship8.prg` are the same with
  `-D NOBJ=5` and `-D NOBJ=8`.
- `viewer.prg` (`ship.asm -D VIEWER=1`, spec `ref/models.py`): **F1** shows the next
  of 21 models, the name is in the top left corner. **+** and **-** change the number
  of ships (1 to 8): the first one stays in the middle, the added ones fly behind it
  and show the following models. 20 models are the
  `*_redux` files of [Oolite](https://github.com/OoliteProject/oolite) (CC BY-NC-SA
  3.0, see `models/oolite/ATTRIBUTION.md`, **non commercial use only**), the last one
  is Jastrab. Model data is at `$4400-$5fff`.

All show a frames per second counter in the top right corner. **SPACE** toggles
between flipping in step with the display and free running (tearing, and the
animation speeds up because it advances per rendered frame).

Shared code is in `lib/`.

## How to build (Windows)

You need:

- **Python 3.8 or newer** on the PATH (building uses only the standard library).
- **64tass** (used: 1.60.3243), from <https://sourceforge.net/projects/tass64/>.
  Put `64tass.exe` into `tools\64tass\`, or anywhere on the PATH for `build.ps1`
  (the tests look in `tools\64tass\` only).

Then, in this folder:

```
pwsh -File build.ps1
```

It runs the two generators (`gen_data.py`, `gen_ship.py`) and assembles `cube.prg`,
`ship.prg`, `ship5.prg`, `ship8.prg` and `viewer.prg`. All of them have a BASIC
stub: load and `RUN`, or "Run PRG" on the Ultimate. They need the Ultimate's turbo
to run smoothly; on a stock C64 they work but slowly.

By hand, the same is:

```
python gen_data.py
python gen_ship.py
tools\64tass\64tass.exe -a -q main.asm -o cube.prg -l cube.lbl
tools\64tass\64tass.exe -a -q ship.asm -o ship.prg -l ship.lbl
tools\64tass\64tass.exe -a -q ship.asm -D NOBJ=8 -o ship8.prg -l ship8.lbl
tools\64tass\64tass.exe -a -q ship.asm -D VIEWER=1 -o viewer.prg -l viewer.lbl
```

Switches: `-D NOBJ=n` (ships), `-D VIEWER=1` (model viewer), `-D MODEL=n` and
`-D STARTN=n` (viewer: model and ship count at start), `-D TEST=1` (test harness),
`-D PRECALC=1` (stage A, geometry from a table), `-D STOPAT=n` (freeze on frame n),
`-D TURBO=v` (value written to `$d031`, default `$8f` = fastest speed without
badline timing, 0 = do not touch), `-D SHOWFPS=0` (no counter), `-D FREERUN=1`
(start without sync). `64tass` ignores letter case, so a switch must not share its
name with a variable.

## Tests

The tests run the programs in the py65 6502 emulator and compare every pixel with
the Python reference in `ref/`. Install py65 (used: 1.2.0) with
`pip install py65`, or locally: `pip install --target tools\py65 py65==1.2.0`.
VICE (used: GTK3VICE 3.10) is only needed for `vice/run_vice.py`; set the
`VICE_DIR` environment variable to its folder.

```
python run_test.py              # cube: pixel compare, cycles (--profile)
python run_ship_test.py         # ships: pixels, colours, clipping (--quick, --profile)
python run_viewer_test.py       # viewer: all models, ship counts, keys (--quick)
python vice/run_vice.py         # real VIC setup in VICE (--ship, --nosync, --ntsc, --precalc)
python vice/run_vice.py --viewer --model=3 --count=4 0 40
```

## Run on the Ultimate

```
pwsh -File run_ultimate.ps1     # asks for the network password, measures frames/s
```

`$d031` only works when "Turbo Control" is "U64 Turbo Registers" or "TurboEnable
Bit". The script switches it through the REST API (current setting only, not saved
to flash; `-KeepSettings` skips that).

## Results (13 Dec 2026)

Measured with py65 at 1 MHz, without VIC cycle stealing:

| build | frames checked | cycles/frame avg / max |
|---|---|---|
| A (precalculated geometry) | 66 | 121002 / 147839 |
| B (6502 transform) | 256 animation + 332 other orientations | 143608 / 173822 |

A and B averages cover different frame sets (64 and 256 frames).
Worst frame of B needs 8.8x turbo for 50 Hz (PAL), 10.2x for 60 Hz (NTSC). **Estimate**:
badlines and real turbo timing are not included.

Profile of B (64 frames): clear 29 %, row setup 20 %, edge walk 12 %, masked edge
bytes 11 %, multiply 10 %, full byte stores 9 %, vertex transform 5 %, rest 4 %.

VICE 3.10 (PAL and NTSC, real ROMs): screenshots match the reference with 0 wrong
pixels in both buffers, autostarted through the BASIC stub.

### Real hardware

Ultimate 64-II, firmware 3.15a, PAL (13 Dec 2026): `cube.prg` with `TURBO=$8f`,
`$d031` reads back `$8F`, **521 frames in 10.40 s = 50.1 frames/s**, so every PAL
frame gets a new render. Measured from the frame counter at `$0003`; the picture
itself (tearing, timing bar) was not checked by the test. NTSC and a 48 MHz U64
were not run.

## Step C results (py65, 1 MHz, without VIC cycle stealing)

| ships | frames | polygons avg / max | cycles/frame avg / max | turbo needed PAL / NTSC (estimate) |
|---|---|---|---|---|
| 1 | 128 | 8 / 13 | 235845 / 279603 | 14.2x / 16.4x |
| 3 | 256 | 23 / 33 | 483508 / 556331 | 28.3x / 32.5x |
| 5 | 128 | 41 / 51 | 735081 / 853185 | 43.4x / 49.9x |

All frames match `ref/scene.py`, as do 600 random poses and 791 arbitrary polygons
with 3 to 8 vertices. VICE: 0 wrong pixels (PAL, and NTSC in free running mode).
Profile (3 ships): 8x8 multiply 19 %, row setup 15 %, edge walk 12 %, edge setup
9 %, masked bytes 9 %, clear 8 %. A fast 8 bit path in the edge division took edge
setup from 101k to 46k cycles.

### Real hardware (Ultimate 64-II, firmware 3.15a, PAL, 64 MHz, 13 Dec 2026)

| program | synced | free running (on screen counter, 5 samples 1 s apart) |
|---|---|---|
| `ship.prg`, 3 ships | 50 (526 frames in 10.51 s) | 125 to 131 |
| `ship5.prg`, 5 ships | 50 (522 frames in 10.41 s) | 79 to 90 |

The samples cover only part of the animation loop, so they are not the minimum or
average over it. The picture (tearing) and the SPACE key were not checked by the
script.

Limits: the hull of one ship is convex (no face sorting inside a ship), ships are
ordered by their centre, and nothing may cross the near plane.

## Step E: a colour ramp per ship (`-D COLOR=1`, default in `ship.asm`)

Color RAM stays white; the two other colours of each 8x8 cell come from screen RAM,
which is double buffered with the bitmap. Every ship records the column range it
touches in each character row and paints those cells. Screen RAM is never cleared,
because colour is invisible in an empty cell. Ramps: grey, blue, red, green, orange.

Where ships overlap inside a cell, the nearer ship's colours win. Measured in the
reference over 256 frames: 1.0 % of the coloured pixels change colour with 3 ships,
1.9 % with 5 (worst frame 189 pixels of 16000).

py65, 1 MHz, max cycles/frame: 1 ship 291745, 3 ships 577827, 5 ships 885754
(about 4 % over the grey version). All frames match the reference, screen RAM of
both buffers included. VICE shows the reference pixels in the exact `colodore`
palette colours.

Real hardware (Ultimate 64-II, 3.15a, PAL, 64 MHz, 13 Dec 2026), with colour:

| program | synced | free running (5 samples) |
|---|---|---|
| `ship.prg`, 3 ships | 50 (523 frames in 10.40 s) | 120 to 127 |
| `ship5.prg`, 5 ships | 50 (520 frames in 10.37 s) | 77 to 85 |

The picture was checked by eye on the machine and looked fine.

## Step D: speed (py65, 1 MHz, max cycles/frame)

| ships | before (step E) | after |
|---|---|---|
| 1 | 291745 | 195090 |
| 3 | 577827 | 392928 |
| 5 | 885754 | 607672 |
| 8 | - | 884515 |

The cube dropped too (animation max 171794 to 160505), from the faster span fill.
All tests of both programs match their reference; VICE shows the reference pixels
for 3 and 8 ships.

Real hardware (Ultimate 64-II, 3.15a, PAL, 64 MHz, 13 Dec 2026):

| program | synced | free running (5 samples) | before step D |
|---|---|---|---|
| `ship.prg`, 3 ships | 50 (522 frames in 10.41 s) | 176 to 191 | 120 to 127 |
| `ship8.prg`, 8 ships | 50 (522 frames in 10.40 s) | 74 to 84 | - |

What changed, by size of the gain:

- Vertex transform (`transform.asm`): the matrix is constant for a ship, so its
  elements are patched into quarter square table reads.
- Edges: the side (left or right) follows from the edge direction, so there is no
  min/max per row and no row initialisation; unclamped edges use 8.8.
  `ref/scene.py` does the same, which changed 66 pixels over 256 frames of five
  ships compared with the previous reference.
- Division: the integer part is skipped for steep edges, fraction bits unrolled.
- Span fill: edge bytes inline, masks and columns from tables by x.
- Clearing: only the cell runs that the previous frame in that buffer drew
  (lists at `$0200-$07ff`), not all 8000 bytes.

## Model viewer (`viewer.prg`)

py65, 1 MHz: every model matches the reference in all 256 frames, switched with a
simulated F1; worst frame 264788 cycles (transporter). VICE shows the reference
pixels. On a real Ultimate 64-II F1 and the models were checked by eye and work.


Real hardware (Ultimate 64-II, 3.15a, PAL, 64 MHz, 13 Dec 2026): 50 synced (526
frames in 10.50 s), 443 to 463 free running (5 samples, first model, cobra3).
F1 does not toggle free running. An earlier run gave mixed numbers because keys
were pressed while it measured.

Ship count keys (added after that run): py65 emulates the keyboard matrix, checks
all counts and 256 frames with 8 ships; worst frame with 8 ships 761394 cycles.
VICE shows the reference pixels with 1, 5 and 8 ships. On the real Ultimate 64-II
both keys work (checked by hand), and with 8 ships the on screen counter stays at 50
(reported by the user, watched by eye).

## Speed, second round (py65, 1 MHz, cycles per frame)

| Ships | Average before | Average now | Worst before | Worst now |
|---|---|---|---|---|
| 1 | 150649 | 139507 | 195090 | 186590 |
| 3 | 334814 | 300005 | 392918 | 363947 |
| 5 | 511512 | 454814 | 607660 | 565477 |
| 8 | 768056 | 673765 | 884498 | 800584 |

256 frames each, both versions measured the same way, without the first frame (it
holds the start up code). What changed:

- **Visibility in model space** (`transform.asm`): a face is drawn if the camera is
  in front of its plane, and only the vertices of those faces are transformed. The
  reference changed with it (`CULL_MARGIN` in `ref/scene.py`), so the picture is not
  identical to the first build. The old test looked at the first three projected
  vertices only and dropped visible faces where those were almost in a line (seen on
  viper and thargoid). The new one also lets through faces that are just about edge
  on: the filler draws nothing for a face that really is turned away.
- **No vertex copies**: the polygon code reads the screen coordinates through the
  face's index list.
- **Slope table**: edges with dx < 64 and dy < 32 (97.7 % of them with 8 ships) read
  floor(dx * 256 / dy) from a 4 KB table at `$8000-$8fff`, built at start. Same
  result as the division, no change of the picture.

Not tried on a real Ultimate yet.

## Notes

- Stage A was rewritten from the description in `CLAUDE.md`; the original sources
  were not on this computer, so the older figures there (139k / 153k) do not apply.
- A single convex cube needs no depth sorting; back face culling is enough. Sorting
  comes with more objects (step C).
- Edge slopes still use shift and subtract division; the reciprocal table is used
  for the perspective only.

## License

The code is under the MIT License (`LICENSE`). The ship models in `models/oolite/`
come from [Oolite](https://github.com/OoliteProject/oolite) and **are not MIT**: they
stay under CC BY-NC-SA 3.0 (attribution, non commercial, share alike), and so do the
data generated from them and any `viewer.prg` built with them. See
`models/oolite/ATTRIBUTION.md`.

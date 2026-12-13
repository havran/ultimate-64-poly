; Step C: several flat shaded ships with 16 bit screen coordinates, clipping and
; painter's ordering. ref/scene.py is the spec; run_ship_test.py compares the two
; pixel for pixel.
;
; Build switches (-D name=value):
;   NOBJ=1..8  number of ships
;   COLOR=0|1  a colour ramp per ship (screen RAM, double buffered); default 1
;   VIEWER=1   model viewer: F1 changes the model, + and - the number of ships
;              (viewer.asm)
;   MODEL=n    viewer: model shown at start
;   STARTN=1..8  viewer: ships at start
;   TEST=1     no VIC setup and no raster wait (py65 harness)
;   STOPAT=n   freeze after showing frame n (VICE screenshot check)
;   SHOWFPS=0|1 counter in the corner (default on, off with TEST)
;   FREERUN=1  start without waiting for the display (SPACE toggles)
;   TURBO=v    value for the Ultimate speed register $d031, 0 = leave it alone

        .weak
TEST    = 0
STOPAT  = -1
TURBO   = $8f
NOBJ    = 3
COLOR   = 1
VIEWER  = 0
MODEL   = 0
STARTN  = 1
        .endweak

; ------------------------------------------------------------ zero page (from $80)
ex0     = $80           ; edge end points, 16 bit signed
ey0     = $82
ex1     = $84
ey1     = $86
dy16     = $88           ; 2 bytes
slope   = $8a           ; 3 bytes, 16.8 signed
xa      = $8d           ; 3 bytes, 16.8 signed
dvd     = $90           ; 3 bytes: dividend, then quotient
remd    = $93           ; 2 bytes
endrow  = $95
sgn     = $96
pfirst  = $97           ; current polygon: face_index[pfirst .. plimit-1]
ymin16  = $98
ymax16  = $9a
ma      = $9c           ; 2 bytes: rows above the screen
plimit  = $9e
posx    = $b0           ; object position, 16 bit signed
posy    = $b2
posz    = $b4
t16     = $b6
obj     = $b8
vk      = $b9
tmp2    = $ba
rptr    = $bc           ; 2 bytes: pointer into recipz
ordk    = $be
ccol    = $c0           ; colour byte being painted
scrbase = $c1           ; screen RAM page of the back buffer
pend    = $c2
ccnt    = $c7           ; entries of a clear list
cc0     = $c8           ; first column of the entry being cleared
cwid    = $c9           ; its width - 1
bufn    = $ca           ; 0 = buffer A, 1 = buffer B
curmodel = $cb          ; viewer: model shown, and its size
nverts  = $cc
nvm1    = $cd
nfaces  = $ce
nidx    = $cf
src     = $d0           ; 2 bytes: model record being copied
ncopy   = $d2
prevkeys = $d3          ; viewer keys down at the last sample
mkframe = $d4
nships  = $d5           ; viewer: number of ships
loaded  = $d6           ; viewer: model in the buffers
keybits = $d7
mcolor  = $d8           ; viewer: colour ramp of the model in the buffers

; per buffer: character row, first and last column of everything drawn into it
lists   = $0200         ; 6 pages: A at $0200-$04ff, B at $0500-$07ff

        .include "lib/zp.asm"
        .include "lib/init.asm"
        jsr qtab_init           ; slopes of short edges
.if VIEWER
        jsr viewer_init
.fi

main_loop
.if !TEST
        lda #2                  ; timing bar: red while rendering
        sta $d020
.fi
.if COLOR
        jsr clear_dirty
.else
        jsr clear_back
.fi
        jsr draw_scene
.if VIEWER
        jsr draw_name
.fi
.if COUNTER
        jsr fps_draw
.fi
.if !TEST
        lda #0
        sta $d020
        jsr wait_flip
.if COUNTER
        jsr frame_shown
.fi
.fi
.if VIEWER
        jsr model_keys
.fi
frame_done
.if STOPAT >= 0
        lda framecnt
        cmp #STOPAT
        bne +
halt    jmp halt
+
.fi
        lda backhi
        eor #$80                ; $60 <-> $e0
        sta backhi
        inc framecnt
        jmp main_loop

        .include "lib/video.asm"
        .include "lib/matrix.asm"
        .include "lib/math.asm"

; ------------------------------------------------------------ scene
; depth of every ship, then draw them far to near
draw_scene
        ldx #0
zloop   stx obj
        txa
        clc
        adc #2*MAXOBJ           ; axis z
        tax
        jsr axis_value
        ldx obj
        lda t16
        sta objzlo,x
        lda t16+1
        sta objzhi,x
        ; insertion sort: larger z first, equal keeps the lower index first
        txa
        tay                     ; y = slot being filled
sortl   cpy #0
        beq place
        lda order-1,y
        tax
        lda objzlo,x
        sec
        ldx obj
        sbc objzlo,x            ; previous.z - new.z
        lda order-1,y
        tax
        lda objzhi,x
        ldx obj
        sbc objzhi,x
        bpl place               ; previous is not nearer: keep it in front of us
        lda order-1,y
        sta order,y
        dey
        jmp sortl
place   lda obj
        sta order,y
        ldx obj
        inx
.if VIEWER
        cpx nships
.else
        cpx #NOBJ
.fi
        bne zloop

        lda #0
        sta ordk
oloop   ldx ordk
        lda order,x
        sta obj
.if VIEWER
        jsr use_model
.fi
        jsr object_setup
object_ready
        jsr transform
object_done
.if COLOR
        jsr clear_spans
.fi
        jsr draw_faces
.if COLOR
        jsr paint_cells
.fi
        inc ordk
        lda ordk
.if VIEWER
        cmp nships
.else
        cmp #NOBJ
.fi
        bne oloop
        rts

.if COLOR
; column range per character row touched by the current ship
clear_spans
        ldx #24
-       lda #255
        sta rowmin,x
        lda #0
        sta rowmax,x
        dex
        bpl -
        rts

; give those cells the ship's colours in the back buffer's screen RAM
paint_cells
.if VIEWER
        lda mcolor
.else
        ldx obj
        lda obj_color,x
.fi
        sta ccol
        lda backhi
        and #$80
        ora #$40                ; $4000 (buffer A) or $c000 (buffer B)
        sta scrbase
        ldy #0                  ; also note the cells for clearing this buffer
        lda #>lists
        bit backhi
        bpl +
        iny
        lda #(>lists) + 3
+       sta pl_row+2
        clc
        adc #1
        sta pl_min+2
        adc #1
        sta pl_max+2
        sty bufn
        lda ncells,y
        sta ccnt
        ldx #24
ploop   lda rowmax,x
        cmp rowmin,x            ; untouched rows have max 0 < min 255
        bcc pnext
        sta pend
        ldy ccnt
pl_max  sta lists,y             ; page patched
        lda rowmin,x
pl_min  sta lists,y
        txa
pl_row  sta lists,y
        inc ccnt
        lda scrrowlo,x
        sta rptr
        lda scrrowhi,x
        clc
        adc scrbase
        sta rptr+1
        ldy rowmin,x
        lda ccol
-       sta (rptr),y
        cpy pend
        beq pnext
        iny
        bne -
pnext   dex
        bpl ploop
        ldy bufn
        lda ccnt
        sta ncells,y
        rts

; clear the cells that the previous frame in this buffer drew
clear_dirty
        ldy #0
        lda #>lists
        bit backhi
        bpl +
        iny
        lda #(>lists) + 3
+       sta cd_row+2
        clc
        adc #1
        sta cd_min+2
        adc #1
        sta cd_max+2
        lda ncells,y
        sta ccnt
        lda #0
        sta ncells,y
cdloop  ldx ccnt
        bne +
        rts
+       dex
        stx ccnt
cd_row  lda lists,x             ; page patched
        asl a
        asl a
        tay                     ; y = first logical row of the character row
cd_min  lda lists,x
        sta cc0
cd_max  lda lists,x
        sec
        sbc cc0
        sta cwid
        ldx cc0
        lda colofs,x
        clc
        adc rowlo,y
        sta rptr                ; first byte of the run, a multiple of 8
        lda rowhi,y
        adc colhi,x
        adc backhi
        .for i in range(8)
        sta cstores + i*3 + 2   ; high bytes of the eight stores
        .next
        lda rptr
        clc
        .for i in range(8)
        sta cstores + i*3 + 1
        .if i < 7
        adc #1                  ; no carry out of a multiple of 8
        .fi
        .next
        lda cwid
        cmp #32
        bcc csmall
        sbc #32                 ; more than 32 cells: the ones past 256 bytes first
        asl a
        asl a
        asl a
        tax
        .for i in range(8)
        inc cstores + i*3 + 2
        .next
        jsr crun
        .for i in range(8)
        dec cstores + i*3 + 2
        .next
        lda #31
csmall  asl a
        asl a
        asl a
        tax
        jsr crun
        jmp cdloop

; clear cells X/8 .. 0 of the run; the store addresses are patched
crun    sec
cagain  lda #0
cstores
        .for i in range(8)
        sta $ffff,x
        .next
        txa
        sbc #8
        tax
        bcs cagain
        rts
.fi

; X = axis * MAXOBJ + object -> t16 = base + floor(sin(phase + rate*t) * amp / 128)
axis_value
        lda obj_rate,x
        ldy framecnt
        jsr umul
        lda prod
        clc
        adc obj_phase,x
        tay
        lda sintab,y
        sta sgn
        bpl +
        eor #$ff
        clc
        adc #1
+       ldy obj_amp,x
        jsr umul                ; |sin| * amp
        bit sgn
        bpl +
        sec
        lda #0
        sbc prod
        sta prod
        lda #0
        sbc prod+1
        sta prod+1
+       asl prod                ; >> 7 = upper bytes of prod << 1, sign extended
        rol prod+1
        lda #0
        adc #$ff
        eor #$ff
        sta tmp2
        lda prod+1
        clc
        adc obj_blo,x
        sta t16
        lda tmp2
        adc obj_bhi,x
        sta t16+1
        rts

; angles and position of ship obj in frame framecnt
object_setup
        ldx obj
        jsr angle
        sta ang
        txa
        clc
        adc #MAXOBJ
        tax
        jsr angle
        sta ang+1
        txa
        clc
        adc #MAXOBJ
        tax
        jsr angle
        sta ang+2
        ldx obj
        jsr axis_value
        lda t16
        sta posx
        lda t16+1
        sta posx+1
        lda obj
        clc
        adc #MAXOBJ
        tax
        jsr axis_value
        lda t16
        sta posy
        lda t16+1
        sta posy+1
        ldx obj
        lda objzlo,x
        sta posz
        lda objzhi,x
        sta posz+1
        rts

angle   lda obj_step,x
        ldy framecnt
        jsr umul
        lda prod
        clc
        adc obj_start,x
        rts

        .include "transform.asm"

; t16 = (16 bit value at zero page X) + A (signed byte)
offset16
        ldy #0
        cmp #0
        bpl +
        dey
+       clc
        adc $00,x
        sta t16
        tya
        adc $01,x
        sta t16+1
        rts

; t16 = A +- ((|t16| * recipv) >> 8), sign of t16
project
        sta tmp2                ; screen centre
        lda t16+1
        sta sgn
        bpl +
        sec
        lda #0
        sbc t16
        sta t16
        lda #0
        sbc t16+1
        sta t16+1
+       lda t16
        ldy recipv
        jsr umul
        ldx #0                  ; X = high byte of the offset
        lda prod+1
        ldy t16+1               ; 0 or 1
        beq +
        clc
        adc recipv
        bcc +
        inx
+       bit sgn
        bmi pneg
        clc
        adc tmp2
        sta t16
        txa
        adc #0
        sta t16+1
        rts
pneg    sta t16
        stx t16+1
        lda tmp2
        sec
        sbc t16
        sta t16
        lda #0
        sbc t16+1
        sta t16+1
        rts

; ------------------------------------------------------------ faces
draw_faces
        lda #0
        sta fidx
dfloop  ldx fidx
        lda facelvl,x           ; set by cull_faces
        beq dfnext
        sta level
        lda face_start,x
        sta pfirst
        clc
        adc face_count,x
        sta plimit
        jsr draw_polyn
dfnext  inc fidx
        lda fidx
.if VIEWER
        cmp nfaces
.else
        cmp #NFACE
.fi
        bne dfloop
        rts

        .include "poly16.asm"
.if VIEWER
        .include "viewer.asm"
        .cerror !TEST && !COUNTER, "F1 is sampled by the video frame counter"
.fi
        .include "lib/fill.asm"
        .include "lib/fps.asm"

ncells  .byte 0, 0              ; entries in the clear lists
rowmin  .fill 25
rowmax  .fill 25
objzlo  .fill MAXOBJ
objzhi  .fill MAXOBJ
order   .fill MAXOBJ
facelvl .fill NFACE, 0
vused   .fill NVERT, 0
scrxlo  .fill NVERT
scrxhi  .fill NVERT
scrylo  .fill NVERT
scryhi  .fill NVERT

        .include "ship.inc"

        .cerror * > $4000, "code and data overlap the screen at $4000"

.if VIEWER
        * = $4400               ; free RAM: VIC bank 1 only shows screen and bitmap
        .include "models.inc"
        .cerror * > $6000, "model records overlap the bitmap at $6000"
.fi

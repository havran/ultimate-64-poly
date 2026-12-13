; Polygon with 3..8 vertices, clipped to the screen while walking the edges:
; the vertices are face_index[pfirst .. plimit-1], their 16 bit screen coordinates
; scrx/scry, the shade is level. Ends in lib/fill.asm.

draw_polyn
        ldy pfirst
        ldx face_index,y
        lda scrylo,x
        sta ymin16
        sta ymax16
        lda scryhi,x
        sta ymin16+1
        sta ymax16+1
        iny
yloop   ldx face_index,y
        lda scrylo,x
        cmp ymin16
        lda scryhi,x
        sbc ymin16+1
        bpl +
        lda scrylo,x
        sta ymin16
        lda scryhi,x
        sta ymin16+1
+       lda ymax16
        cmp scrylo,x
        lda ymax16+1
        sbc scryhi,x
        bpl +
        lda scrylo,x
        sta ymax16
        lda scryhi,x
        sta ymax16+1
+       iny
        cpy plimit
        bne yloop
        ; ymin = clamp(ymin16, 0, 100), ymax likewise
        lda ymin16
        ldx ymin16+1
        jsr clamp_row
        sta ymin
        lda ymax16
        ldx ymax16+1
        jsr clamp_row
        sta ymax
        lda ymin
        cmp ymax
        bcc +
        rts
+       lda pfirst
        sta vk
eloop   ldy vk
        ldx face_index,y
        lda scrxlo,x
        sta ex0
        lda scrxhi,x
        sta ex0+1
        lda scrylo,x
        sta ey0
        lda scryhi,x
        sta ey0+1
        iny
        cpy plimit
        bne +
        ldy pfirst
+       ldx face_index,y
        lda scrxlo,x
        sta ex1
        lda scrxhi,x
        sta ex1+1
        lda scrylo,x
        sta ey1
        lda scryhi,x
        sta ey1+1
        jsr edge16
        inc vk
        lda vk
        cmp plimit
        bne eloop
        jmp fill

; Slopes of short edges come from a table: floor(dx * 256 / dy) for dx < QW and
; dy < QH, exactly what the division below gives. Low bytes at QTAB, high bytes
; 2 KB above, rows of QW bytes. Built once at start.
QTAB    = $8000
QW      = 64
QH      = 32

qtab_init
        ldx #1                  ; x = dy
qrow    stx dy16
        lda qrowlo,x
        sta qlput+1
        sta qhput+1
        lda qrowhi,x
        sta qlput+2
        ora #>(QW * QH)
        sta qhput+2
        lda #0
        sta dvd                 ; quotient
        sta dvd+1
        sta remd                ; remainder
        tay                     ; y = dx
qcol    lda dvd
qlput   sta QTAB,y              ; patched
        lda dvd+1
qhput   sta QTAB,y              ; patched
        lda remd                ; next dx: add 256 / dy and its remainder
        clc
        adc qstep_r,x
        cmp dy16
        bcc +
        sbc dy16                ; carry stays set: one more in the quotient
+       sta remd
        lda dvd
        adc qstep_lo,x
        sta dvd
        lda dvd+1
        adc qstep_hi,x
        sta dvd+1
        iny
        cpy #QW
        bne qcol
        inx
        cpx #QH
        bne qrow
        rts

; X:A = signed row -> A = row clamped to 0..100
clamp_row
        cpx #0
        bmi czero
        bne cmax
        cmp #100
        bcc +
cmax    lda #100
+       rts
czero   lda #0
        rts

; X:A = table that the next edge writes
set_side
        sta fput+1
        stx fput+2
        sta wput+1
        stx wput+2
        rts

; one bit of A / dy16 (A = remainder < dy16), shifted into dvd
fracbit .macro
        asl a
        bcs over                ; 9 bit remainder
        cmp dy16
        bcc shift
        sbc dy16                ; no borrow: carry stays set
        bcs shift
over    sbc dy16
        sec
shift   rol dvd
        .endm

; walk (ex0,ey0)-(ex1,ey1), writing its side's table for the rows on screen
edge16  lda ey0
        cmp ey1
        bne +
        lda ey0+1
        cmp ey1+1
        bne +
        rts                     ; horizontal
+       lda ey1
        cmp ey0
        lda ey1+1
        sbc ey0+1
        bmi upward
        lda #<right             ; going down: right side
        ldx #>right
        jsr set_side
        jmp sorted
upward  lda #<left              ; going up: left side
        ldx #>left
        jsr set_side
        ldx #1                  ; swap the end points
-       lda ex0,x
        ldy ex1,x
        sta ex1,x
        sty ex0,x
        lda ey0,x
        ldy ey1,x
        sta ey1,x
        sty ey0,x
        dex
        bpl -
sorted  lda ey1+1               ; entirely above: ey1 <= 0
        bmi edrop
        ora ey1
        beq edrop
        lda ey0                 ; entirely below: ey0 >= 100
        cmp #100
        lda ey0+1
        sbc #0
        bmi +
edrop   rts
+       sec
        lda ey1
        sbc ey0
        sta dy16
        lda ey1+1
        sbc ey0+1
        sta dy16+1
        ; dividend |dx| << 8
        sec
        lda ex1
        sbc ex0
        sta dvd+1
        lda ex1+1
        sbc ex0+1
        sta dvd+2
        sta sgn
        bpl +
        sec
        lda #0
        sbc dvd+1
        sta dvd+1
        lda #0
        sbc dvd+2
        sta dvd+2
+       lda #0
        sta dvd
        ldx dy16+1
        bne towide
        ldx dvd+2
        beq narrow
towide  jmp wide
narrow
        ; common case: |dx| and dy fit in a byte; short edges are in the table
        ldx dy16
        cpx #QH
        bcs divide
        lda dvd+1
        cmp #QW
        bcs divide
        ora qrowlo,x
        sta qlget+1
        sta qhget+1
        lda qrowhi,x
        sta qlget+2
        ora #>(QW * QH)
        sta qhget+2
qlget   lda QTAB                ; patched
        sta dvd
qhget   lda QTAB                ; patched
        sta dvd+1
        jmp divided             ; dvd+2 is 0
divide  ldx #0
        lda dvd+1               ; A = remainder
        cmp dy16
        bcs bigq
        stx dvd+1               ; |dx| < dy: the integer part is 0 (X = 0)
        jmp frac
bigq    lda #0
        ldx #8                  ; integer part
nloop   asl dvd+1
        rol a
        bcs +                   ; remainder above 255
        cmp dy16
        bcc ++
+       sbc dy16
        inc dvd+1
+       dex
        bne nloop
frac    .for i in range(8)      ; fraction bits, unrolled
        #fracbit
        .next
        jmp divided
wide    sta remd
        sta remd+1
        ldx #24                 ; restoring division, 24 by 16 bit
dloop   asl dvd
        rol dvd+1
        rol dvd+2
        rol remd
        rol remd+1
        sec
        lda remd
        sbc dy16
        tay
        lda remd+1
        sbc dy16+1
        bcc +
        sta remd+1
        sty remd
        inc dvd
+       dex
        bne dloop
divided bit sgn
        bmi +
        lda dvd
        sta slope
        lda dvd+1
        sta slope+1
        lda dvd+2
        sta slope+2
        jmp start_x
+       sec
        lda #0
        sbc dvd
        sta slope
        lda #0
        sbc dvd+1
        sta slope+1
        lda #0
        sbc dvd+2
        sta slope+2
start_x lda #$80                ; xa = ex0 + 0.5
        sta xa
        lda ex0
        sta xa+1
        lda ex0+1
        sta xa+2
        ldy ey0
        lda ey0+1
        bmi above
        ; both ends inside 0..160: no clamping, 8.8 is enough
        lda ex0+1
        ora ex1+1
        bne tovis
        lda ex0
        cmp #161
        bcs tovis
        lda ex1
        cmp #161
        bcc inside
tovis   jmp visible
inside
        ldx #100                ; endrow = min(ey1, 100)
        lda ey1+1
        bne +
        lda ey1
        cmp #100
        bcs +
        tax
+       stx endrow
fwalk   lda xa+1
fput    sta left,y              ; patched: left or right
        clc
        lda xa
        adc slope
        sta xa
        lda xa+1
        adc slope+1
        sta xa+1
        iny
        cpy endrow
        bne fwalk
        rts
above
        ; above the screen: xa += slope * -ey0 (slope and xa are consumed)
        sec
        lda #0
        sbc ey0
        sta ma
        lda #0
        sbc ey0+1
        sta ma+1
skip    lsr ma+1
        ror ma
        bcc +
        clc
        lda xa
        adc slope
        sta xa
        lda xa+1
        adc slope+1
        sta xa+1
        lda xa+2
        adc slope+2
        sta xa+2
+       lda ma
        ora ma+1
        beq skipped
        asl slope
        rol slope+1
        rol slope+2
        jmp skip
skipped ; slope was shifted while multiplying: compute it again from the quotient
        bit sgn
        bmi +
        lda dvd
        sta slope
        lda dvd+1
        sta slope+1
        lda dvd+2
        sta slope+2
        jmp ++
+       sec
        lda #0
        sbc dvd
        sta slope
        lda #0
        sbc dvd+1
        sta slope+1
        lda #0
        sbc dvd+2
        sta slope+2
+       ldy #0
visible ldx #100                ; endrow = min(ey1, 100)
        lda ey1+1
        bne +
        lda ey1
        cmp #100
        bcs +
        tax
+       stx endrow
walk    lda xa+2
        bmi wzero
        bne wmax
        lda xa+1
        cmp #161
        bcc wput
wmax    lda #160
        bne wput
wzero   lda #0
wput    sta left,y              ; patched: left or right
        clc
        lda xa
        adc slope
        sta xa
        lda xa+1
        adc slope+1
        sta xa+1
        lda xa+2
        adc slope+2
        sta xa+2
        iny
        cpy endrow
        bne walk
        rts

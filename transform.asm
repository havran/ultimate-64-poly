; Visibility, face lighting and vertex transform of one ship.
;
; Back faces are found first, in model space: a face is visible if the camera is
; in front of its plane (n . camera > n . vertex - margin). Only the vertices of
; visible faces are then rotated and projected.
;
; The matrix is constant for a whole ship, so each of its elements m is written into
; the operands of the table reads. With f(x) = x*x/4 and v stored as v ^ $80 in Y,
; m * v = f(m + v) - f(v - m), exact, no sign handling, about 26 cycles.

r0      = $c3           ; 2 bytes: running sum of a dot product
r1      = $c5           ; 2 bytes: next term

; product of the patched element and the biased value in Y -> \1 (16 bit)
term    .macro
        sec
sl      lda sqx_lo,y
dl      sbc sqx_lo,y
        sta \1
sh      lda sqx_hi,y
dh      sbc sqx_hi,y
        sta \1+1
        .endm

CULL_HI = CULL_MARGIN >> 8

; dot product of three patched elements with (\1,x \2,x \3,x) -> Y = low byte,
; A = high byte of the sum
sumrow  .macro
        ldy \1,x
t0      #term r0
        ldy \2,x
t1      #term r1
        clc
        lda r0
        adc r1
        sta r0
        lda r0+1
        adc r1+1
        sta r0+1
        ldy \3,x
t2      #term r1
        clc
        lda r0
        adc r1
        tay
        lda r0+1
        adc r1+1
        .endm

; the same -> A = sum >> 7
dotrow  .macro
sum     #sumrow \1, \2, \3
        cpy #$80                ; carry = bit 7 of the low byte
        rol a
        .endm

; write the element \2 (signed byte) into the four table reads of term \1
patch   .macro
        lda \2
        eor #$80                ; sum table from m + 128
        sta \1.sl+1
        sta \1.sh+1
        lda #$80                ; difference table from 128 - m
        sec
        sbc \2
        sta \1.dl+1
        sta \1.dh+1
        ldy #0
        lda \2
        cmp #$80                ; m = -128 starts one page further
        bne +
        iny
+       tya
        clc
        adc #>sqx_lo
        sta \1.dl+2
        tya
        clc
        adc #>sqx_hi
        sta \1.dh+2
        .endm

transform
        jsr build_matrix
        ; light direction in model space
        lda #1
        sta dstep               ; walk matrix columns
        lda #LIGHT_X
        sta vec
        lda #LIGHT_Y
        sta vec+1
        lda #LIGHT_Z
        sta vec+2
        ldx #0
        jsr dot3
        sta mat+9
        ldx #3
        jsr dot3
        sta mat+10
        ldx #6
        jsr dot3
        sta mat+11
        jsr camera
        ; matrix row i is mat+i, mat+3+i, mat+6+i
        #patch rowx.sum.t0, mat+0
        #patch rowx.sum.t1, mat+3
        #patch rowx.sum.t2, mat+6
        #patch rowy.sum.t0, mat+1
        #patch rowy.sum.t1, mat+4
        #patch rowy.sum.t2, mat+7
        #patch rowz.sum.t0, mat+2
        #patch rowz.sum.t1, mat+5
        #patch rowz.sum.t2, mat+8
        #patch facerow.sum.t0, mat+9
        #patch facerow.sum.t1, mat+10
        #patch facerow.sum.t2, mat+11
        #patch camrow.t0, cam+0
        #patch camrow.t1, cam+1
        #patch camrow.t2, cam+2
        jsr cull_faces
.if VIEWER
        lda nvm1
.else
        lda #NVERT-1
.fi
        sta vidx
vloop   ldx vidx
        lda vused,x             ; no visible face uses it
        bne +
        jmp vskip
+       lda #0
        sta vused,x
rowz    #dotrow model_bx, model_by, model_bz
        ldx #posz
        jsr offset16
        lda t16
        sta rptr
        lda t16+1
        clc
        adc #>recipz
        sta rptr+1
        ldy #0
        lda (rptr),y
        sta recipv
        ldx vidx
rowx    #dotrow model_bx, model_by, model_bz
        ldx #posx
        jsr offset16
        lda #SCR_CX
        jsr project
        ldx vidx
        lda t16
        sta scrxlo,x
        lda t16+1
        sta scrxhi,x
rowy    #dotrow model_bx, model_by, model_bz
        ldx #posy
        jsr offset16
        lda #SCR_CY
        jsr project
        ldx vidx
        lda t16
        sta scrylo,x
        lda t16+1
        sta scryhi,x
vskip   dec vidx
        bmi +
        jmp vloop
+       rts

; normal of face X . light -> A
facedot
facerow #dotrow face_bnx, face_bny, face_bnz
        rts

; cam = the camera in model space, >> cshift so that it stays in bytes
camera
        ldx #0                  ; negp = -position (posx, posy, posz)
-       sec
        lda #0
        sbc posx,x
        sta negp,x
        lda #0
        sbc posx+1,x
        sta negp+1,x
        inx
        inx
        cpx #6
        bne -
        lda #0
        sta cshift
cfit    ldx #4                  ; halve until all three are in -64..63
-       lda negp,x
        clc
        adc #64
        tay
        lda negp+1,x
        adc #0
        bne chalve
        cpy #128
        bcs chalve
        dex
        dex
        bpl -
        bmi cdot
chalve  ldx #4
-       lda negp+1,x
        cmp #$80
        ror negp+1,x
        ror negp,x
        dex
        dex
        bpl -
        inc cshift
        bne cfit
cdot    lda negp
        sta vec
        lda negp+2
        sta vec+1
        lda negp+4
        sta vec+2
        ldx #0                  ; matrix columns . vec (dstep is 1)
        jsr dot3
        sta cam
        ldx #3
        jsr dot3
        sta cam+1
        ldx #6
        jsr dot3
        sta cam+2
        rts

; facelvl = shade of every face, 0 = hidden; vused = vertices of the visible ones
cull_faces
        lda #0
        sta fidx
cull    ldx fidx
        ldy face_parent,x
        bmi chull
        lda facelvl,y           ; decal: visible with its face, fixed shade
        bne +
        jmp cset
+       lda face_fixed,x
        jmp cset
chull
camrow  #sumrow face_bnx, face_bny, face_bnz
        clc
        adc #CULL_HI            ; + the margin
        sty ncam
        sta ncam+1
        lda face_dlo,x          ; n . vertex >> cshift (cshift >= 2: z >= 161)
        sta t16
        lda face_dhi,x
        ldy cshift
-       cmp #$80
        ror a
        ror t16
        dey
        bne -
        sta t16+1
        lda t16                 ; visible if this is below n . camera + margin
        cmp ncam
        lda t16+1
        sbc ncam+1
        bpl chide
        jsr facedot             ; normal . light
        tay
        lda shadetab,y
        jmp cset
chide   lda #0
cset    ldx fidx
        sta facelvl,x
        cmp #0
        beq cnext
        ldy face_count,x
        sty tmp2
        ldy face_start,x
-       ldx face_index,y
        sta vused,x             ; any value but 0
        iny
        dec tmp2
        bne -
cnext   inc fidx
        lda fidx
.if VIEWER
        cmp nfaces
.else
        cmp #NFACE
.fi
        beq +
        jmp cull
+       rts

negp    .fill 6, 0
cam     .fill 3, 0
cshift  .byte 0
ncam    .word 0

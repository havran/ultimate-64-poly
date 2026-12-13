; Model viewer part of ship.asm (-D VIEWER=1): F1 shows the next model, + and -
; change the number of ships.
;
; Before a ship is drawn its model is copied from its record (models.inc) into
; fixed buffers, unless it is there already, so the renderer itself reads the same
; addresses as with the built in ship.

viewer_init
        lda #MODEL
        sta curmodel
        lda #STARTN
        sta nships
        lda #$ff
        sta loaded              ; nothing in the buffers yet
        lda #0
        sta prevkeys
        sta mkframe
        rts

; buffers := model of ship obj, which is curmodel + obj (modulo NMODELS)
use_model
        lda curmodel
        clc
        adc obj
        cmp #NMODELS
        bcc +
        sbc #NMODELS
+       cmp loaded
        bne load_model
        rts

; A = model. record: vertices, faces, indices, colour ramp, 12 name glyph
; offsets, data
load_model
        sta loaded
        tax
        lda model_lo,x
        sta src
        lda model_hi,x
        sta src+1
        ldy #0
        lda (src),y
        sta nverts
        sec
        sbc #1
        sta nvm1
        iny
        lda (src),y
        sta nfaces
        iny
        lda (src),y
        sta nidx
        iny
        lda (src),y
        sta mcolor
        lda #16
        jsr srcadd
        #block model_bx, nverts
        #block model_by, nverts
        #block model_bz, nverts
        #block face_bnx, nfaces
        #block face_bny, nfaces
        #block face_bnz, nfaces
        #block face_dlo, nfaces
        #block face_dhi, nfaces
        #block face_parent, nfaces
        #block face_fixed, nfaces
        #block face_start, nfaces
        #block face_count, nfaces
        #block face_index, nidx
        rts

block   .macro
        lda #<\1
        ldx #>\1
        ldy \2
        jsr copyblk
        .endm

; copy Y (1..255) bytes from (src) to X:A and advance src
copyblk sta cput+1
        stx cput+2
        sty ncopy
        ldy #0
-       lda (src),y
cput    sta $ffff,y
        iny
        cpy ncopy
        bne -
        tya
srcadd  clc                     ; src += A
        adc src
        sta src
        bcc +
        inc src+1
+       rts

; F1: next model, +: one more ship, -: one less. Once per press, sampled once per
; video frame. keys down: bit 0 = F1, bit 1 = +, bit 2 = -
model_keys
        lda vbl
        cmp mkframe
        beq mkdone
        sta mkframe
        ldx #0
        lda #$fe                ; column of F1 (row bit 4)
        sta $dc00
        lda $dc01
        and #$10
        bne mkplus
        ldx #1
mkplus  lda #$df                ; column of + (row bit 0) and - (row bit 3)
        sta $dc00
        lda $dc01
        tay
        and #$01
        bne mkminus
        inx
        inx
mkminus tya
        and #$08
        bne mkedge
        txa
        ora #4
        tax
mkedge  lda prevkeys            ; act on keys that were up and are down now
        eor #$ff
        stx prevkeys
        and prevkeys
        sta keybits
        lsr keybits             ; F1
        bcc mk1
        ldx curmodel
        inx
        cpx #NMODELS
        bcc mkset
        ldx #0
mkset   stx curmodel
mk1     lsr keybits             ; +
        bcc mk2
        lda nships
        cmp #MAXOBJ
        bcs mk2
        inc nships
mk2     lsr keybits             ; -
        bcc mkdone
        lda nships
        cmp #2
        bcc mkdone
        dec nships
mkdone  rts

; model name into the back buffer, columns 0-11, logical rows 1-5
draw_name
        ldx curmodel            ; the name is at offset 4 of the model's record
        lda model_lo,x
        sta src
        lda model_hi,x
        sta src+1
        lda #0
        sta p0
        lda #$40                ; the next character row, 320 bytes on
        sta p1
        lda backhi
        sta p0+1
        clc
        adc #1
        sta p1+1
        ldx #11
ncol    stx tmp2
        txa
        clc
        adc #4
        tay
        lda (src),y             ; glyph offset
        pha
        txa
        asl a
        asl a
        asl a
        tay                     ; y = column offset
        pla
        tax                     ; x = glyph
        iny
        iny
        .for r in range(3)
        lda namefont+r,x
        sta (p0),y
        iny
        sta (p0),y
        iny
        .next
        tya
        sec
        sbc #8
        tay
        .for r in range(2)
        lda namefont+3+r,x
        sta (p1),y
        iny
        sta (p1),y
        iny
        .next
        ldx tmp2
        dex
        bpl ncol
        rts

model_bx        .fill MAXV
model_by        .fill MAXV
model_bz        .fill MAXV
face_bnx        .fill MAXF
face_bny        .fill MAXF
face_bnz        .fill MAXF
face_dlo        .fill MAXF
face_dhi        .fill MAXF
face_parent     .fill MAXF
face_fixed      .fill MAXF
face_start      .fill MAXF
face_count      .fill MAXF
face_index      .fill MAXI

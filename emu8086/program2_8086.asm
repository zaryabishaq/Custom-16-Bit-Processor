; Program 2 in 8086 assembly -- for EMU8086 (same algorithm as program2.asm)
; Task: N x 7 by repeated addition, N = 5. Answer: 5 x 7 = 35.
; Run in EMU8086: assemble, emulate, then check RESULT (or AX) = 35 (0023h).
; 8086 has no INC-counter problem to solve: DEC CX is the loop counter here,
; which is the natural 8086 equivalent of the custom processor's loop.
; Note the instruction-count difference for the report: the 8086 loop
; body is 3 instructions (ADD, DEC, JNZ) because DEC sets the zero
; flag itself, while the custom processor's loop body is 4 (ADD, ADD,
; CMP, JNZ) -- the custom set has no DEC, which is exactly why the
; group's INC is useful there.

.MODEL SMALL
.STACK 100H
.DATA
    RESULT DW ?             ; answer goes here: 35
.CODE
MAIN PROC
    MOV AX, @DATA
    MOV DS, AX

    MOV CX, 5               ; CX = N = 5, number of passes
    MOV AX, 0               ; AX = sum = 0
    MOV BX, 7               ; BX = 7, added once per pass
ADD_LOOP:
    ADD AX, BX              ; sum = sum + 7
    DEC CX                  ; counter = counter - 1 (sets Z when CX = 0)
    JNZ ADD_LOOP            ; repeat until CX = 0

    MOV RESULT, AX          ; RESULT = 35

    MOV AH, 4CH
    INT 21H                 ; return to DOS
MAIN ENDP
END MAIN

; Program 3 in 8086 assembly -- for EMU8086 (same algorithm as program3.asm)
; Task: count elements equal to 25 in the array
;   144, 157, 25, 5, 301, 60, 25, 7   (two elements are 25)
; Answer: COUNT = 2.
; Run in EMU8086: assemble, emulate, then check COUNT (or AX) = 2.
; The array is a word array (DW), so SI advances by 2 bytes per element --
; the 8086 equivalent of the custom processor's LDX with a pointer that
; advances by 1 word. 301 needs a full 16-bit word here too: it cannot
; fit in a byte, which is the same point as in the custom design (LDI
; can only load 0-255, so 301 must come from DATA).

.MODEL SMALL
.STACK 100H
.DATA
    ARR   DW 144, 157, 25, 5, 301, 60, 25, 7
    COUNT DW ?              ; answer goes here: 2
.CODE
MAIN PROC
    MOV AX, @DATA
    MOV DS, AX

    MOV SI, OFFSET ARR      ; SI = pointer to first element
    MOV CX, 8               ; CX = 8 elements
    MOV AX, 0               ; AX = count of 25s = 0
    MOV BX, 25              ; BX = 25, the value to count
CHECK:
    MOV DX, [SI]            ; DX = current element
    CMP DX, BX              ; compare element with 25
    JNE NEXT                ; if not 25, skip the count
    INC AX                  ; count = count + 1
NEXT:
    ADD SI, 2               ; pointer = pointer + 1 element (2 bytes)
    DEC CX                  ; elements left = elements left - 1
    JNZ CHECK               ; repeat until all 8 checked

    MOV COUNT, AX           ; COUNT = 2

    MOV AH, 4CH
    INT 21H                 ; return to DOS
MAIN ENDP
END MAIN

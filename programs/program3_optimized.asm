; Program 3 -- OPTIMIZED version (uses the self-designed INC)
; Same task as program3.asm: count elements equal to 25 in the array
; at 128 and store the count at 251. Same answer: 2.
;
; Two changes, both counted by the simulator:
;   1. INC replaces every ADD that added the constant 1: the running
;      count (INC R2) and the array pointer (INC R1). The register R4
;      that held the constant 1 is no longer needed at all, so the
;      LDI R4, 1 setup instruction disappears too.
;   2. The separate index counter is removed. Instead of counting i
;      from 0 to 8 and comparing it with 8, the loop compares the
;      pointer itself with the end address 136 (128 + 8). That removes
;      the index increment (one instruction per pass, 8 in total);
;      the CMP is still there, now comparing pointer with 136.
;      Together with the two setup instructions saved in (1), the
;      total saving is 10 instructions and 10 cycles.
; Original: 66 instructions, 97 cycles. Optimized: 56 instructions,
; 87 cycles (measured by the simulator; see the run output).
DATA 128: 144, 157, 25, 5, 301, 60, 25, 7

LDI R1, 128               ; R1 = array pointer = 128
LDI R2, 0                 ; R2 = count of 25s = 0
LDI R5, 136               ; R5 = end address = 128 + 8
LDI R6, 25                ; R6 = 25, the value to count
LOOP: LDX R7, R1          ; R7 = memory[pointer]
      CMP R7, R6          ; compare element with 25
      JNZ SKIP            ; if not 25, skip the count
      INC R2              ; count = count + 1
SKIP: INC R1              ; pointer = pointer + 1
      CMP R1, R5          ; compare pointer with 136
      JNZ LOOP            ; repeat until pointer = 136
ST  R2, 251               ; memory[251] = 2
HLT                       ; stop

; Program 3 -- count of elements equal to 25 (original version)
; Array at address 128: a, b, 25, N, a+b, 60, 25, 7
;   = 144, 157, 25, 5, 301, 60, 25, 7  (two elements are 25)
; Store the count (2) at address 251.
; Original version: no INC and no SWAP. The pointer, the index and the
; running count are all advanced with ADD against R4, which holds 1.
; LDX is used because the pointer is in a register, not a fixed address.
DATA 128: 144, 157, 25, 5, 301, 60, 25, 7

LDI R1, 128               ; R1 = array pointer = 128
LDI R2, 0                 ; R2 = count of 25s = 0
LDI R3, 0                 ; R3 = index i = 0
LDI R4, 1                 ; R4 = 1, the increment
LDI R5, 8                 ; R5 = 8, the number of elements
LDI R6, 25                ; R6 = 25, the value to count
LOOP: LDX R7, R1          ; R7 = memory[pointer]
      CMP R7, R6          ; compare element with 25
      JNZ SKIP            ; if not 25, skip the count
      ADD R2, R4          ; count = count + 1
SKIP: ADD R1, R4          ; pointer = pointer + 1
      ADD R3, R4          ; i = i + 1
      CMP R3, R5          ; compare i with 8
      JNZ LOOP            ; repeat until i = 8
ST  R2, 251               ; memory[251] = 2
HLT                       ; stop

; Program 1 -- a + b and a - b
; DATA 128: a = 144, b = 157. Store a + b at 200 and a - b at 201.
; ADD and SUB overwrite their
; destination, so a is copied into the working register R3 before each
; operation and R1 (= a) and R2 (= b) stay untouched.
DATA 128: 144, 157

LD  R1, 128               ; R1 = a = 144
LD  R2, 129               ; R2 = b = 157
MOV R3, R1                ; copy a into R3, keeping R1 unchanged
ADD R3, R2                ; R3 = 144 + 157 = 301
ST  R3, 200               ; memory[200] = 301
MOV R3, R1                ; copy a into R3 again
SUB R3, R2                ; R3 = 144 - 157 = -13 (FFF3)
ST  R3, 201               ; memory[201] = -13
HLT                       ; stop

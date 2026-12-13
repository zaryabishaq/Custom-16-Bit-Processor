; Program 2 -- N x 7 by repeated addition (N = 5)
; Add 7 to the running sum once per pass, five passes in total.
; Store the answer (5 x 7 = 35) at address 250.
; Original version: no INC and no SWAP, so the counter is advanced with
; ADD R3, R4, where R4 holds the constant 1.
LDI R1, 0                 ; R1 = sum = 0
LDI R2, 7                 ; R2 = 7, added once per pass
LDI R3, 0                 ; R3 = loop counter = 0
LDI R4, 1                 ; R4 = 1, the counter increment
LDI R5, 5                 ; R5 = N = 5, the number of passes
LOOP: ADD R1, R2          ; sum = sum + 7
      ADD R3, R4          ; counter = counter + 1
      CMP R3, R5          ; compare counter with N
      JNZ LOOP            ; repeat until counter = 5
ST  R1, 250               ; memory[250] = 35
HLT                       ; stop

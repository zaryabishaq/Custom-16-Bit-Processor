; Extra-instruction demo -- SWAP 
; Load 10 into R1 and 20 into R2, swap them, then store both so the
; exchange can be seen in memory: memory[200] = 20, memory[201] = 10.
; Without SWAP this exchange would need three MOVs and a spare register.
LDI R1, 10                ; R1 = 10
LDI R2, 20                ; R2 = 20
SWAP R1, R2               ; R1 = 20, R2 = 10
ST  R1, 200               ; memory[200] = 20
ST  R2, 201               ; memory[201] = 10
HLT                       ; stop

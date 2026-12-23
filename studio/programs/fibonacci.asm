; Fibonacci numbers up to 233, the largest that fits in 8 bits.
; Produces the same bytes as fibonacci.mem.
        LDI 1
        STA y
        LDI 0
loop:   STA x
        OUT             ; show x
        LDA y
        ADD x
        STA y           ; y = y + x
        OUT             ; show y
        LDA x
        ADD y           ; A = x + y
        JC  done        ; stop when it no longer fits
        JMP loop
done:   HLT
y:      .byte 0
x:      .byte 0

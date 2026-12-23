; Counts down from 5 to 0, then halts.
        LDA count
loop:   OUT
        SUB one
        JZ  done
        JMP loop
done:   OUT
        HLT
        .org 14
one:    .byte 1
count:  .byte 5

.section .text.start,"ax",@progbits
.globl _start
_start:
    lui sp, 0x10
    addi sp, sp, -16
    call workload
    lui t0, 0x7
    sw a0, 0(t0)
    ebreak

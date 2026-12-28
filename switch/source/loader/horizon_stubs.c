/*
 * Stub table for functions no library provides. Entry i is "movz x16, #i; b common", so the
 * entries live in the .nro text and need no code generation at run time. x16 (IP0) carries the
 * index because no argument register is used for it. The common path keeps every argument
 * register and returns 0 to the caller.
 */
#include <stdint.h>

#include "horizon_stubs.h"
#include "loader_unresolved.h"

#define STUB_STR_(x) #x
#define STUB_STR(x) STUB_STR_(x)

__asm__(
    ".section .text.iamfish_stubs,\"ax\",%progbits\n"
    ".balign 8\n"
    ".global iamfish_stub_table\n"
    "iamfish_stub_table:\n"
    ".set iamfish_stub_index, 0\n"
    ".rept " STUB_STR(IAMFISH_STUB_COUNT) "\n"
    "    movz x16, #iamfish_stub_index\n"
    "    b iamfish_stub_common\n"
    "    .set iamfish_stub_index, iamfish_stub_index + 1\n"
    ".endr\n"
    "iamfish_stub_common:\n"
    "    stp x29, x30, [sp, #-16]!\n"
    "    mov x29, sp\n"
    "    sub sp, sp, #192\n"
    "    stp x0, x1, [sp, #0]\n"
    "    stp x2, x3, [sp, #16]\n"
    "    stp x4, x5, [sp, #32]\n"
    "    stp x6, x7, [sp, #48]\n"
    "    stp q0, q1, [sp, #64]\n"
    "    stp q2, q3, [sp, #96]\n"
    "    stp q4, q5, [sp, #128]\n"
    "    stp q6, q7, [sp, #160]\n"
    "    mov x0, x16\n"
    "    bl iamfish_stub_hit\n"
    "    ldp x0, x1, [sp, #0]\n"
    "    ldp x2, x3, [sp, #16]\n"
    "    ldp x4, x5, [sp, #32]\n"
    "    ldp x6, x7, [sp, #48]\n"
    "    ldp q0, q1, [sp, #64]\n"
    "    ldp q2, q3, [sp, #96]\n"
    "    ldp q4, q5, [sp, #128]\n"
    "    ldp q6, q7, [sp, #160]\n"
    "    mov x0, #0\n"
    "    mov sp, x29\n"
    "    ldp x29, x30, [sp], #16\n"
    "    ret\n"
    ".previous\n");

void iamfish_stub_hit(uint64_t index) {
    loader_unresolved_hit(index);
}

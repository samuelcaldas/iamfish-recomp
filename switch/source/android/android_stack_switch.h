/* Runs a function on another stack and lets it hand control back before it ends (AArch64). */
#ifndef IAMFISH_ANDROID_STACK_SWITCH_H
#define IAMFISH_ANDROID_STACK_SWITCH_H

/* Saves the caller's callee-saved registers and stack pointer in *save, then continues at `load`. */
void android_stack_switch(void **save, void *load);

/* Builds the first `load` value for a stack that ends at `top` (16-byte aligned). `entry` must not return. */
void *android_stack_prepare(void *top, void (*entry)(void));

#endif /* IAMFISH_ANDROID_STACK_SWITCH_H */

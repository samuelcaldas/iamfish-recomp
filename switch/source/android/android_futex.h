#ifndef IAMFISH_ANDROID_FUTEX_H
#define IAMFISH_ANDROID_FUTEX_H

#include <stdint.h>

/* The two futex operations Unity uses. Return values and errno are those of the Linux call.
 * timeout is a relative bionic timespec, or NULL to wait for ever. */
long android_futex_wait(uint32_t *address, uint32_t expected, const void *timeout);
long android_futex_wake(uint32_t *address, uint32_t count);

#endif /* IAMFISH_ANDROID_FUTEX_H */

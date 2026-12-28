/* Stub functions for libc, libandroid and sensor names that Unity imports but Switch cannot
 * serve. ANDROID_STUB returns 0 (also NULL and "no events"); ANDROID_STUB_ERR returns -1 with
 * ENOSYS. Each call logs once. The list is android_stubs.def. */
#ifndef IAMFISH_ANDROID_STUBS_H
#define IAMFISH_ANDROID_STUBS_H

#define ANDROID_STUB(name) int android_stub_##name(void);
#define ANDROID_STUB_ERR(name) int android_stub_##name(void);
#include "android_stubs.def"
#undef ANDROID_STUB
#undef ANDROID_STUB_ERR

#endif /* IAMFISH_ANDROID_STUBS_H */

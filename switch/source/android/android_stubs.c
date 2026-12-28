/* Bodies of the stubs listed in android_stubs.def. */
#include <errno.h>

#include "android_log.h"
#include "android_pthread.h"
#include "android_stubs.h"

#define ANDROID_STUB(name) \
    int android_stub_##name(void) \
    { \
        android_log_once(#name, "stub: " #name " is not served on Switch, returns 0"); \
        return 0; \
    }

#define ANDROID_STUB_ERR(name) \
    int android_stub_##name(void) \
    { \
        android_log_once(#name, "stub: " #name " is not served on Switch, returns -1"); \
        *android_errno_slot() = ANDROID_ERR_NOSYS; \
        return -1; \
    }

#include "android_stubs.def"

#undef ANDROID_STUB
#undef ANDROID_STUB_ERR

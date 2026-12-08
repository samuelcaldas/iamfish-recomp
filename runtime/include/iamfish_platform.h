#ifndef IAMFISH_PLATFORM_H
#define IAMFISH_PLATFORM_H

#include <stdint.h>
#include <stddef.h>
#include <stdbool.h>

#if defined(__SWITCH__)
    #define IAMFISH_PLATFORM_SWITCH 1
    #define IAMFISH_PLATFORM_NAME "switch"
#elif defined(__ANDROID__)
    #define IAMFISH_PLATFORM_ANDROID 1
    #define IAMFISH_PLATFORM_NAME "android"
#elif defined(IAMFISH_DESKTOP_TEST)
    #define IAMFISH_PLATFORM_DESKTOP 1
    #define IAMFISH_PLATFORM_NAME "desktop"
#else
    #define IAMFISH_PLATFORM_DESKTOP 1
    #define IAMFISH_PLATFORM_NAME "desktop"
#endif

typedef uint64_t guest_addr_t;

#endif /* IAMFISH_PLATFORM_H */

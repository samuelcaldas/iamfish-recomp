/* Values verified against devkitA64 newlib and the Linux asm-generic errno.h (see docs). */
#include <stddef.h>

#include "android_errno.h"

typedef struct {
    int newlib;
    int linux_value;
} errno_pair;

static const errno_pair ERRNO_PAIRS[] = {
    {35, 42}, {36, 43}, {45, 35}, {46, 37}, {60, 60}, {74, 72}, {77, 74},
    {88, 38}, {90, 39}, {91, 36}, {92, 40}, {95, 95}, {96, 96}, {106, 97},
    {107, 91}, {108, 88}, {109, 92}, {112, 98}, {114, 101}, {115, 100},
    {116, 110}, {117, 112}, {118, 113}, {119, 115}, {120, 114}, {121, 89},
    {122, 90}, {123, 93}, {125, 99}, {126, 102}, {127, 106}, {128, 107},
    {129, 109}, {132, 122}, {133, 116}, {134, 95}, {138, 84}, {139, 75},
    {140, 125}, {141, 131}, {142, 130}, {113, 103},
};

#define ERRNO_PAIR_COUNT (sizeof ERRNO_PAIRS / sizeof ERRNO_PAIRS[0])

typedef struct {
    int bionic_flag;
    int newlib_flag;
} flag_pair;

/* Linux values on the left (asm-generic fcntl.h), newlib values on the right. The
 * O_SYNC bit is O_DSYNC; O_SYNC itself carries it, so one entry covers both. */
static const flag_pair FLAG_PAIRS[] = {
    {0x0040, 0x0200}, /* O_CREAT */
    {0x0200, 0x0400}, /* O_TRUNC */
    {0x0080, 0x0800}, /* O_EXCL */
    {0x0400, 0x0008}, /* O_APPEND */
    {0x0800, 0x4000}, /* O_NONBLOCK */
    {0x0100, 0x8000}, /* O_NOCTTY */
    {0x1000, 0x2000}, /* O_DSYNC and O_SYNC */
    {0x10000, 0x200000}, /* O_DIRECTORY */
    {0x20000, 0x100000}, /* O_NOFOLLOW */
    {0x80000, 0x40000}, /* O_CLOEXEC */
};

#define FLAG_PAIR_COUNT (sizeof FLAG_PAIRS / sizeof FLAG_PAIRS[0])

int android_errno_from_newlib(int newlib_errno)
{
    size_t index = 0;
    for (index = 0; index < ERRNO_PAIR_COUNT; index++) {
        if (ERRNO_PAIRS[index].newlib == newlib_errno) {
            return ERRNO_PAIRS[index].linux_value;
        }
    }
    return newlib_errno;
}

int android_open_flags_to_newlib(int bionic_flags)
{
    int result = bionic_flags & 3;
    size_t index = 0;
    for (index = 0; index < FLAG_PAIR_COUNT; index++) {
        if ((bionic_flags & FLAG_PAIRS[index].bionic_flag) == FLAG_PAIRS[index].bionic_flag) {
            result |= FLAG_PAIRS[index].newlib_flag;
        }
    }
    return result;
}

int android_open_flags_from_newlib(int newlib_flags)
{
    int result = newlib_flags & 3;
    size_t index = 0;
    for (index = 0; index < FLAG_PAIR_COUNT; index++) {
        if ((newlib_flags & FLAG_PAIRS[index].newlib_flag) == FLAG_PAIRS[index].newlib_flag) {
            result |= FLAG_PAIRS[index].bionic_flag;
        }
    }
    return result;
}

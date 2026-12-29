/* /dev/urandom, as a newlib device that reads from the system's random generator. C# needs it for GUIDs. */
#include <sys/iosupport.h>
#include <switch.h>

#include "android_random.h"

static int open_random(struct _reent *r, void *file, const char *path, int flags, int mode)
{
    (void)r; (void)file; (void)path; (void)flags; (void)mode;
    return 0;
}

static int close_random(struct _reent *r, void *file)
{
    (void)r; (void)file;
    return 0;
}

static ssize_t read_random(struct _reent *r, void *file, char *out, size_t size)
{
    (void)r; (void)file;
    randomGet(out, size);
    return (ssize_t)size;
}

void android_random_install(void)
{
    static const devoptab_t device = {
        .name = ANDROID_RANDOM_DEVICE, .open_r = open_random, .close_r = close_random, .read_r = read_random};
    if (FindDevice(ANDROID_RANDOM_DEVICE ":") < 0) {
        AddDevice(&device);
    }
}

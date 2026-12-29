#include "android_thread_cores.h"

#include <stddef.h>
#include <string.h>

#define CORE_BIT(CORE) (1u << (CORE))
#define ALL_CORES (CORE_BIT(ANDROID_CORE_MAIN) | CORE_BIT(ANDROID_CORE_DRAW) | CORE_BIT(ANDROID_CORE_REST))

/* Android cuts names to 15 characters, so only the start is compared. */
static const char DRAW_THREAD[] = "UnityGfx";
static const char JOB_THREAD[] = "Job.";

static int starts_with(const char *text, const char *start)
{
    return strncmp(text, start, strlen(start)) == 0;
}

android_core_choice android_cores_for_thread(const char *name)
{
    if (name != NULL && starts_with(name, DRAW_THREAD)) {
        return (android_core_choice){ANDROID_CORE_DRAW, CORE_BIT(ANDROID_CORE_DRAW)};
    }
    if (name != NULL && starts_with(name, JOB_THREAD)) {
        return (android_core_choice){ANDROID_CORE_REST, CORE_BIT(ANDROID_CORE_REST) | CORE_BIT(ANDROID_CORE_MAIN)};
    }
    return (android_core_choice){ANDROID_CORE_REST, ALL_CORES};
}

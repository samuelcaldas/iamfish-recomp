/* Which cores a thread may use, chosen from the name that Unity gives it. */
#ifndef IAMFISH_ANDROID_THREAD_CORES_H
#define IAMFISH_ANDROID_THREAD_CORES_H

#include <stdint.h>

/* Horizon starts the main thread on core 0. */
#define ANDROID_CORE_MAIN 0
#define ANDROID_CORE_DRAW 1
#define ANDROID_CORE_REST 2

typedef struct {
    int preferred;
    uint32_t mask;
} android_core_choice;

/* The drawing thread has a core of its own. Job threads use the others, and move to the main core when it is idle.
 * A thread without a name, or with another one, may run anywhere but starts on the last core. */
android_core_choice android_cores_for_thread(const char *name);

#endif /* IAMFISH_ANDROID_THREAD_CORES_H */

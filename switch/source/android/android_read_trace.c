#include "android_read_trace.h"

#include <fcntl.h>
#include <pthread.h>
#include <string.h>
#include <unistd.h>

#define ARGUMENT "-iamfish-read-trace"
#define RECORDS 256

/* A plain descriptor, and the last records are lost: a FILE would write them while the program ends, when the game's
 * thread can no longer use the card, and the program would crash. */
static int g_out = -1;
static pthread_mutex_t g_lock = PTHREAD_MUTEX_INITIALIZER;
static android_read_place g_places[RECORDS];
static int g_count = 0;

void android_read_trace_start(const char *arguments, const char *path)
{
    if (arguments != NULL && strstr(arguments, ARGUMENT) != NULL) {
        g_out = open(path, O_WRONLY | O_CREAT | O_TRUNC, 0644);
    }
}

void android_read_trace_add(const void *file, int64_t position, size_t size)
{
    if (g_out < 0) {
        return;
    }
    pthread_mutex_lock(&g_lock);
    g_places[g_count++] = (android_read_place){(uint64_t)(uintptr_t)file, position, size};
    if (g_count == RECORDS) {
        g_count = 0;
        if (write(g_out, g_places, sizeof g_places) < 0) {
            g_out = -1; /* the card is full: stop recording */
        }
    }
    pthread_mutex_unlock(&g_lock);
}

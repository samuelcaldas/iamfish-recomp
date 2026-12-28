#include <stdarg.h>
#include <stdio.h>

#include "iamfish_exports.h"
#include "loader_log.h"

#ifdef __SWITCH__
#include <switch.h>
static Mutex g_log_mutex;
static void log_lock(void) { mutexLock(&g_log_mutex); }
static void log_unlock(void) { mutexUnlock(&g_log_mutex); }
#else
#include <pthread.h>
static pthread_mutex_t g_log_mutex = PTHREAD_MUTEX_INITIALIZER;
static void log_lock(void) { pthread_mutex_lock(&g_log_mutex); }
static void log_unlock(void) { pthread_mutex_unlock(&g_log_mutex); }
#endif

static FILE *g_stream = NULL;
static int g_owns_stream = 0;

int loader_log_open(const char *path) {
    FILE *stream = fopen(path, "a");
    if (stream == NULL) {
        return 0;
    }
    loader_log_close();
    g_stream = stream;
    g_owns_stream = 1;
    return 1;
}

void loader_log_close(void) {
    if (g_owns_stream && g_stream != NULL) {
        fclose(g_stream);
    }
    g_stream = NULL;
    g_owns_stream = 0;
}

void iamfish_log(const char *format, ...) {
    va_list args;
    FILE *sink = g_stream != NULL ? g_stream : stderr;
    log_lock();
    fputs("[iamfish] ", sink);
    va_start(args, format);
    vfprintf(sink, format, args);
    va_end(args);
    fputc('\n', sink);
    fflush(sink);
    log_unlock();
}

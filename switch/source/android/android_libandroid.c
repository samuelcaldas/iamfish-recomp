/* The looper is a single-thread event queue with one source, the accelerometer. Without a sample, polling sleeps
 * for the timeout and reports a timeout. The native window comes from the game module. */
#include <stdint.h>

#include <switch.h>

#include "android_config.h"
#include "android_hooks.h"
#include "android_libandroid.h"
#include "android_sensors.h"

#define LOOPER_POLL_TIMEOUT (-3)
#define LOOPER_TOKEN ((void *)&looper_token)
#define NSEC_PER_MSEC 1000000LL
#define DEFAULT_WAIT_MS 1

static int looper_token;

static void wait_for(int timeout_ms)
{
    int wait_ms = timeout_ms > 0 ? timeout_ms : DEFAULT_WAIT_MS;
    svcSleepThread((s64)wait_ms * NSEC_PER_MSEC);
}

void *android_alooper_prepare(int options)
{
    (void)options;
    return LOOPER_TOKEN;
}

void *android_alooper_for_thread(void)
{
    return LOOPER_TOKEN;
}

int android_alooper_poll_all(int timeout_ms, int *out_fd, int *out_events, void **out_data)
{
    int ident = 0;
    int ready = android_sensor_poll(&ident, out_data);
    (void)out_fd;
    (void)out_events;
    if (ready != 0) {
        return ready == ANDROID_LOOPER_CALLBACK ? ready : ident;
    }
    wait_for(timeout_ms);
    return LOOPER_POLL_TIMEOUT;
}

void android_alooper_wake(void *looper)
{
    (void)looper;
}

void android_alooper_acquire(void *looper)
{
    (void)looper;
}

void android_alooper_release(void *looper)
{
    (void)looper;
}

void *android_native_window_from_surface(void *env, void *surface)
{
    (void)env;
    (void)surface;
    if (iamfish_native_window == NULL) {
        return NULL;
    }
    return iamfish_native_window();
}

int32_t android_native_window_width(void *window)
{
    (void)window;
    return android_display_side(0);
}

int32_t android_native_window_height(void *window)
{
    (void)window;
    return android_display_side(1);
}

int32_t android_native_window_set_geometry(void *window, int32_t width, int32_t height, int32_t format)
{
    (void)window;
    (void)width;
    (void)height;
    (void)format;
    return 0;
}

void android_native_window_acquire(void *window)
{
    (void)window;
}

void android_native_window_release(void *window)
{
    (void)window;
}

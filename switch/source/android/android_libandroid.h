/* libandroid entry points: ALooper, ANativeWindow (the sensor API is in android_sensors.h). */
#ifndef IAMFISH_ANDROID_LIBANDROID_H
#define IAMFISH_ANDROID_LIBANDROID_H

#include <stdint.h>

void *android_alooper_prepare(int options);
void *android_alooper_for_thread(void);
int android_alooper_poll_all(int timeout_ms, int *out_fd, int *out_events, void **out_data);
void android_alooper_wake(void *looper);
void android_alooper_acquire(void *looper);
void android_alooper_release(void *looper);

void *android_native_window_from_surface(void *env, void *surface);
int32_t android_native_window_width(void *window);
int32_t android_native_window_height(void *window);
int32_t android_native_window_set_geometry(void *window, int32_t width, int32_t height, int32_t format);
void android_native_window_acquire(void *window);
void android_native_window_release(void *window);

#endif /* IAMFISH_ANDROID_LIBANDROID_H */

/* The accelerometer of libandroid's sensor API, served from the console's six-axis sensor. */
#ifndef IAMFISH_ANDROID_SENSORS_H
#define IAMFISH_ANDROID_SENSORS_H

#include <stddef.h>
#include <stdint.h>

#define ANDROID_SENSOR_ACCELEROMETER 1

/* ASensorEvent of the NDK (android/sensor.h). */
typedef struct {
    int32_t version;
    int32_t sensor;
    int32_t type;
    int32_t reserved0;
    int64_t timestamp;
    float data[16];
    uint32_t flags;
    int32_t reserved1[3];
} android_sensor_event;

typedef int (*android_looper_callback)(int fd, int events, void *data);

void *android_sensor_manager(void);
const void *android_sensor_default(void *manager, int type);
int android_sensor_list(void *manager, const void *const **list);
void *android_sensor_create_queue(void *manager, void *looper, int ident, android_looper_callback callback, void *data);
int android_sensor_destroy_queue(void *manager, void *queue);
int android_sensor_enable(void *queue, const void *sensor);
int android_sensor_disable(void *queue, const void *sensor);
int android_sensor_set_rate(void *queue, const void *sensor, int32_t microseconds);
int android_sensor_has_events(void *queue);
ptrdiff_t android_sensor_get_events(void *queue, android_sensor_event *events, size_t count);
const char *android_sensor_name(const void *sensor);
const char *android_sensor_vendor(const void *sensor);
int android_sensor_type(const void *sensor);
float android_sensor_resolution(const void *sensor);
int android_sensor_min_delay(const void *sensor);

/* For the looper: calls the queue's function or gives its ident. Returns the poll result, or 0 when nothing is ready. */
#define ANDROID_LOOPER_CALLBACK (-2)
int android_sensor_poll(int *ready_ident, void **out_data);

#endif /* IAMFISH_ANDROID_SENSORS_H */

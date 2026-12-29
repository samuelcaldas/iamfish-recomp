/* One accelerometer, one sample every SAMPLE_NS. Unity makes one queue for each of its input systems. */
#include "android_sensors.h"

#include <string.h>
#include <time.h>

#include "../game/game_bridge.h"

#define SAMPLE_NS 16000000
#define SAMPLE_US (SAMPLE_NS / 1000)
#define NS_PER_SECOND 1000000000LL
#define MAX_QUEUES 4
#define GRAVITY 9.80665f
#define RESOLUTION 0.0024f
#define EVENT_INPUT 1
#define REFUSED (-1)

typedef struct {
    int used;
    int enabled;
    int ident;
    android_looper_callback callback;
    void *data;
    int64_t last_sample;
} sensor_queue;

static sensor_queue queues[MAX_QUEUES];
static const int accelerometer = ANDROID_SENSOR_ACCELEROMETER;
static const void *const sensors[] = {&accelerometer};
static int manager_identity;

static int64_t now_ns(void)
{
    struct timespec now;
    clock_gettime(CLOCK_MONOTONIC, &now);
    return (int64_t)now.tv_sec * NS_PER_SECOND + now.tv_nsec;
}

void *android_sensor_manager(void) { return &manager_identity; }

const void *android_sensor_default(void *manager, int type)
{
    (void)manager;
    return type == ANDROID_SENSOR_ACCELEROMETER ? sensors[0] : NULL;
}

int android_sensor_list(void *manager, const void *const **list)
{
    (void)manager;
    if (list != NULL) {
        *list = sensors;
    }
    return 1;
}

void *android_sensor_create_queue(void *manager, void *looper, int ident, android_looper_callback callback, void *data)
{
    int index = 0;
    (void)manager;
    (void)looper;
    for (index = 0; index < MAX_QUEUES; index++) {
        if (!queues[index].used) {
            queues[index] = (sensor_queue){1, 0, ident, callback, data, 0};
            return &queues[index];
        }
    }
    return NULL;
}

int android_sensor_destroy_queue(void *manager, void *queue)
{
    (void)manager;
    if (queue == NULL) {
        return REFUSED;
    }
    memset(queue, 0, sizeof(sensor_queue));
    return 0;
}

static int set_enabled(sensor_queue *queue, const void *sensor, int enabled)
{
    if (queue == NULL || sensor == NULL) {
        return REFUSED;
    }
    queue->enabled = enabled;
    return 0;
}

int android_sensor_enable(void *queue, const void *sensor) { return set_enabled(queue, sensor, 1); }
int android_sensor_disable(void *queue, const void *sensor) { return set_enabled(queue, sensor, 0); }

int android_sensor_set_rate(void *queue, const void *sensor, int32_t microseconds)
{
    (void)microseconds;
    return queue == NULL || sensor == NULL ? REFUSED : 0;
}

int android_sensor_has_events(void *queue)
{
    const sensor_queue *asked = queue;
    return asked != NULL && asked->enabled && now_ns() - asked->last_sample >= SAMPLE_NS;
}

/* The console gives the pull of gravity in g; Android the push against it in m/s2. Both use x to the right, y to the
 * top edge and z out of the screen, for a device whose natural position is landscape. */
ptrdiff_t android_sensor_get_events(void *queue, android_sensor_event *events, size_t count)
{
    sensor_queue *asked = queue;
    float pull[3] = {0.0f, 0.0f, 0.0f};
    int axis = 0;
    if (count == 0 || events == NULL || !android_sensor_has_events(queue) || iamfish_motion_read(pull) != 0) {
        return 0;
    }
    asked->last_sample = now_ns();
    memset(events, 0, sizeof *events);
    events->version = (int32_t)sizeof *events;
    events->type = ANDROID_SENSOR_ACCELEROMETER;
    events->timestamp = asked->last_sample;
    for (axis = 0; axis < 3; axis++) {
        events->data[axis] = -pull[axis] * GRAVITY;
    }
    return 1;
}

const char *android_sensor_name(const void *sensor) { (void)sensor; return "Accelerometer"; }
const char *android_sensor_vendor(const void *sensor) { (void)sensor; return "iamfish"; }
int android_sensor_type(const void *sensor) { return sensor != NULL ? ANDROID_SENSOR_ACCELEROMETER : 0; }
float android_sensor_resolution(const void *sensor) { (void)sensor; return RESOLUTION; }
int android_sensor_min_delay(const void *sensor) { (void)sensor; return SAMPLE_US; }

int android_sensor_poll(int *ready_ident, void **out_data)
{
    int index = 0;
    for (index = 0; index < MAX_QUEUES; index++) {
        sensor_queue *queue = &queues[index];
        if (!android_sensor_has_events(queue)) {
            continue;
        }
        if (queue->callback != NULL) {
            queue->callback(0, EVENT_INPUT, queue->data);
            return ANDROID_LOOPER_CALLBACK;
        }
        *ready_ident = queue->ident;
        if (out_data != NULL) {
            *out_data = queue->data;
        }
        return 1;
    }
    return 0;
}

/* Touch events, the accelerometer and the cores of threads, as Unity sees them. */
#include <stdio.h>
#include <string.h>

#include "android_jni.h"
#include "android_jni_calls.h"
#include "android_sensors.h"
#include "android_thread_cores.h"
#include "android_touch.h"

#define CHECK(CONDITION) check((CONDITION), #CONDITION, __LINE__)
#define MAX_SEEN 16

extern float host_pull[3];

typedef struct {
    int action, index, count, source, device;
    float x, y;
} seen_event;

static int failures = 0;
static seen_event seen[MAX_SEEN];
static int seen_count = 0;

static void check(int passed, const char *text, int line)
{
    if (!passed) {
        printf("line %d: %s\n", line, text);
        failures++;
    }
}

static jmethodID method(const char *name, const char *signature)
{
    return (jmethodID)android_jni_find_method(NULL, name, signature);
}

static int number(jobject event, const char *name)
{
    return android_jni_CallIntMethod(android_jni_env(), event, method(name, "()I"));
}

static void record(jobject event)
{
    JNIEnv *env = android_jni_env();
    seen_event *entry = &seen[seen_count++];
    entry->action = number(event, "getActionMasked");
    entry->index = number(event, "getActionIndex");
    entry->count = number(event, "getPointerCount");
    entry->source = number(event, "getSource");
    entry->device = number(event, "getDeviceId");
    entry->x = android_jni_CallFloatMethod(env, event, method("getX", "(I)F"), entry->index);
    entry->y = android_jni_CallFloatMethod(env, event, method("getAxisValue", "(II)F"), 1, entry->index);
}

static void step(const IamFishTouchState *before, const IamFishTouchState *after)
{
    seen_count = 0;
    android_touch_send_changes(before, after, 5, record);
}

static void test_touch(void)
{
    const IamFishTouchState none = {0};
    const IamFishTouchState one = {1, {{7, 100.0f, 200.0f}}};
    const IamFishTouchState two = {2, {{7, 110.0f, 200.0f}, {9, 900.0f, 300.0f}}};
    const IamFishTouchState second = {1, {{9, 900.0f, 300.0f}}};
    step(&none, &none);
    CHECK(seen_count == 0);
    step(&none, &one);
    CHECK(seen_count == 1 && seen[0].action == 0 && seen[0].count == 1 && seen[0].x == 100.0f && seen[0].y == 200.0f);
    CHECK(seen[0].source == 0x1002 && seen[0].device == 2);
    step(&one, &two);
    CHECK(seen_count == 2 && seen[0].action == 2 && seen[0].x == 110.0f);
    CHECK(seen[1].action == 5 && seen[1].index == 1 && seen[1].count == 2 && seen[1].x == 900.0f && seen[1].y == 300.0f);
    step(&two, &second);
    CHECK(seen_count == 1 && seen[0].action == 6 && seen[0].index == 0 && seen[0].count == 2);
    step(&second, &none);
    CHECK(seen_count == 1 && seen[0].action == 1 && seen[0].count == 1);
    step(&two, &none);
    CHECK(seen_count == 2 && seen[0].action == 6 && seen[1].action == 1);
}

static int callbacks = 0;
static int count_callback(int fd, int events, void *data) { (void)fd; (void)events; (void)data; return ++callbacks; }

static void test_accelerometer(void)
{
    void *manager = android_sensor_manager();
    const void *sensor = android_sensor_default(manager, ANDROID_SENSOR_ACCELEROMETER);
    void *queue = android_sensor_create_queue(manager, NULL, 3, NULL, NULL);
    void *second = android_sensor_create_queue(manager, NULL, 4, count_callback, NULL);
    android_sensor_event event;
    int ident = 0;
    CHECK(sizeof(android_sensor_event) == 104);
    CHECK(manager != NULL && sensor != NULL && android_sensor_default(manager, 4) == NULL);
    CHECK(android_sensor_poll(&ident, NULL) == 0);
    CHECK(android_sensor_enable(queue, sensor) == 0);
    CHECK(android_sensor_poll(&ident, NULL) == 1 && ident == 3);
    host_pull[2] = -1.0f; /* on a table, screen up */
    CHECK(android_sensor_get_events(queue, &event, 1) == 1);
    CHECK(event.type == 1 && event.data[2] > 9.8f && event.data[2] < 9.81f);
    CHECK(android_sensor_get_events(queue, &event, 1) == 0); /* Unity reads until nothing is left */
    CHECK(android_sensor_disable(queue, sensor) == 0);
    CHECK(android_sensor_enable(second, sensor) == 0);
    CHECK(android_sensor_poll(&ident, NULL) == ANDROID_LOOPER_CALLBACK && callbacks == 1);
    CHECK(android_sensor_destroy_queue(manager, second) == 0);
}

static void test_cores(void)
{
    android_core_choice draw = android_cores_for_thread("UnityGfxDeviceW");
    android_core_choice job = android_cores_for_thread("Job.Worker 0");
    CHECK(draw.preferred == 1 && draw.mask == 2u);
    CHECK((job.mask & draw.mask) == 0 && job.preferred == 2);
    CHECK(android_cores_for_thread(NULL).mask == 7u && android_cores_for_thread("Other").preferred == 2);
}

int main(void)
{
    test_touch();
    test_accelerometer();
    test_cores();
    return failures != 0;
}

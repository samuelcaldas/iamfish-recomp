#include "android_touch.h"

#define ACTION_DOWN 0
#define ACTION_UP 1
#define ACTION_MOVE 2
#define ACTION_POINTER_DOWN 5
#define ACTION_POINTER_UP 6
#define ACTION_INDEX_SHIFT 8
#define ABSENT (-1)

static int index_of(const IamFishTouchState *state, int32_t id)
{
    int32_t index = 0;
    for (index = 0; index < state->count; index++) {
        if (state->points[index].id == id) {
            return index;
        }
    }
    return ABSENT;
}

static void send(const IamFishTouchState *fingers, jint action, jlong time_ms, android_input_sink sink)
{
    android_input_event event = {.action = action, .time_ms = time_ms, .is_touch = 1, .touch = *fingers};
    android_input_send_motion(&event, sink);
}

static void remove_finger(IamFishTouchState *fingers, int index)
{
    for (fingers->count--; index < fingers->count; index++) {
        fingers->points[index] = fingers->points[index + 1];
    }
}

/* The event of a finger that leaves still lists it. */
static void send_lifted(IamFishTouchState *fingers, const IamFishTouchState *current, jlong time_ms,
                        android_input_sink sink)
{
    int index = 0;
    for (index = fingers->count - 1; index >= 0; index--) {
        if (index_of(current, fingers->points[index].id) == ABSENT) {
            send(fingers, fingers->count == 1 ? ACTION_UP : ACTION_POINTER_UP | index << ACTION_INDEX_SHIFT, time_ms, sink);
            remove_finger(fingers, index);
        }
    }
}

static void send_moved(IamFishTouchState *fingers, const IamFishTouchState *current, jlong time_ms,
                       android_input_sink sink)
{
    int moved = 0;
    int index = 0;
    for (index = 0; index < fingers->count; index++) {
        const IamFishTouchPoint *now = &current->points[index_of(current, fingers->points[index].id)];
        moved |= now->x != fingers->points[index].x || now->y != fingers->points[index].y;
        fingers->points[index] = *now;
    }
    if (moved) {
        send(fingers, ACTION_MOVE, time_ms, sink);
    }
}

static void send_landed(IamFishTouchState *fingers, const IamFishTouchState *current, jlong time_ms,
                        android_input_sink sink)
{
    int index = 0;
    for (index = 0; index < current->count; index++) {
        int landed = fingers->count;
        if (index_of(fingers, current->points[index].id) == ABSENT) {
            fingers->points[landed] = current->points[index];
            fingers->count++;
            send(fingers, landed == 0 ? ACTION_DOWN : ACTION_POINTER_DOWN | landed << ACTION_INDEX_SHIFT, time_ms, sink);
        }
    }
}

void android_touch_send_changes(const IamFishTouchState *previous, const IamFishTouchState *current, jlong time_ms,
                                android_input_sink sink)
{
    IamFishTouchState fingers = *previous;
    send_lifted(&fingers, current, time_ms, sink);
    send_moved(&fingers, current, time_ms, sink);
    send_landed(&fingers, current, time_ms, sink);
}

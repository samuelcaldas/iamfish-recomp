/* InputDevice, KeyEvent and MotionEvent for one game controller, and the events a pad change produces.
 * Constants are the Android SDK values. */
#include <string.h>

#include "android_input.h"
#include "android_java.h"

#define DEVICE_ID 1
#define TOUCH_DEVICE_ID 2
#define TOUCH_DEVICE_NAME "Touch screen"
/* Rewired picks the button map by this name. An Xbox 360 pad sends its Back button as the BACK key, which the game's
 * keyboard map also reads as pause and B. The map of this pad is the same, but takes Back from BUTTON_SELECT. */
#define DEVICE_NAME "Razer Serval"
#define DEVICE_VENDOR 0x1532
#define DEVICE_PRODUCT 0x0900
#define SOURCE_GAMEPAD 0x00000401
#define SOURCE_JOYSTICK 0x01000010
#define SOURCE_TOUCH_SCREEN 0x00001002
#define TOOL_TYPE_FINGER 1
#define ACTION_MASK 0xff
#define ACTION_INDEX_SHIFT 8
#define ACTION_DOWN 0
#define ACTION_UP 1
#define ACTION_MOVE 2
#define SLOT_UP 12
#define SLOT_DOWN 13
#define SLOT_LEFT 14
#define SLOT_RIGHT 15

enum {
    AXIS_X = 0, AXIS_Y = 1, AXIS_Z = 11, AXIS_RZ = 14, AXIS_HAT_X = 15, AXIS_HAT_Y = 16,
    AXIS_LTRIGGER = 17, AXIS_RTRIGGER = 18, AXIS_GAS = 22, AXIS_BRAKE = 23
};

static const android_input_event *event_of(jobject event)
{
    static const android_input_event empty;
    size_t size = 0;
    const android_input_event *data = android_jni_object_data(event, &size);
    return data != NULL && size == sizeof *data ? data : &empty;
}

static int is_key(jobject event)
{
    const char *name = android_jni_object_class(event);
    return name != NULL && strcmp(name, "android/view/KeyEvent") == 0;
}

static float hat(uint32_t keys, int positive, int negative)
{
    return (float)((keys >> positive) & 1u) - (float)((keys >> negative) & 1u);
}

static float axis_value(const IamFishAndroidPad *pad, jint axis)
{
    switch (axis) {
    case AXIS_X: return pad->axis_x;
    case AXIS_Y: return pad->axis_y;
    case AXIS_Z: return pad->axis_z;
    case AXIS_RZ: return pad->axis_rz;
    case AXIS_LTRIGGER: case AXIS_BRAKE: return pad->axis_ltrigger;
    case AXIS_RTRIGGER: case AXIS_GAS: return pad->axis_rtrigger;
    case AXIS_HAT_X: return hat(pad->pressed_keycodes_mask, SLOT_RIGHT, SLOT_LEFT);
    case AXIS_HAT_Y: return hat(pad->pressed_keycodes_mask, SLOT_DOWN, SLOT_UP);
    default: return 0.0f;
    }
}

/* What Unity needs to know of each axis. It ignores every axis that the controller does not list. */
static const jint AXES[] = {AXIS_X, AXIS_Y, AXIS_Z, AXIS_RZ, AXIS_HAT_X, AXIS_HAT_Y, AXIS_LTRIGGER, AXIS_RTRIGGER};

static void send_event(const char *class_name, const android_input_event *data, android_input_sink sink)
{
    jobject event = android_jni_new_object(class_name, NULL);
    if (event != NULL && android_jni_set_data(event, data, sizeof *data) == 0) {
        sink(event);
    }
    android_jni_release(event);
}

void android_input_send_motion(const android_input_event *data, android_input_sink sink)
{
    send_event("android/view/MotionEvent", data, sink);
}

static int axes_differ(const IamFishAndroidPad *left, const IamFishAndroidPad *right)
{
    size_t index = 0;
    for (index = 0; index < ANDROID_COUNT(AXES); index++) {
        if (axis_value(left, AXES[index]) != axis_value(right, AXES[index])) {
            return 1;
        }
    }
    return 0;
}

void android_input_send_changes(const IamFishAndroidPad *previous, const IamFishAndroidPad *current, jlong time_ms,
                                android_input_sink sink)
{
    uint32_t changed = previous->pressed_keycodes_mask ^ current->pressed_keycodes_mask;
    android_input_event event = {.action = ACTION_MOVE, .time_ms = time_ms, .pad = *current};
    int slot = 0;
    if (axes_differ(previous, current)) {
        send_event("android/view/MotionEvent", &event, sink);
    }
    for (slot = 0; slot < IAMFISH_ANDROID_KEY_SLOTS; slot++) {
        if ((changed >> slot) & 1u) {
            event.action = ((current->pressed_keycodes_mask >> slot) & 1u) ? ACTION_DOWN : ACTION_UP;
            event.keycode = IAMFISH_ANDROID_KEY_SLOTS_CODES[slot];
            send_event("android/view/KeyEvent", &event, sink);
        }
    }
}

JAVA_METHOD(get_device_ids)
{
    const jint ids[] = {DEVICE_ID};
    jobject array = android_jni_new_object("[I", NULL);
    JAVA_UNUSED();
    android_jni_set_data(array, ids, sizeof ids);
    return java_object(array);
}

/* The touch screen is not in the list of devices, where Rewired looks for controllers. */
static jobject device(int is_touch)
{
    return android_jni_new_object("android/view/InputDevice", is_touch ? TOUCH_DEVICE_NAME : DEVICE_NAME);
}

static int is_touch_device(jobject self)
{
    const char *name = android_jni_object_text(self);
    return name != NULL && strcmp(name, TOUCH_DEVICE_NAME) == 0;
}

static int is_touch(jobject self) { return event_of(self)->is_touch || is_touch_device(self); }

/* The finger that a method asks for by index. */
static const IamFishTouchPoint *finger(jobject self, jint index)
{
    static const IamFishTouchPoint none;
    const IamFishTouchState *touch = &event_of(self)->touch;
    return index >= 0 && index < touch->count ? &touch->points[index] : &none;
}

JAVA_METHOD(get_device) { (void)self; return java_object(device(args[0].i == TOUCH_DEVICE_ID)); }
JAVA_METHOD(get_event_device) { (void)args; return java_object(device(is_touch(self))); }
JAVA_METHOD(get_device_id) { (void)args; return java_int(is_touch(self) ? TOUCH_DEVICE_ID : DEVICE_ID); }
JAVA_METHOD(get_name) { (void)args; return java_object(java_string(android_jni_object_text(self))); }
JAVA_METHOD(get_descriptor) { JAVA_UNUSED(); return java_object(java_string("iamfish-pad-1")); }
JAVA_METHOD(get_vendor) { JAVA_UNUSED(); return java_int(DEVICE_VENDOR); }
JAVA_METHOD(get_product) { JAVA_UNUSED(); return java_int(DEVICE_PRODUCT); }

JAVA_METHOD(get_sources)
{
    (void)args;
    return java_int(is_touch_device(self) ? SOURCE_TOUCH_SCREEN : SOURCE_GAMEPAD | SOURCE_JOYSTICK);
}

JAVA_METHOD(get_source)
{
    (void)args;
    if (event_of(self)->is_touch) {
        return java_int(SOURCE_TOUCH_SCREEN);
    }
    return java_int(is_key(self) ? SOURCE_GAMEPAD : SOURCE_JOYSTICK);
}

JAVA_METHOD(get_action) { (void)args; return java_int(event_of(self)->action); }
JAVA_METHOD(get_action_masked) { (void)args; return java_int(event_of(self)->action & ACTION_MASK); }
JAVA_METHOD(get_action_index) { (void)args; return java_int(event_of(self)->action >> ACTION_INDEX_SHIFT); }
JAVA_METHOD(get_keycode) { (void)args; return java_int(event_of(self)->keycode); }
JAVA_METHOD(get_event_time) { (void)args; return java_long(event_of(self)->time_ms); }
JAVA_METHOD(get_x)
{
    return java_float(is_touch(self) ? finger(self, args[0].i)->x : event_of(self)->pad.axis_x);
}

JAVA_METHOD(get_y)
{
    return java_float(is_touch(self) ? finger(self, args[0].i)->y : event_of(self)->pad.axis_y);
}

static float event_axis(jobject self, jint axis, jint index)
{
    if (!is_touch(self)) {
        return axis_value(&event_of(self)->pad, axis);
    }
    if (axis == AXIS_X) {
        return finger(self, index)->x;
    }
    return axis == AXIS_Y ? finger(self, index)->y : 0.0f;
}

JAVA_METHOD(get_axis) { return java_float(event_axis(self, args[0].i, 0)); }
JAVA_METHOD(get_axis_of_finger) { return java_float(event_axis(self, args[0].i, args[1].i)); }
JAVA_METHOD(get_pointer_count) { (void)args; return java_int(is_touch(self) ? event_of(self)->touch.count : 1); }
JAVA_METHOD(get_pointer_id) { return java_int(finger(self, args[0].i)->id); }
JAVA_METHOD(get_tool_type) { (void)args; return java_int(is_touch(self) ? TOOL_TYPE_FINGER : 0); }
JAVA_METHOD(get_pressure) { (void)args; return java_float(is_touch(self) ? 1.0f : 0.0f); }
JAVA_METHOD(get_zero) { JAVA_UNUSED(); return java_int(0); }
JAVA_METHOD(get_zero_float) { JAVA_UNUSED(); return java_float(0.0f); }
JAVA_METHOD(get_false) { JAVA_UNUSED(); return java_bool(0); }
JAVA_METHOD(get_null) { JAVA_UNUSED(); return java_object(NULL); }
JAVA_METHOD(do_nothing) { JAVA_UNUSED(); return java_nothing(); }

static jobject motion_range(jint axis)
{
    jobject range = android_jni_new_object("android/view/InputDevice$MotionRange", NULL);
    android_jni_set_data(range, &axis, sizeof axis);
    return range;
}

static jint range_axis(jobject range)
{
    size_t size = 0;
    const jint *axis = android_jni_object_data(range, &size);
    return axis != NULL && size == sizeof *axis ? *axis : AXIS_X;
}

static int is_trigger(jint axis) { return axis == AXIS_LTRIGGER || axis == AXIS_RTRIGGER; }

JAVA_METHOD(get_motion_ranges)
{
    jobject list = android_jni_new_object_list("java/util/List", ANDROID_COUNT(AXES));
    size_t index = 0;
    JAVA_UNUSED();
    for (index = 0; index < ANDROID_COUNT(AXES); index++) {
        jobject range = motion_range(AXES[index]);
        android_jni_list_set(list, index, range);
        android_jni_release(range);
    }
    return java_object(list);
}

JAVA_METHOD(get_motion_range)
{
    size_t index = 0;
    (void)self;
    for (index = 0; index < ANDROID_COUNT(AXES); index++) {
        if (AXES[index] == args[0].i) {
            return java_object(motion_range(AXES[index]));
        }
    }
    return java_object(NULL);
}

JAVA_METHOD(get_range_axis) { (void)args; return java_int(range_axis(self)); }
JAVA_METHOD(get_range_min) { (void)args; return java_float(is_trigger(range_axis(self)) ? 0.0f : -1.0f); }
JAVA_METHOD(get_range_max) { JAVA_UNUSED(); return java_float(1.0f); }
JAVA_METHOD(get_range_size) { (void)args; return java_float(is_trigger(range_axis(self)) ? 1.0f : 2.0f); }

JAVA_METHOD(obtain_copy)
{
    jobject copy = android_jni_new_object("android/view/MotionEvent", NULL);
    (void)self;
    android_jni_set_data(copy, event_of(args[0].l), sizeof(android_input_event));
    return java_object(copy);
}

static const android_served_method METHODS[] = {
    {"getDeviceIds", "()[I", 1, get_device_ids},
    {"getInputDeviceIds", "()[I", 0, get_device_ids},
    {"getDevice", "(I)Landroid/view/InputDevice;", 1, get_device},
    {"getInputDevice", "(I)Landroid/view/InputDevice;", 0, get_device},
    {"getDevice", "()Landroid/view/InputDevice;", 0, get_event_device},
    {"getId", "()I", 0, get_device_id},
    {"getDeviceId", "()I", 0, get_device_id},
    {"getName", "()Ljava/lang/String;", 0, get_name},
    {"getDescriptor", "()Ljava/lang/String;", 0, get_descriptor},
    {"getVendorId", "()I", 0, get_vendor},
    {"getProductId", "()I", 0, get_product},
    {"getSources", "()I", 0, get_sources},
    {"getSource", "()I", 0, get_source},
    {"isVirtual", "()Z", 0, get_false},
    {"getMotionRange", "(I)Landroid/view/InputDevice$MotionRange;", 0, get_motion_range},
    {"getMotionRange", "(II)Landroid/view/InputDevice$MotionRange;", 0, get_motion_range},
    {"getMotionRanges", "()Ljava/util/List;", 0, get_motion_ranges},
    {"getAxis", "()I", 0, get_range_axis},
    {"getMin", "()F", 0, get_range_min},
    {"getMax", "()F", 0, get_range_max},
    {"getRange", "()F", 0, get_range_size},
    {"getFlat", "()F", 0, get_zero_float},
    {"getFuzz", "()F", 0, get_zero_float},
    {"getKeyCharacterMap", "()Landroid/view/KeyCharacterMap;", 0, get_null},
    {"registerInputDeviceListener",
     "(Landroid/hardware/input/InputManager$InputDeviceListener;Landroid/os/Handler;)V", 0, do_nothing},
    {"getAction", "()I", 0, get_action},
    {"getActionMasked", "()I", 0, get_action_masked},
    {"getActionIndex", "()I", 0, get_action_index},
    {"getKeyCode", "()I", 0, get_keycode},
    {"getMetaState", "()I", 0, get_zero},
    {"getRepeatCount", "()I", 0, get_zero},
    {"getUnicodeChar", "()I", 0, get_zero},
    {"getButtonState", "()I", 0, get_zero},
    {"getFlags", "()I", 0, get_zero},
    {"getCharacters", "()Ljava/lang/String;", 0, get_null},
    {"getEventTime", "()J", 0, get_event_time},
    {"getAxisValue", "(I)F", 0, get_axis},
    {"getAxisValue", "(II)F", 0, get_axis_of_finger},
    {"getHistorySize", "()I", 0, get_zero},
    {"getPointerCount", "()I", 0, get_pointer_count},
    {"getPointerId", "(I)I", 0, get_pointer_id},
    {"getToolType", "(I)I", 0, get_tool_type},
    {"getX", "(I)F", 0, get_x},
    {"getY", "(I)F", 0, get_y},
    {"getPressure", "(I)F", 0, get_pressure},
    {"obtain", "(Landroid/view/MotionEvent;)Landroid/view/MotionEvent;", 1, obtain_copy},
    {"recycle", "()V", 0, do_nothing},
};

const android_java_domain ANDROID_JAVA_INPUT = {METHODS, ANDROID_COUNT(METHODS), NULL, 0, NULL};

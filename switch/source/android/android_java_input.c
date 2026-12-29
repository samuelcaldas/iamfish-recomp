/* InputDevice, KeyEvent and MotionEvent for one game controller, and the events a pad change produces.
 * Constants are the Android SDK values. */
#include <string.h>

#include "android_input.h"
#include "android_java.h"

#define DEVICE_ID 1
#define DEVICE_NAME "Microsoft X-Box 360 pad" /* a name Rewired maps by position */
#define DEVICE_VENDOR 0x045e
#define DEVICE_PRODUCT 0x028e
#define SOURCE_GAMEPAD 0x00000401
#define SOURCE_JOYSTICK 0x01000010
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

static void send_event(const char *class_name, const android_input_event *data, android_input_sink sink)
{
    jobject event = android_jni_new_object(class_name, NULL);
    if (event != NULL && android_jni_set_data(event, data, sizeof *data) == 0) {
        sink(event);
    }
    android_jni_release(event);
}

static int axes_differ(const IamFishAndroidPad *left, const IamFishAndroidPad *right)
{
    static const jint AXES[] = {AXIS_X, AXIS_Y, AXIS_Z, AXIS_RZ, AXIS_LTRIGGER, AXIS_RTRIGGER, AXIS_HAT_X, AXIS_HAT_Y};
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
    android_input_event event = {ACTION_MOVE, 0, time_ms, *current};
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

static jobject controller(void) { return android_jni_new_object("android/view/InputDevice", DEVICE_NAME); }

JAVA_METHOD(get_device) { JAVA_UNUSED(); return java_object(controller()); }
JAVA_METHOD(get_device_id) { JAVA_UNUSED(); return java_int(DEVICE_ID); }
JAVA_METHOD(get_name) { (void)args; return java_object(java_string(android_jni_object_text(self))); }
JAVA_METHOD(get_descriptor) { JAVA_UNUSED(); return java_object(java_string("iamfish-pad-1")); }
JAVA_METHOD(get_vendor) { JAVA_UNUSED(); return java_int(DEVICE_VENDOR); }
JAVA_METHOD(get_product) { JAVA_UNUSED(); return java_int(DEVICE_PRODUCT); }
JAVA_METHOD(get_sources) { JAVA_UNUSED(); return java_int(SOURCE_GAMEPAD | SOURCE_JOYSTICK); }
JAVA_METHOD(get_source) { (void)args; return java_int(is_key(self) ? SOURCE_GAMEPAD : SOURCE_JOYSTICK); }
JAVA_METHOD(get_action) { (void)args; return java_int(event_of(self)->action); }
JAVA_METHOD(get_keycode) { (void)args; return java_int(event_of(self)->keycode); }
JAVA_METHOD(get_event_time) { (void)args; return java_long(event_of(self)->time_ms); }
JAVA_METHOD(get_axis) { return java_float(axis_value(&event_of(self)->pad, args[0].i)); }
JAVA_METHOD(get_x) { (void)args; return java_float(event_of(self)->pad.axis_x); }
JAVA_METHOD(get_y) { (void)args; return java_float(event_of(self)->pad.axis_y); }
JAVA_METHOD(get_one) { JAVA_UNUSED(); return java_int(1); }
JAVA_METHOD(get_zero) { JAVA_UNUSED(); return java_int(0); }
JAVA_METHOD(get_zero_float) { JAVA_UNUSED(); return java_float(0.0f); }
JAVA_METHOD(get_false) { JAVA_UNUSED(); return java_bool(0); }
JAVA_METHOD(get_null) { JAVA_UNUSED(); return java_object(NULL); }
JAVA_METHOD(do_nothing) { JAVA_UNUSED(); return java_nothing(); }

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
    {"getDevice", "()Landroid/view/InputDevice;", 0, get_device},
    {"getId", "()I", 0, get_device_id},
    {"getDeviceId", "()I", 0, get_device_id},
    {"getName", "()Ljava/lang/String;", 0, get_name},
    {"getDescriptor", "()Ljava/lang/String;", 0, get_descriptor},
    {"getVendorId", "()I", 0, get_vendor},
    {"getProductId", "()I", 0, get_product},
    {"getSources", "()I", 0, get_sources},
    {"getSource", "()I", 0, get_source},
    {"isVirtual", "()Z", 0, get_false},
    {"getMotionRange", "(I)Landroid/view/InputDevice$MotionRange;", 0, get_null},
    {"getKeyCharacterMap", "()Landroid/view/KeyCharacterMap;", 0, get_null},
    {"registerInputDeviceListener",
     "(Landroid/hardware/input/InputManager$InputDeviceListener;Landroid/os/Handler;)V", 0, do_nothing},
    {"getAction", "()I", 0, get_action},
    {"getActionMasked", "()I", 0, get_action},
    {"getActionIndex", "()I", 0, get_zero},
    {"getKeyCode", "()I", 0, get_keycode},
    {"getMetaState", "()I", 0, get_zero},
    {"getRepeatCount", "()I", 0, get_zero},
    {"getUnicodeChar", "()I", 0, get_zero},
    {"getButtonState", "()I", 0, get_zero},
    {"getFlags", "()I", 0, get_zero},
    {"getCharacters", "()Ljava/lang/String;", 0, get_null},
    {"getEventTime", "()J", 0, get_event_time},
    {"getAxisValue", "(I)F", 0, get_axis},
    {"getAxisValue", "(II)F", 0, get_axis},
    {"getHistorySize", "()I", 0, get_zero},
    {"getPointerCount", "()I", 0, get_one},
    {"getPointerId", "(I)I", 0, get_zero},
    {"getToolType", "(I)I", 0, get_zero},
    {"getX", "(I)F", 0, get_x},
    {"getY", "(I)F", 0, get_y},
    {"getPressure", "(I)F", 0, get_zero_float},
    {"obtain", "(Landroid/view/MotionEvent;)Landroid/view/MotionEvent;", 1, obtain_copy},
    {"recycle", "()V", 0, do_nothing},
};

const android_java_domain ANDROID_JAVA_INPUT = {METHODS, ANDROID_COUNT(METHODS), NULL, 0, NULL};

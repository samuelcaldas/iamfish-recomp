/* The console pad presented to Unity as an Android game controller. */
#ifndef IAMFISH_ANDROID_INPUT_H
#define IAMFISH_ANDROID_INPUT_H

#include "../game/game_pad_android.h"
#include "android_jni.h"

/* Payload of the KeyEvent and MotionEvent objects. */
typedef struct {
    jint action;
    jint keycode;
    jlong time_ms;
    IamFishAndroidPad pad;
    int is_touch; /* the event is of the touch screen, and pad is empty */
    IamFishTouchState touch;
} android_input_event;

typedef void (*android_input_sink)(jobject event);

/* Sends one KeyEvent per changed button and one MotionEvent when a stick, trigger or the cross moved. */
void android_input_send_changes(const IamFishAndroidPad *previous, const IamFishAndroidPad *current, jlong time_ms,
                                android_input_sink sink);

/* Sends one MotionEvent with this payload. */
void android_input_send_motion(const android_input_event *data, android_input_sink sink);

#endif /* IAMFISH_ANDROID_INPUT_H */

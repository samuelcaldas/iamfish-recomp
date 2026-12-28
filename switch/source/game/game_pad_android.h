/*
 * Converts the logical pad state into the Android gamepad vocabulary that libunity reads
 * (KeyEvent keycodes and MotionEvent axes), for the Android layer's input bridge.
 * The numbers are the Android SDK values (KeyEvent.KEYCODE_*, MotionEvent.AXIS_*); they are
 * not checked against an NDK header on this host.
 */
#ifndef IAMFISH_GAME_PAD_ANDROID_H
#define IAMFISH_GAME_PAD_ANDROID_H

#include "game_bridge.h"

typedef struct {
    uint32_t pressed_keycodes_mask; /* bit i set means ANDROID_KEY_SLOTS[i] is down */
    float axis_x;
    float axis_y;
    float axis_z;
    float axis_rz;
    float axis_ltrigger;
    float axis_rtrigger;
} IamFishAndroidPad;

#define IAMFISH_ANDROID_KEY_SLOTS 16

/* The keycode for each bit of pressed_keycodes_mask, in order. */
extern const int32_t IAMFISH_ANDROID_KEY_SLOTS_CODES[IAMFISH_ANDROID_KEY_SLOTS];

void game_pad_android_convert(const IamFishPadState *state, IamFishAndroidPad *out);

#endif /* IAMFISH_GAME_PAD_ANDROID_H */

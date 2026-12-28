/* Pure conversion from the logical pad to Android keycodes and axes. */
#include "game_pad_android.h"

/* KeyEvent keycodes. Face buttons follow position: Switch B is the south button, which Android calls A. */
enum {
    KEYCODE_DPAD_UP = 19,
    KEYCODE_DPAD_DOWN = 20,
    KEYCODE_DPAD_LEFT = 21,
    KEYCODE_DPAD_RIGHT = 22,
    KEYCODE_BUTTON_A = 96,
    KEYCODE_BUTTON_B = 97,
    KEYCODE_BUTTON_X = 99,
    KEYCODE_BUTTON_Y = 100,
    KEYCODE_BUTTON_L1 = 102,
    KEYCODE_BUTTON_R1 = 103,
    KEYCODE_BUTTON_L2 = 104,
    KEYCODE_BUTTON_R2 = 105,
    KEYCODE_BUTTON_THUMBL = 106,
    KEYCODE_BUTTON_THUMBR = 107,
    KEYCODE_BUTTON_START = 108,
    KEYCODE_BUTTON_SELECT = 109
};

const int32_t IAMFISH_ANDROID_KEY_SLOTS_CODES[IAMFISH_ANDROID_KEY_SLOTS] = {
    KEYCODE_BUTTON_A, KEYCODE_BUTTON_B, KEYCODE_BUTTON_X, KEYCODE_BUTTON_Y,
    KEYCODE_BUTTON_L1, KEYCODE_BUTTON_R1, KEYCODE_BUTTON_L2, KEYCODE_BUTTON_R2,
    KEYCODE_BUTTON_THUMBL, KEYCODE_BUTTON_THUMBR, KEYCODE_BUTTON_START, KEYCODE_BUTTON_SELECT,
    KEYCODE_DPAD_UP, KEYCODE_DPAD_DOWN, KEYCODE_DPAD_LEFT, KEYCODE_DPAD_RIGHT
};

/* Slot order matches IAMFISH_ANDROID_KEY_SLOTS_CODES. */
static const struct {
    uint32_t logical;
    int slot;
} KEY_TABLE[] = {
    { IAMFISH_PAD_B, 0 }, /* south, Android A */
    { IAMFISH_PAD_A, 1 }, /* east, Android B */
    { IAMFISH_PAD_X, 2 },
    { IAMFISH_PAD_Y, 3 },
    { IAMFISH_PAD_L, 4 },
    { IAMFISH_PAD_R, 5 },
    { IAMFISH_PAD_ZL, 6 },
    { IAMFISH_PAD_ZR, 7 },
    { IAMFISH_PAD_STICK_L, 8 },
    { IAMFISH_PAD_STICK_R, 9 },
    { IAMFISH_PAD_PLUS, 10 },
    { IAMFISH_PAD_MINUS, 11 },
    { IAMFISH_PAD_UP, 12 },
    { IAMFISH_PAD_DOWN, 13 },
    { IAMFISH_PAD_LEFT, 14 },
    { IAMFISH_PAD_RIGHT, 15 }
};

static uint32_t keys_mask(uint32_t buttons) {
    uint32_t mask = 0;
    for (unsigned i = 0; i < sizeof(KEY_TABLE) / sizeof(KEY_TABLE[0]); i++) {
        if (buttons & KEY_TABLE[i].logical) {
            mask |= 1u << KEY_TABLE[i].slot;
        }
    }
    return mask;
}

static float normalize_axis(int32_t value) {
    if (value > 32767) {
        value = 32767;
    }
    if (value < -32767) {
        value = -32767;
    }
    return (float)value / 32767.0f;
}

static float trigger_value(const IamFishPadState *state, uint32_t bit) {
    return (state->connected && (state->buttons & bit)) ? 1.0f : 0.0f;
}

void game_pad_android_convert(const IamFishPadState *state, IamFishAndroidPad *out) {
    out->pressed_keycodes_mask = state->connected ? keys_mask(state->buttons) : 0;
    out->axis_x = state->connected ? normalize_axis(state->left_x) : 0.0f;
    /* Android reports down as positive on AXIS_Y; the ABI reports up as positive. */
    out->axis_y = state->connected ? -normalize_axis(state->left_y) : 0.0f;
    out->axis_z = state->connected ? normalize_axis(state->right_x) : 0.0f;
    out->axis_rz = state->connected ? -normalize_axis(state->right_y) : 0.0f;
    out->axis_ltrigger = trigger_value(state, IAMFISH_PAD_ZL);
    out->axis_rtrigger = trigger_value(state, IAMFISH_PAD_ZR);
}

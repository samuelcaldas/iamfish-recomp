/* Pure pad layout mapping. The sideways rotation direction is an assumption to verify on hardware. */
#include "game_pad_layout.h"

/* Directions in clockwise order from the top: 0 up, 1 right, 2 down, 3 left. */
enum { DIR_UP = 0, DIR_RIGHT = 1, DIR_DOWN = 2, DIR_LEFT = 3, DIR_COUNT = 4 };

static int quarter_turns(IamFishPadLayout layout) {
    if (layout == IAMFISH_PAD_LAYOUT_JOYCON_RIGHT_SIDEWAYS) {
        return 1;
    }
    if (layout == IAMFISH_PAD_LAYOUT_JOYCON_LEFT_SIDEWAYS) {
        return 3;
    }
    return 0;
}

static uint32_t physical_buttons(uint64_t raw) {
    uint32_t out = 0;
    out |= (raw & IAMFISH_RAW_L) ? IAMFISH_PAD_L : 0;
    out |= (raw & IAMFISH_RAW_R) ? IAMFISH_PAD_R : 0;
    out |= (raw & IAMFISH_RAW_ZL) ? IAMFISH_PAD_ZL : 0;
    out |= (raw & IAMFISH_RAW_ZR) ? IAMFISH_PAD_ZR : 0;
    out |= (raw & IAMFISH_RAW_PLUS) ? IAMFISH_PAD_PLUS : 0;
    out |= (raw & IAMFISH_RAW_MINUS) ? IAMFISH_PAD_MINUS : 0;
    out |= (raw & IAMFISH_RAW_STICK_L) ? IAMFISH_PAD_STICK_L : 0;
    out |= (raw & IAMFISH_RAW_STICK_R) ? IAMFISH_PAD_STICK_R : 0;
    out |= (raw & (IAMFISH_RAW_LEFT_SL | IAMFISH_RAW_RIGHT_SL)) ? IAMFISH_PAD_SL : 0;
    out |= (raw & (IAMFISH_RAW_LEFT_SR | IAMFISH_RAW_RIGHT_SR)) ? IAMFISH_PAD_SR : 0;
    return out;
}

/* Face buttons sit on the ring by direction: A right, B down, X up, Y left. */
static void face_ring(uint64_t raw, int held[DIR_COUNT]) {
    held[DIR_RIGHT] = (raw & IAMFISH_RAW_A) != 0;
    held[DIR_DOWN] = (raw & IAMFISH_RAW_B) != 0;
    held[DIR_UP] = (raw & IAMFISH_RAW_X) != 0;
    held[DIR_LEFT] = (raw & IAMFISH_RAW_Y) != 0;
}

static void dpad_ring(uint64_t raw, int held[DIR_COUNT]) {
    held[DIR_UP] = (raw & IAMFISH_RAW_UP) != 0;
    held[DIR_RIGHT] = (raw & IAMFISH_RAW_RIGHT) != 0;
    held[DIR_DOWN] = (raw & IAMFISH_RAW_DOWN) != 0;
    held[DIR_LEFT] = (raw & IAMFISH_RAW_LEFT) != 0;
}

static void rotate_ring(const int in[DIR_COUNT], int turns, int out[DIR_COUNT]) {
    for (int dir = 0; dir < DIR_COUNT; dir++) {
        out[(dir + turns) % DIR_COUNT] = in[dir];
    }
}

static uint32_t ring_buttons(const int face[DIR_COUNT], const int dpad[DIR_COUNT]) {
    uint32_t out = 0;
    out |= face[DIR_UP] ? IAMFISH_PAD_X : 0;
    out |= face[DIR_RIGHT] ? IAMFISH_PAD_A : 0;
    out |= face[DIR_DOWN] ? IAMFISH_PAD_B : 0;
    out |= face[DIR_LEFT] ? IAMFISH_PAD_Y : 0;
    out |= dpad[DIR_UP] ? IAMFISH_PAD_UP : 0;
    out |= dpad[DIR_RIGHT] ? IAMFISH_PAD_RIGHT : 0;
    out |= dpad[DIR_DOWN] ? IAMFISH_PAD_DOWN : 0;
    out |= dpad[DIR_LEFT] ? IAMFISH_PAD_LEFT : 0;
    return out;
}

uint32_t game_pad_layout_buttons(uint64_t raw, IamFishPadLayout layout) {
    int face[DIR_COUNT];
    int dpad[DIR_COUNT];
    int face_turned[DIR_COUNT];
    int dpad_turned[DIR_COUNT];
    int turns = quarter_turns(layout);

    face_ring(raw, face);
    dpad_ring(raw, dpad);
    rotate_ring(face, turns, face_turned);
    rotate_ring(dpad, turns, dpad_turned);
    return ring_buttons(face_turned, dpad_turned) | physical_buttons(raw);
}

static int32_t clamp_axis(int64_t value) {
    if (value > 32767) {
        return 32767;
    }
    if (value < -32767) {
        return -32767;
    }
    return (int32_t)value;
}

void game_pad_layout_stick(int32_t x, int32_t y, IamFishPadLayout layout, int32_t *out_x, int32_t *out_y) {
    int64_t cx = clamp_axis(x);
    int64_t cy = clamp_axis(y);
    switch (quarter_turns(layout)) {
    case 1:
        *out_x = clamp_axis(cy);
        *out_y = clamp_axis(-cx);
        return;
    case 3:
        *out_x = clamp_axis(-cy);
        *out_y = clamp_axis(cx);
        return;
    default:
        *out_x = clamp_axis(cx);
        *out_y = clamp_axis(cy);
        return;
    }
}

void game_pad_layout_apply(const IamFishPadRaw *raw, IamFishPadState *out) {
    IamFishPadLayout layout = (IamFishPadLayout)raw->layout;
    out->buttons = game_pad_layout_buttons(raw->buttons, layout);
    game_pad_layout_stick(raw->left_x, raw->left_y, layout, &out->left_x, &out->left_y);
    game_pad_layout_stick(raw->right_x, raw->right_y, layout, &out->right_x, &out->right_y);
    out->connected = raw->connected ? 1 : 0;
    out->layout = raw->layout;
    out->reserved[0] = 0;
    out->reserved[1] = 0;
}

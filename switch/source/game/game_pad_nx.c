/* Horizon glue for the pad ABI: reads HID npads with libnx and sends rumble through the vibration handles. */
#include <switch.h>
#include <string.h>
#include "game_bridge.h"
#include "game_pad_abi.h"
#include "game_pad_layout.h"

#define ALL_PLAYERS (((1ull << IAMFISH_PAD_MAX_PLAYERS) - 1) | (1ull << HidNpadIdType_Handheld))

static PadState g_pads[IAMFISH_PAD_MAX_PLAYERS];
static HidVibrationDeviceHandle g_vibration[IAMFISH_PAD_MAX_PLAYERS][2];
static int g_vibration_ready[IAMFISH_PAD_MAX_PLAYERS];

/* Maps a libnx style set to the layout used for the button rotation. Sideways is never chosen automatically. */
static IamFishPadLayout layout_for_style(u32 style) {
    if (style & HidNpadStyleTag_NpadFullKey) {
        return IAMFISH_PAD_LAYOUT_PRO;
    }
    if (style & (HidNpadStyleTag_NpadJoyDual | HidNpadStyleTag_NpadHandheld)) {
        return IAMFISH_PAD_LAYOUT_JOYCON_PAIR;
    }
    if (style & HidNpadStyleTag_NpadJoyLeft) {
        return IAMFISH_PAD_LAYOUT_JOYCON_LEFT_VERTICAL;
    }
    return IAMFISH_PAD_LAYOUT_JOYCON_RIGHT_VERTICAL;
}

/* libnx button bits share their positions with IAMFISH_RAW_*; these asserts keep that true. */
_Static_assert(HidNpadButton_A == IAMFISH_RAW_A, "raw A bit");
_Static_assert(HidNpadButton_B == IAMFISH_RAW_B, "raw B bit");
_Static_assert(HidNpadButton_X == IAMFISH_RAW_X, "raw X bit");
_Static_assert(HidNpadButton_Y == IAMFISH_RAW_Y, "raw Y bit");
_Static_assert(HidNpadButton_StickL == IAMFISH_RAW_STICK_L, "raw stick L bit");
_Static_assert(HidNpadButton_StickR == IAMFISH_RAW_STICK_R, "raw stick R bit");
_Static_assert(HidNpadButton_L == IAMFISH_RAW_L, "raw L bit");
_Static_assert(HidNpadButton_R == IAMFISH_RAW_R, "raw R bit");
_Static_assert(HidNpadButton_ZL == IAMFISH_RAW_ZL, "raw ZL bit");
_Static_assert(HidNpadButton_ZR == IAMFISH_RAW_ZR, "raw ZR bit");
_Static_assert(HidNpadButton_Plus == IAMFISH_RAW_PLUS, "raw Plus bit");
_Static_assert(HidNpadButton_Minus == IAMFISH_RAW_MINUS, "raw Minus bit");
_Static_assert(HidNpadButton_Left == IAMFISH_RAW_LEFT, "raw Left bit");
_Static_assert(HidNpadButton_Up == IAMFISH_RAW_UP, "raw Up bit");
_Static_assert(HidNpadButton_Right == IAMFISH_RAW_RIGHT, "raw Right bit");
_Static_assert(HidNpadButton_Down == IAMFISH_RAW_DOWN, "raw Down bit");
_Static_assert(HidNpadButton_LeftSL == IAMFISH_RAW_LEFT_SL, "raw left SL bit");
_Static_assert(HidNpadButton_LeftSR == IAMFISH_RAW_LEFT_SR, "raw left SR bit");
_Static_assert(HidNpadButton_RightSL == IAMFISH_RAW_RIGHT_SL, "raw right SL bit");
_Static_assert(HidNpadButton_RightSR == IAMFISH_RAW_RIGHT_SR, "raw right SR bit");

static int pad_source(int32_t player, IamFishPadRaw *out) {
    PadState *pad = &g_pads[player];
    HidAnalogStickState left;
    HidAnalogStickState right;
    padUpdate(pad);
    if (!padIsConnected(pad)) {
        memset(out, 0, sizeof(*out));
        return -1;
    }
    left = padGetStickPos(pad, 0);
    right = padGetStickPos(pad, 1);
    out->buttons = padGetButtons(pad);
    out->left_x = left.x;
    out->left_y = left.y;
    out->right_x = right.x;
    out->right_y = right.y;
    out->connected = 1;
    out->layout = (uint8_t)layout_for_style(padGetStyleSet(pad));
    return 0;
}

static int ensure_vibration(int32_t player) {
    if (g_vibration_ready[player]) {
        return 0;
    }
    if (R_FAILED(hidInitializeVibrationDevices(g_vibration[player], 2, (HidNpadIdType)player,
                                               HidNpadStyleTag_NpadJoyDual))) {
        return -1;
    }
    g_vibration_ready[player] = 1;
    return 0;
}

static int pad_rumble(int32_t player, float amp_low, float amp_high) {
    HidVibrationValue values[2];
    if (ensure_vibration(player) != 0) {
        return -1;
    }
    values[0] = (HidVibrationValue){ amp_low, 160.0f, amp_low, 160.0f };
    values[1] = (HidVibrationValue){ amp_high, 320.0f, amp_high, 320.0f };
    return R_SUCCEEDED(hidSendVibrationValues(g_vibration[player], values, 2)) ? 0 : -1;
}

void game_pad_nx_install(void) {
    padConfigureInput(IAMFISH_PAD_MAX_PLAYERS, HidNpadStyleSet_NpadStandard); /* without it no button is reported */
    for (int i = 0; i < IAMFISH_PAD_MAX_PLAYERS; i++) {
        /* The game has one player. Whoever holds a controller plays, whatever number the console gave it. */
        padInitializeWithMask(&g_pads[i], i == 0 ? ALL_PLAYERS : 0);
    }
    game_pad_abi_install(pad_source, pad_rumble);
}

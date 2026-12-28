/* Pad ABI: slot validation, layout application and rumble clamping. Pure, host-testable. */
#include "game_pad_abi.h"
#include "game_pad_layout.h"

static IamFishPadSource g_source = NULL;
static IamFishPadRumbleSink g_sink = NULL;

void game_pad_abi_install(IamFishPadSource source, IamFishPadRumbleSink sink) {
    g_source = source;
    g_sink = sink;
}

static int slot_is_valid(int32_t player) {
    return player >= 0 && player < IAMFISH_PAD_MAX_PLAYERS;
}

int iamfish_pad_read(int32_t player, IamFishPadState *out) {
    IamFishPadRaw raw;
    if (out == NULL || !slot_is_valid(player) || g_source == NULL) {
        return -1;
    }
    if (g_source(player, &raw) != 0) {
        return -1;
    }
    game_pad_layout_apply(&raw, out);
    return 0;
}

/* NaN fails both comparisons, so it clamps to 0. */
static float clamp_amplitude(float value) {
    if (!(value > 0.0f)) {
        return 0.0f;
    }
    return value > 1.0f ? 1.0f : value;
}

int iamfish_pad_rumble(int32_t player, float amp_low, float amp_high) {
    if (!slot_is_valid(player) || g_sink == NULL) {
        return -1;
    }
    return g_sink(player, clamp_amplitude(amp_low), clamp_amplitude(amp_high));
}

/* Pad ABI behind iamfish_pad_*: validates the player slot and delegates to the platform source. */
#ifndef IAMFISH_GAME_PAD_ABI_H
#define IAMFISH_GAME_PAD_ABI_H

#include "game_bridge.h"

/* Returns 0 and fills out when the slot has a controller, -1 otherwise. */
typedef int (*IamFishPadSource)(int32_t player, IamFishPadRaw *out);
typedef int (*IamFishPadRumbleSink)(int32_t player, float amp_low, float amp_high);

/* Installs the platform hooks. Passing NULL disables the pad ABI (every read returns -1). */
void game_pad_abi_install(IamFishPadSource source, IamFishPadRumbleSink sink);

#endif /* IAMFISH_GAME_PAD_ABI_H */

/* Pure pad layout mapping: raw platform buttons to logical buttons. No platform headers, host-testable. */
#ifndef IAMFISH_GAME_PAD_LAYOUT_H
#define IAMFISH_GAME_PAD_LAYOUT_H

#include "game_bridge.h"

/* Raw bits use the libnx HidNpadButton positions, so the Switch glue can pass the value through. */
#define IAMFISH_RAW_A        (1ull << 0)
#define IAMFISH_RAW_B        (1ull << 1)
#define IAMFISH_RAW_X        (1ull << 2)
#define IAMFISH_RAW_Y        (1ull << 3)
#define IAMFISH_RAW_STICK_L  (1ull << 4)
#define IAMFISH_RAW_STICK_R  (1ull << 5)
#define IAMFISH_RAW_L        (1ull << 6)
#define IAMFISH_RAW_R        (1ull << 7)
#define IAMFISH_RAW_ZL       (1ull << 8)
#define IAMFISH_RAW_ZR       (1ull << 9)
#define IAMFISH_RAW_PLUS     (1ull << 10)
#define IAMFISH_RAW_MINUS    (1ull << 11)
#define IAMFISH_RAW_LEFT     (1ull << 12)
#define IAMFISH_RAW_UP       (1ull << 13)
#define IAMFISH_RAW_RIGHT    (1ull << 14)
#define IAMFISH_RAW_DOWN     (1ull << 15)
#define IAMFISH_RAW_LEFT_SL  (1ull << 24)
#define IAMFISH_RAW_LEFT_SR  (1ull << 25)
#define IAMFISH_RAW_RIGHT_SL (1ull << 26)
#define IAMFISH_RAW_RIGHT_SR (1ull << 27)

/* Applies the layout (rotation for sideways Joy-Cons) and returns logical IAMFISH_PAD_* bits. */
uint32_t game_pad_layout_buttons(uint64_t raw, IamFishPadLayout layout);

/* Rotates a stick vector by the layout's quarter turns. Output is clamped to the ABI range. */
void game_pad_layout_stick(int32_t x, int32_t y, IamFishPadLayout layout, int32_t *out_x, int32_t *out_y);

/* Builds the snapshot a caller sees from a raw sample. */
void game_pad_layout_apply(const IamFishPadRaw *raw, IamFishPadState *out);

#endif /* IAMFISH_GAME_PAD_LAYOUT_H */

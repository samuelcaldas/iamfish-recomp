/*
 * Game services: the C ABI that C# (scripts/switch_runtime) and the Android layer call.
 * Symbols are exported through iamfish_game_exports() and resolved by name by the loader.
 * The pad and save layouts are shared with scripts/switch_runtime/IamFishSwitchNative.cs.
 */
#ifndef IAMFISH_GAME_BRIDGE_H
#define IAMFISH_GAME_BRIDGE_H

#include <stddef.h>
#include <stdint.h>

/* Logical pad buttons, upright-equivalent names after the layout is applied. */
#define IAMFISH_PAD_A        (1u << 0)
#define IAMFISH_PAD_B        (1u << 1)
#define IAMFISH_PAD_X        (1u << 2)
#define IAMFISH_PAD_Y        (1u << 3)
#define IAMFISH_PAD_L        (1u << 4)
#define IAMFISH_PAD_R        (1u << 5)
#define IAMFISH_PAD_ZL       (1u << 6)
#define IAMFISH_PAD_ZR       (1u << 7)
#define IAMFISH_PAD_PLUS     (1u << 8)
#define IAMFISH_PAD_MINUS    (1u << 9)
#define IAMFISH_PAD_UP       (1u << 10)
#define IAMFISH_PAD_DOWN     (1u << 11)
#define IAMFISH_PAD_LEFT     (1u << 12)
#define IAMFISH_PAD_RIGHT    (1u << 13)
#define IAMFISH_PAD_STICK_L  (1u << 14)
#define IAMFISH_PAD_STICK_R  (1u << 15)
#define IAMFISH_PAD_SL       (1u << 16)
#define IAMFISH_PAD_SR       (1u << 17)

/* How the physical controller is held. Sideways Joy-Cons rotate the buttons and sticks. */
typedef enum {
    IAMFISH_PAD_LAYOUT_PRO = 0,
    IAMFISH_PAD_LAYOUT_JOYCON_PAIR = 1,
    IAMFISH_PAD_LAYOUT_JOYCON_LEFT_VERTICAL = 2,
    IAMFISH_PAD_LAYOUT_JOYCON_RIGHT_VERTICAL = 3,
    IAMFISH_PAD_LAYOUT_JOYCON_LEFT_SIDEWAYS = 4,
    IAMFISH_PAD_LAYOUT_JOYCON_RIGHT_SIDEWAYS = 5
} IamFishPadLayout;

/* One fixed-layout snapshot per poll. Sticks run from -32767 to 32767, Y positive is up. */
typedef struct {
    uint32_t buttons;
    int32_t left_x;
    int32_t left_y;
    int32_t right_x;
    int32_t right_y;
    uint8_t connected;
    uint8_t layout;
    uint8_t reserved[2];
} IamFishPadState;

/* Raw buttons as reported by the platform, before the layout is applied (RAW_* bit values match libnx). */
typedef struct {
    uint64_t buttons;
    int32_t left_x;
    int32_t left_y;
    int32_t right_x;
    int32_t right_y;
    uint8_t connected;
    uint8_t layout;
} IamFishPadRaw;

/* Maximum number of players the pad ABI reports. */
#define IAMFISH_PAD_MAX_PLAYERS 8

/* Pad ABI. Return 0 on success, -1 when the player slot is not connected or out of range. */
int iamfish_pad_read(int32_t player, IamFishPadState *out);
int iamfish_pad_rumble(int32_t player, float amp_low, float amp_high);

/* The fingers on the touch screen, in pixels of the picture from its top left corner. */
#define IAMFISH_TOUCH_MAX_POINTS 10
typedef struct {
    int32_t id;
    float x;
    float y;
} IamFishTouchPoint;

typedef struct {
    int32_t count;
    IamFishTouchPoint points[IAMFISH_TOUCH_MAX_POINTS];
} IamFishTouchState;

/* Return 0 on success, -1 when the hardware gives nothing. pull is gravity in g: x right, y top, z out of the screen. */
int iamfish_touch_read(IamFishTouchState *out);
int iamfish_motion_read(float pull[3]);

/* Save ABI. Names are file names only; the module refuses separators and "..". Return bytes or -1. */
int32_t iamfish_save_read(const char *name, void *buffer, size_t capacity);
int32_t iamfish_save_write(const char *name, const void *data, size_t length);
int32_t iamfish_save_exists(const char *name);
int32_t iamfish_save_remove(const char *name);

#endif /* IAMFISH_GAME_BRIDGE_H */

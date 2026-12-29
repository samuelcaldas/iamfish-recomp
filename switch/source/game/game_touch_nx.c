/* Horizon glue for the touch screen and the six-axis sensor of the console or of the first player's controller. */
#include <switch.h>
#include <string.h>
#include "game_bridge.h"
#include "game_display.h"
#include "game_touch_nx.h"
#include "iamfish_exports.h"

#define PANEL_WIDTH 1280
#define PANEL_HEIGHT 720
#define PAIR 2

typedef struct {
    HidNpadIdType player;
    HidNpadStyleTag style;
    int count;
    HidSixAxisSensorHandle handles[PAIR];
} motion_source;

/* In this order: the console in the hands comes first, because tilt goes with its touch screen. */
static motion_source g_sources[] = {
    { HidNpadIdType_Handheld, HidNpadStyleTag_NpadHandheld, 1, {{0}} },
    { HidNpadIdType_No1, HidNpadStyleTag_NpadFullKey, 1, {{0}} },
    { HidNpadIdType_No1, HidNpadStyleTag_NpadJoyDual, PAIR, {{0}} },
};

static void start_motion(motion_source *source) {
    Result result = hidGetSixAxisSensorHandles(source->handles, source->count, source->player, source->style);
    for (int i = 0; i < source->count && R_SUCCEEDED(result); i++) {
        result = hidStartSixAxisSensor(source->handles[i]);
    }
    if (R_FAILED(result)) {
        iamfish_log("motion: style 0x%x refused: 0x%x", (unsigned)source->style, result);
    }
}

void game_touch_nx_install(void) {
    hidInitializeTouchScreen();
    for (size_t i = 0; i < sizeof(g_sources) / sizeof(g_sources[0]); i++) {
        start_motion(&g_sources[i]);
    }
}

int iamfish_touch_read(IamFishTouchState *out) {
    HidTouchScreenState state = {0};
    int32_t width = 0;
    int32_t height = 0;
    memset(out, 0, sizeof(*out));
    if (hidGetTouchScreenStates(&state, 1) == 0) {
        return -1;
    }
    iamfish_display_size(&width, &height);
    for (int i = 0; i < state.count && i < IAMFISH_TOUCH_MAX_POINTS; i++) {
        out->points[i].id = (int32_t)state.touches[i].finger_id;
        out->points[i].x = (float)state.touches[i].x * (float)width / PANEL_WIDTH;
        out->points[i].y = (float)state.touches[i].y * (float)height / PANEL_HEIGHT;
        out->count++;
    }
    return 0;
}

int iamfish_motion_read(float pull[3]) {
    for (size_t i = 0; i < sizeof(g_sources) / sizeof(g_sources[0]); i++) {
        HidSixAxisSensorState state = {0};
        if (!(hidGetNpadStyleSet(g_sources[i].player) & g_sources[i].style)) {
            continue;
        }
        if (hidGetSixAxisSensorStates(g_sources[i].handles[g_sources[i].count - 1], &state, 1) > 0) {
            pull[0] = state.acceleration.x;
            pull[1] = state.acceleration.y;
            pull[2] = state.acceleration.z;
            return 0;
        }
    }
    return -1;
}

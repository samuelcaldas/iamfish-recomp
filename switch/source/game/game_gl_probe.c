/* Counts and times each OpenGL call of the game, and can ignore the draws to learn what they cost. All calls come
 * from one drawing thread at a time, so the numbers need no lock. */
#include "game_gl_probe.h"
#include "game_gl_frames.h"
#include "iamfish_exports.h"

#include <stdio.h>
#include <string.h>

#define PROBE_ARGUMENT "-iamfish-gl-probe"
#define NO_DRAW_ARGUMENT "-iamfish-gl-nodraw"
#define SECONDS_PER_REPORT 5u
#define REPORTS_PER_PHASE 4u
#define NAMES_PER_REPORT 14
#define LINE_BYTES 1024
#define LONG_CALLS_PER_SECOND 10000u /* a call of 0.1 ms or more */
#define CALIBRATION_ROUNDS 1000u

typedef uint64_t (*any_function)(uint64_t, uint64_t, uint64_t, uint64_t, uint64_t, uint64_t, uint64_t, uint64_t, uint64_t,
                                 uint64_t);

typedef struct {
    const char *name;
    int is_draw;
    any_function real;
    uint64_t calls;
    uint64_t ticks;
    uint64_t long_calls; /* waits and interruptions, not work */
    uint64_t long_ticks;
} Measured;

enum {
#define MEASURED(NAME, IS_DRAW) SLOT_##NAME,
#include "game_gl_probe.def"
#undef MEASURED
    SLOT_COUNT
};

static Measured g_slots[SLOT_COUNT] = {
#define MEASURED(NAME, IS_DRAW) {#NAME, IS_DRAW, NULL, 0, 0, 0, 0},
#include "game_gl_probe.def"
#undef MEASURED
};

static uint64_t (*g_ticks)(void) = NULL;
static uint64_t g_ticks_per_second = 1;
static int g_on = 0;
static int g_alternate = 0;
static int g_ignore_draws = 0;

static void add_time(Measured *slot, uint64_t ticks)
{
    slot->ticks += ticks;
    if (ticks * LONG_CALLS_PER_SECOND >= g_ticks_per_second) {
        slot->long_calls++;
        slot->long_ticks += ticks;
    }
}

static uint64_t measure(Measured *slot, uint64_t a, uint64_t b, uint64_t c, uint64_t d, uint64_t e, uint64_t f, uint64_t g,
                        uint64_t h, uint64_t i, uint64_t j)
{
    uint64_t started = 0;
    uint64_t result = 0;
    slot->calls++;
    game_gl_frames_add(slot->name, (const uint64_t[]){a, b, c, d, e});
    if (g_ignore_draws && slot->is_draw) {
        return 0;
    }
    started = g_ticks();
    result = slot->real(a, b, c, d, e, f, g, h, i, j);
    add_time(slot, g_ticks() - started);
    return result;
}

#define MEASURED(NAME, IS_DRAW)                                                                                         \
    static uint64_t measured_##NAME(uint64_t a, uint64_t b, uint64_t c, uint64_t d, uint64_t e, uint64_t f, uint64_t g, \
                                    uint64_t h, uint64_t i, uint64_t j)                                                 \
    {                                                                                                                   \
        return measure(&g_slots[SLOT_##NAME], a, b, c, d, e, f, g, h, i, j);                                            \
    }
#include "game_gl_probe.def"
#undef MEASURED

static const any_function REPLACEMENTS[SLOT_COUNT] = {
#define MEASURED(NAME, IS_DRAW) measured_##NAME,
#include "game_gl_probe.def"
#undef MEASURED
};

static double milliseconds(uint64_t ticks)
{
    return (double)ticks * 1000.0 / (double)g_ticks_per_second;
}

static void log_own_cost(void)
{
    uint64_t started = g_ticks();
    for (unsigned round = 0; round < CALIBRATION_ROUNDS; round++) {
        (void)g_ticks();
    }
    iamfish_log("gl probe: on, reading the clock costs %.0f ns", milliseconds(g_ticks() - started) * 1000000.0 / CALIBRATION_ROUNDS);
}

void game_gl_probe_start(const char *arguments, uint64_t (*ticks)(void), uint64_t ticks_per_second)
{
    g_alternate = strstr(arguments, NO_DRAW_ARGUMENT) != NULL;
    g_on = g_alternate || strstr(arguments, PROBE_ARGUMENT) != NULL;
    g_ticks = ticks;
    g_ticks_per_second = ticks_per_second;
    if (g_on) {
        log_own_cost();
    }
}

void *game_gl_probe_wrap(const char *name, void *real)
{
    for (int index = 0; g_on && real != NULL && index < SLOT_COUNT; index++) {
        if (strcmp(g_slots[index].name, name) == 0) {
            g_slots[index].real = (any_function)real;
            return (void *)REPLACEMENTS[index];
        }
    }
    return real;
}

uint64_t game_gl_probe_now(void)
{
    return g_on ? g_ticks() : 0;
}

/* The slot with the most time that was not reported yet, or NULL. */
static Measured *take_costliest(char *taken)
{
    int best = -1;
    for (int index = 0; index < SLOT_COUNT; index++) {
        int better = best < 0 || g_slots[index].ticks > g_slots[best].ticks;
        best = !taken[index] && g_slots[index].calls > 0 && better ? index : best;
    }
    if (best < 0) {
        return NULL;
    }
    taken[best] = 1;
    return &g_slots[best];
}

static void report_functions(double frames)
{
    char line[LINE_BYTES] = "";
    char taken[SLOT_COUNT] = {0};
    size_t used = 0;
    for (int place = 0; place < NAMES_PER_REPORT && used < sizeof line; place++) {
        const Measured *slot = take_costliest(taken);
        if (slot == NULL) {
            break;
        }
        used += (size_t)snprintf(line + used, sizeof line - used, "%s%s %.2f ms in %.0f", place > 0 ? ", " : "", slot->name,
                                 milliseconds(slot->ticks) / frames, (double)slot->calls / frames);
        if (slot->long_calls > 0 && used < sizeof line) {
            used += (size_t)snprintf(line + used, sizeof line - used, " (%.2f ms in %.1f long)",
                                     milliseconds(slot->long_ticks) / frames, (double)slot->long_calls / frames);
        }
    }
    iamfish_log("gl probe by function: %s", line);
}

static void report(uint64_t elapsed, uint64_t swap, unsigned frames)
{
    uint64_t inside = 0;
    uint64_t calls = 0;
    uint64_t draws = 0;
    for (int index = 0; index < SLOT_COUNT; index++) {
        inside += g_slots[index].ticks;
        calls += g_slots[index].calls;
        draws += g_slots[index].is_draw ? g_slots[index].calls : 0;
    }
    iamfish_log("gl probe: draws %s; frame %.1f ms, in OpenGL %.1f ms, exchange %.1f ms, %.0f calls, %.0f draws",
                g_ignore_draws ? "ignored" : "normal", milliseconds(elapsed) / frames, milliseconds(inside) / frames,
                milliseconds(swap) / frames, (double)calls / frames, (double)draws / frames);
    report_functions(frames);
}

static void forget(void)
{
    for (int index = 0; index < SLOT_COUNT; index++) {
        g_slots[index].calls = 0;
        g_slots[index].ticks = 0;
        g_slots[index].long_calls = 0;
        g_slots[index].long_ticks = 0;
    }
}

void game_gl_probe_frame(uint64_t swap_started, uint64_t swap_ended)
{
    static uint64_t since = 0;
    static uint64_t swap = 0;
    static unsigned frames = 0;
    static unsigned reports = 0;
    if (!g_on) {
        return;
    }
    since = since == 0 ? swap_ended : since;
    swap += swap_ended - swap_started;
    frames++;
    game_gl_frames_turn(0);
    if (swap_ended - since < SECONDS_PER_REPORT * g_ticks_per_second) {
        return;
    }
    report(swap_ended - since, swap, frames);
    forget();
    reports++;
    g_ignore_draws = g_alternate && (reports / REPORTS_PER_PHASE) % 2 == 1;
    game_gl_frames_turn(reports % REPORTS_PER_PHASE == 2);
    since = swap_ended;
    swap = 0;
    frames = 0;
}

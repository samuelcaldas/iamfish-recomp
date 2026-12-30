/* Drives switch/source/game/game_gl_probe.c with a clock and functions of its own. */
#include "game_gl_probe.h"

#include <assert.h>
#include <stdarg.h>
#include <stdio.h>
#include <string.h>

typedef uint64_t (*blit_function)(uint64_t, uint64_t, uint64_t, uint64_t, uint64_t, uint64_t, uint64_t, uint64_t, uint64_t,
                                  uint64_t);

static uint64_t now = 1;
static int drawn = 0;
static char last[2048];

void iamfish_log(const char *format, ...)
{
    va_list arguments;
    va_start(arguments, format);
    size_t used = strlen(last);
    vsnprintf(last + used, sizeof last - used, format, arguments);
    va_end(arguments);
}

static uint64_t ticks(void) { return now; }

static uint64_t draw(uint64_t a, uint64_t b, uint64_t c, uint64_t d, uint64_t e, uint64_t f, uint64_t g, uint64_t h,
                     uint64_t i, uint64_t j)
{
    assert(a == 1 && b == 2 && c == 3 && d == 4 && e == 5 && f == 6 && g == 7 && h == 8 && i == 9 && j == 10);
    now += 2;
    drawn++;
    return 77;
}

static void frame(blit_function call)
{
    call(1, 2, 3, 4, 5, 6, 7, 8, 9, 10);
    now += 1000;
    game_gl_probe_frame(now - 3, now);
}

int main(void)
{
    int other = 0;
    blit_function call = NULL;
    game_gl_probe_start("-iamfish-other", ticks, 1000);
    assert(game_gl_probe_wrap("glDrawElements", (void *)draw) == (void *)draw);

    game_gl_probe_start("-iamfish-gl-nodraw", ticks, 1000);
    assert(game_gl_probe_wrap("glUnknown", &other) == &other);
    assert(game_gl_probe_wrap("glDrawElements", NULL) == NULL);
    call = (blit_function)game_gl_probe_wrap("glDrawElements", (void *)draw);
    assert(call != (blit_function)draw && call(1, 2, 3, 4, 5, 6, 7, 8, 9, 10) == 77);

    last[0] = '\0';
    for (int count = 0; count < 25; count++) {
        frame(call);
    }
    assert(strstr(last, "draws normal") != NULL && strstr(last, "glDrawElements 2.") != NULL);
    drawn = 0;
    last[0] = '\0';
    for (int count = 0; count < 10; count++) {
        frame(call);
    }
    assert(drawn == 0 && strstr(last, "draws ignored") != NULL);
    puts("ok");
    return 0;
}

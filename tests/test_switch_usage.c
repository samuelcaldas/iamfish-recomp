/* Shares of time and frame times of the console report. */
#include "game_usage.h"

#include <stdio.h>
#include <string.h>

static int failures = 0;
#define CHECK(WHAT) do { if (!(WHAT)) { printf("line %d: %s\n", __LINE__, #WHAT); failures++; } } while (0)

static void test_share(void)
{
    UsageCounter counter = {0, 0};
    CHECK(game_usage_percent(&counter, 500, 100) == 0.0);
    CHECK(game_usage_percent(&counter, 550, 100) == 50.0);
    CHECK(game_usage_percent(&counter, 10, 100) == 0.0);
    CHECK(game_usage_percent(&counter, 20, 0) == 0.0);
}

static void test_frames(void)
{
    FrameTimes times = {0};
    char text[96];
    game_frame_times_take(&times, 1000, text, sizeof text);
    CHECK(strcmp(text, "0.0 frames/s, worst 0.0 ms, 0 of 0 late") == 0);
    game_frame_times_add(&times, 1000, 1000);
    game_frame_times_add(&times, 1033, 1000);
    game_frame_times_add(&times, 1100, 1000);
    game_frame_times_take(&times, 1000, text, sizeof text);
    CHECK(strcmp(text, "20.0 frames/s, worst 67.0 ms, 1 of 2 late") == 0);
    game_frame_times_add(&times, 1120, 1000); /* the interval between two reports is not lost */
    CHECK(times.frames == 1 && times.sum == 20);
}

int main(void)
{
    test_share();
    test_frames();
    return failures != 0;
}

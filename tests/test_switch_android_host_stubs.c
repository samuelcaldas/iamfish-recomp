/* Host stand-ins for the functions the Android layer imports from the loader and the game.
 * Used only by the host drivers (test_switch_android_host.py); never linked into the .nro. */
#include <stdarg.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#include "../switch/source/loader/loader_api.h"
#include "android_random.h"
#include "android_system_files.h"
#include "android_trace.h"
#include "android_audio_out.h"
#include "android_vsync.h"
#include "game_bridge.h"
#include "iamfish_exports.h"

#define FAKE_SYMBOL_ADDRESS 0x1234u
#define FAKE_PHDR_ANSWER 0

size_t test_logged_characters = 0;

void iamfish_log(const char *format, ...)
{
    char line[2048];
    va_list args;
    va_start(args, format);
    vsnprintf(line, sizeof line, format, args);
    va_end(args);
    test_logged_characters += strlen(line);
}

void *iamfish_find_symbol(const char *name)
{
    if (strcmp(name, "strlen") == 0) {
        return (void *)strlen;
    }
    return NULL;
}

uint64_t loader_symbol_in_library(const char *library, const char *symbol)
{
    (void)library;
    return strcmp(symbol, "JNI_OnLoad") == 0 ? FAKE_SYMBOL_ADDRESS : 0;
}

int loader_iterate_phdr(LoaderPhdrCallback callback, void *data)
{
    static const LoaderPhdrInfo unity = {0, "libunity.so", NULL, 0};
    return callback(&unity, sizeof unity, data) + FAKE_PHDR_ANSWER;
}

void android_trace_callers(const char *reason)
{
    (void)reason;
}

void android_vsync_wait(void)
{
}

/* A speaker that counts. Reading heard_samples tells the tests what arrived. */
volatile int heard_blocks = 0;
volatile int heard_last = 0;

int android_audio_open(int rate, size_t frames)
{
    return rate == 48000 && frames == 256 ? 0 : -1;
}

void android_audio_write(const int16_t *samples, size_t frames)
{
    heard_last = samples[frames * ANDROID_AUDIO_CHANNELS - 1];
    heard_blocks++;
}

void android_audio_close(void)
{
}

void android_random_install(void)
{
}

void android_parts_install(void)
{
}

void android_system_files_prepare(void)
{
}

/* The game module's save store, with one file kept in memory, and a pad nobody holds. */
static char saved[4096];
static size_t saved_size = 0;

int32_t iamfish_save_read(const char *name, void *buffer, size_t capacity)
{
    (void)name;
    if (saved_size == 0 || saved_size > capacity) {
        return -1;
    }
    memcpy(buffer, saved, saved_size);
    return (int32_t)saved_size;
}

int32_t iamfish_save_write(const char *name, const void *data, size_t length)
{
    (void)name;
    if (length > sizeof saved) {
        return -1;
    }
    memcpy(saved, data, length);
    saved_size = length;
    return (int32_t)length;
}

int iamfish_pad_read(int32_t player, IamFishPadState *out)
{
    (void)player;
    (void)out;
    return -1;
}

IamFishTouchState host_touch;
float host_pull[3];

int iamfish_touch_read(IamFishTouchState *out)
{
    *out = host_touch;
    return 0;
}

int iamfish_motion_read(float pull[3])
{
    memcpy(pull, host_pull, sizeof host_pull);
    return 0;
}

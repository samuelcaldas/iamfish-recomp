#include "game_gl_frames.h"
#include "iamfish_exports.h"

#include <stdio.h>
#include <stdlib.h>

#define MOST_CALLS 80000u
#define PATH_BYTES 256

typedef struct {
    const char *name;
    uint64_t arguments[5];
} Call;

static const char *g_folder = NULL;
static Call *g_calls = NULL;
static unsigned g_count = 0;
static int g_recording = 0;

void game_gl_frames_start(const char *folder)
{
    g_folder = folder;
    g_calls = calloc(MOST_CALLS, sizeof *g_calls);
}

void game_gl_frames_add(const char *name, const uint64_t arguments[5])
{
    if (!g_recording || g_count == MOST_CALLS) {
        return;
    }
    g_calls[g_count].name = name;
    for (int index = 0; index < 5; index++) {
        g_calls[g_count].arguments[index] = arguments[index];
    }
    g_count++;
}

static void write_frame(void)
{
    static unsigned number = 0;
    char path[PATH_BYTES];
    FILE *file = NULL;
    snprintf(path, sizeof path, "%s/gl_frame_%u.txt", g_folder, number++);
    file = fopen(path, "w");
    if (file == NULL) {
        iamfish_log("gl frames: cannot write %s", path);
        return;
    }
    for (unsigned index = 0; index < g_count; index++) {
        const uint64_t *arguments = g_calls[index].arguments;
        fprintf(file, "%s %x %x %x %x %x\n", g_calls[index].name, (unsigned)arguments[0], (unsigned)arguments[1],
                (unsigned)arguments[2], (unsigned)arguments[3], (unsigned)arguments[4]);
    }
    fclose(file);
    iamfish_log("gl frames: %u calls in %s", g_count, path);
}

void game_gl_frames_turn(int wanted)
{
    if (g_recording && g_count > 0) {
        write_frame();
    }
    g_count = 0;
    g_recording = wanted && g_calls != NULL;
}

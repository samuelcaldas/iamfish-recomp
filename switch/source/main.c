/*
 * iamfish Nintendo Switch entry point. Opens the log on the SD card, checks the data folder and
 * the libraries, runs the start-up sequence, and shows any error on screen until + is pressed.
 */
#include <dirent.h>
#include <limits.h>
#include <malloc.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <switch.h>

#include "android/android_package.h"
#include "android/android_signals_stress.h"
#include "android/android_read_trace.h"
#include "game/game_console_report.h"
#include "game/game_gl_bench.h"
#include "game/game_gl_frames.h"
#include "game/game_gl_probe.h"
#include "game/game_performance.h"
#include "iamfish_exports.h"
#include "loader/loader_log.h"
#include "loader/loader_platform.h"
#include "loader/loader_startup.h"
#include "loader/loader_status.h"
#include "loader/thread_block.h"

#define LIBRARY_DIR IAMFISH_DATA_ROOT "/lib"
#define LOG_FILE IAMFISH_DATA_ROOT "/iamfish.log"
#define FRAMES_ARGUMENT "-iamfish-gl-frames"
#define NO_CHECKS_ARGUMENT "-iamfish-gl-noerror"
#define HEAP_STEP_BYTES (4 << 20)
#define LIBRARY_COUNT (sizeof LIBRARY_NAMES / sizeof LIBRARY_NAMES[0])

static const char *const LIBRARY_NAMES[] = {"libunity.so", "libil2cpp.so"};

/* Unity opens it with dlopen and falls back to plain C# without it. */
static const char BURST_LIBRARY[] = "lib_burst_generated.so";

/* The console owns the window while open, and EGL needs the window, so it is opened only for messages. */
static void show_message(const char *first, const char *second) {
    consoleInit(NULL);
    printf("iamfish\n\n%s\n%s\n\nPress + to exit.\n", first, second);
    consoleUpdate(NULL);
}

/* Only after a message, which leaves the console open. */
static void wait_for_plus(void) {
    PadState pad;
    padConfigureInput(1, HidNpadStyleSet_NpadStandard);
    padInitializeDefault(&pad);
    while (appletMainLoop()) {
        padUpdate(&pad);
        if (padGetButtonsDown(&pad) & HidNpadButton_Plus) {
            return;
        }
        consoleUpdate(NULL);
    }
}

/* libnx mounts the card before main, and mounting it twice is an error. */
static bool sd_card_ready(void) {
    return fsdevGetDeviceFileSystem("sdmc") != NULL || R_SUCCEEDED(fsdevMountSdmc());
}

static int open_log(void) {
    if (!sd_card_ready()) {
        show_message("The SD card cannot be mounted.", "Insert it and start again.");
        return -1;
    }
    if (!loader_log_open(LOG_FILE)) {
        show_message("Cannot write sdmc:/switch/iamfish/iamfish.log.", "Check the SD card is writable and not full.");
        return -1;
    }
    return 0;
}

/* The homebrew menu opened from the album gets a few hundred MiB, and the game would crash while loading. */
static int check_memory(void) {
    if (!game_console_memory_enough()) {
        show_message("Not enough memory: the homebrew menu was opened from the album.",
                     "Hold R while you start any installed game, and open I Am Fish from the menu that appears.");
        return -1;
    }
    return 0;
}

static int check_data_folder(void) {
    DIR *dir = opendir(IAMFISH_DATA_ROOT);
    if (dir == NULL) {
        show_message("Data folder missing: sdmc:/switch/iamfish", "Copy the game files there first.");
        return -1;
    }
    closedir(dir);
    return 0;
}

static int check_libraries(void) {
    if (loader_preflight(LIBRARY_DIR, LIBRARY_NAMES, LIBRARY_COUNT) != LOADER_OK) {
        show_message("Game libraries are missing from sdmc:/switch/iamfish/lib.", "The names are in iamfish.log.");
        return -1;
    }
    return 0;
}

static int start_libraries(void) {
    LoaderStatus status = loader_startup(LIBRARY_DIR, LIBRARY_NAMES, LIBRARY_COUNT);
    if (status != LOADER_OK) {
        show_message("Start-up failed. Details are in iamfish.log.", loader_status_name(status));
        return -1;
    }
    loader_startup_optional(LIBRARY_DIR, BURST_LIBRARY);
    return 0;
}

/* Mesa reads its variables when the game first opens the display. */
static void prepare_graphics(void) {
    const char *arguments = android_package_arguments();
    android_read_trace_start(arguments, "sdmc:/switch/iamfish/reads.bin");
    game_gl_probe_start(arguments, armGetSystemTick, armGetSystemTickFreq());
    if (strstr(arguments, FRAMES_ARGUMENT) != NULL) {
        game_gl_frames_start(IAMFISH_DATA_ROOT);
    }
    if (strstr(arguments, NO_CHECKS_ARGUMENT) != NULL) {
        setenv("MESA_NO_ERROR", "1", 1);
        iamfish_log("gl: Mesa skips its checks");
    }
}

static int run_game(void) {
    game_performance_start(android_package_arguments());
    prepare_graphics();
    if (iamfish_android_start_player() != 0) {
        show_message("Unity did not start.", "Details are in iamfish.log.");
        return -1;
    }
    game_console_report_start(android_package_arguments());
    while (appletMainLoop() && iamfish_android_render_frame()) {
        game_console_report_frame();
    }
    game_console_report_stop();
    iamfish_android_stop_player();
    return 0;
}

static int run_startup(void) {
    if (open_log() != 0) {
        return -1;
    }
    game_console_report_header();
    game_heap_bench("before the game");
    iamfish_log("main thread block at 0x%llx", (unsigned long long)iamfish_thread_pointer());
    if (check_memory() != 0 || check_data_folder() != 0 || check_libraries() != 0) {
        return -1;
    }
    if (android_signals_stress_asked()) {
        android_signals_stress();
        return 0; /* leaving at once closes the log */
    }
    if (start_libraries() != 0) {
        return -1;
    }
    return run_game();
}

/* Keeps free memory inside the C library instead of giving it back and asking for it again. Nobody else can use it
 * here. No gain in speed was measured (2026-12-30). */
static void keep_free_memory(void) {
    mallopt(M_TRIM_THRESHOLD, INT_MAX);
    mallopt(M_TOP_PAD, HEAP_STEP_BYTES);
}

int main(int argc, char *argv[]) {
    (void)argc;
    (void)argv;
    keep_free_memory();
    int status = iamfish_thread_attach();
    if (status != 0) {
        show_message("Out of memory while starting the main thread.", "Restart the console and try again.");
    } else {
        loader_platform_init();
        status = run_startup();
    }
    if (status != 0) {
        wait_for_plus();
        consoleExit(NULL);
    }
    loader_log_close();
    fsdevUnmountAll();
    iamfish_thread_detach();
    return 0;
}

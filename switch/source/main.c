/*
 * iamfish Nintendo Switch entry point. Opens the log on the SD card, checks the data folder and
 * the libraries, runs the start-up sequence, and shows any error on screen until + is pressed.
 */
#include <dirent.h>
#include <stdio.h>
#include <switch.h>

#include "android/android_signals_stress.h"
#include "iamfish_exports.h"
#include "loader/loader_log.h"
#include "loader/loader_platform.h"
#include "loader/loader_startup.h"
#include "loader/loader_status.h"
#include "loader/thread_block.h"

#define LIBRARY_DIR IAMFISH_DATA_ROOT "/lib"
#define LOG_FILE IAMFISH_DATA_ROOT "/iamfish.log"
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

static int run_game(void) {
    if (iamfish_android_start_player() != 0) {
        show_message("Unity did not start.", "Details are in iamfish.log.");
        return -1;
    }
    while (appletMainLoop() && iamfish_android_render_frame()) {
    }
    iamfish_android_stop_player();
    return 0;
}

static int run_startup(void) {
    if (open_log() != 0) {
        return -1;
    }
    iamfish_log("main thread block at 0x%llx", (unsigned long long)iamfish_thread_pointer());
    if (check_data_folder() != 0 || check_libraries() != 0) {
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

int main(int argc, char *argv[]) {
    (void)argc;
    (void)argv;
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

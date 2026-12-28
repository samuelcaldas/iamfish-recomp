/*
 * iamfish Nintendo Switch entry point. Opens the log on the SD card, checks the data folder and
 * the libraries, runs the start-up sequence, and shows any error on screen until + is pressed.
 */
#include <dirent.h>
#include <stdio.h>
#include <switch.h>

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

static void show_message(const char *first, const char *second) {
    consoleClear();
    printf("iamfish\n\n%s\n%s\n\nPress + to exit.\n", first, second);
    consoleUpdate(NULL);
}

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

static int open_log(void) {
    if (R_FAILED(fsdevMountSdmc())) {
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
    show_message("Libraries loaded and initialized.", "The game module starts here.");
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
    return start_libraries();
}

int main(int argc, char *argv[]) {
    (void)argc;
    (void)argv;
    consoleInit(NULL);
    if (iamfish_thread_attach() != 0) {
        show_message("Out of memory while starting the main thread.", "Restart the console and try again.");
    } else {
        loader_platform_init();
        run_startup();
    }
    wait_for_plus();
    loader_log_close();
    fsdevUnmountAll();
    iamfish_thread_detach();
    consoleExit(NULL);
    return 0;
}

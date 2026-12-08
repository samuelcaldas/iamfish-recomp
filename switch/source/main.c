#include <switch.h>
#include <stdio.h>
#include "iamfish_platform.h"
#include "guest_mem.h"

int main(int argc, char *argv[]) {
    (void)argc;
    (void)argv;

    consoleInit(NULL);
    if (guest_mem_init(16 * 1024 * 1024)) {
        printf("iamfish (%s) initialized: %zu bytes\n",
               IAMFISH_PLATFORM_NAME, guest_mem_size());
    } else {
        printf("iamfish (%s) failed to init guest_mem\n", IAMFISH_PLATFORM_NAME);
    }
    printf("Press + to exit.\n");

    while (appletMainLoop()) {
        padConfigureInput(1, HidNpadStyleSet_NpadStandard);
        PadState pad;
        padInitializeDefault(&pad);
        padUpdate(&pad);
        if (padGetButtonsDown(&pad) & HidNpadButton_Plus) {
            break;
        }
        consoleUpdate(NULL);
    }

    guest_mem_shutdown();
    consoleExit(NULL);
    return 0;
}

#include "game_performance.h"

#include <stdlib.h>
#include <string.h>
#include <switch.h>

#include "iamfish_exports.h"

#define ARGUMENT "-iamfish-graphics-mhz="
#define USUAL_MHZ 384

/* Processor 1020 MHz in all of them; memory 1331 MHz. */
static const struct {
    int mhz;
    u32 configuration;
} CHOICES[] = {{307, 0x00020003}, {384, 0x00020004}, {460, 0x92220008}};

static int asked_mhz(const char *arguments)
{
    const char *found = strstr(arguments, ARGUMENT);
    return found != NULL ? atoi(found + strlen(ARGUMENT)) : USUAL_MHZ;
}

static u32 configuration_of(int mhz)
{
    for (size_t i = 0; i < sizeof CHOICES / sizeof CHOICES[0]; i++) {
        if (CHOICES[i].mhz == mhz) {
            return CHOICES[i].configuration;
        }
    }
    return 0;
}

void game_performance_start(const char *arguments)
{
    int mhz = asked_mhz(arguments);
    u32 configuration = configuration_of(mhz);
    Result result = 0;
    if (configuration == 0) {
        iamfish_log("performance: no setting with %d MHz", mhz);
        return;
    }
    result = apmInitialize();
    if (R_SUCCEEDED(result)) {
        result = apmSetPerformanceConfiguration(ApmPerformanceMode_Normal, configuration);
        apmExit();
    }
    iamfish_log("performance: graphics chip at %d MHz in handheld mode, result 0x%x", mhz, result);
}

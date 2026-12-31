/* Reads only: nothing here changes a clock or a setting. A question that the system refuses shows as -1. */
#include "game_console_report.h"

#include <stdio.h>
#include <string.h>
#include <switch.h>

#include "../android/android_config.h"
#include "../android/android_pthread.h"
#include "../android/android_read_meter.h"
#include "game_usage.h"
#include "iamfish_exports.h"

#define ARGUMENT "-iamfish-console-report"
#define SECONDS_PER_REPORT 5
#define REPORT_STACK_BYTES 0x8000
#define REPORT_PRIORITY 0x20 /* above the game, so that a busy game cannot delay it; it works for well under 1 ms */
#define LINE_BYTES 900
#define LEAST_MEMORY_BYTES (3000ull << 20)
#define BUSY_PERCENT 1.0
#define CORES 4
#define FIRST_CORE 2
#define GPU_DEVICE "/dev/nvhost-ctrl-gpu"
#define GPU_LOAD_REQUEST 0x80044715u /* answers in tenths of a percent */
#define THREAD_TICKS_BEFORE_13 0xF0000002u

typedef struct {
    char text[LINE_BYTES];
    size_t used;
} Line;

static Thread g_thread;
static UEvent g_stop;
static bool g_running = false;
static Mutex g_frames_lock;
static FrameTimes g_frames;
static u32 g_gpu = 0;
static bool g_gpu_open = false;
static Handle g_main_thread = INVALID_HANDLE;
static UsageCounter g_idle[CORES];
static UsageCounter g_main_ticks;
static UsageCounter g_thread_ticks[ANDROID_MAX_PTHREADS];

static u64 process_info(InfoType type)
{
    u64 value = 0;
    return R_SUCCEEDED(svcGetInfo(&value, type, CUR_PROCESS_HANDLE, 0)) ? value : 0;
}

static int clock_mhz(PcvModuleId module)
{
    ClkrstSession session;
    u32 hertz = 0;
    Result result = clkrstOpenSession(&session, module, 3);
    if (R_FAILED(result)) {
        return -1;
    }
    result = clkrstGetClockRate(&session, &hertz);
    clkrstCloseSession(&session);
    return R_SUCCEEDED(result) ? (int)(hertz / 1000000u) : -1;
}

static void log_clocks(void)
{
    if (!hosversionAtLeast(8, 0, 0) || R_FAILED(clkrstInitialize())) {
        iamfish_log("console: the system does not tell the clocks");
        return;
    }
    iamfish_log("console: %s, performance mode %d, processor %d MHz, graphics %d MHz, memory %d MHz",
                appletGetOperationMode() == AppletOperationMode_Console ? "docked" : "handheld",
                (int)appletGetPerformanceMode(), clock_mhz(PcvModuleId_CpuBus), clock_mhz(PcvModuleId_GPU),
                clock_mhz(PcvModuleId_EMC));
    clkrstExit();
}

void game_console_report_header(void)
{
    u32 version = hosversionGet();
    iamfish_log("==== new session, layer built " __DATE__ " " __TIME__ " ====");
    iamfish_log("console: system %u.%u.%u%s, program type %d (0 application, 1 library applet)", HOSVER_MAJOR(version),
                HOSVER_MINOR(version), HOSVER_MICRO(version), hosversionIsAtmosphere() ? " with Atmosphere" : "",
                (int)appletGetAppletType());
    iamfish_log("console: memory %llu MiB, %llu in use; core mask 0x%llx",
                (unsigned long long)(process_info(InfoType_TotalMemorySize) >> 20),
                (unsigned long long)(process_info(InfoType_UsedMemorySize) >> 20),
                (unsigned long long)process_info(InfoType_CoreMask));
    log_clocks();
}

bool game_console_memory_enough(void)
{
    return process_info(InfoType_TotalMemorySize) >= LEAST_MEMORY_BYTES;
}

static void add(Line *line, const char *name, double percent)
{
    if (line->used < sizeof line->text) {
        line->used += (size_t)snprintf(line->text + line->used, sizeof line->text - line->used, "%s%s %.0f%%",
                                       line->used > 0 ? ", " : "", name, percent);
    }
}

/* The system tells the idle time only of the core that asks, so this thread visits each one. */
static void visit_cores(Line *line, u64 elapsed)
{
    u64 allowed = process_info(InfoType_CoreMask);
    for (int core = 0; core < CORES; core++) {
        u64 idle = 0;
        char name[8];
        if (!(allowed & BIT(core)) || R_FAILED(svcSetThreadCoreMask(CUR_THREAD_HANDLE, core, (u32)BIT(core))) ||
            R_FAILED(svcGetInfo(&idle, InfoType_IdleTickCount, INVALID_HANDLE, (u64)core))) {
            continue;
        }
        snprintf(name, sizeof name, "%d", core);
        add(line, name, 100.0 - game_usage_percent(&g_idle[core], idle, elapsed));
    }
}

static void log_cores(u64 elapsed)
{
    Line line = {{0}, 0};
    visit_cores(&line, elapsed);
    iamfish_log("console: cores busy: %s", line.used > 0 ? line.text : "not told");
}

static double thread_percent(Handle thread, UsageCounter *counter, u64 elapsed)
{
    u64 ticks = 0;
    u32 question = hosversionAtLeast(13, 0, 0) ? (u32)InfoType_ThreadTickCount : THREAD_TICKS_BEFORE_13;
    if (R_FAILED(svcGetInfo(&ticks, question, thread, UINT64_MAX))) {
        return -1.0;
    }
    return game_usage_percent(counter, ticks, elapsed);
}

typedef struct {
    Line line;
    u64 elapsed;
} ThreadVisit;

static void visit_thread(void *context, size_t place, const android_thread *record)
{
    ThreadVisit *visit = context;
    double percent = thread_percent(record->handle.handle, &g_thread_ticks[place], visit->elapsed);
    if (percent >= BUSY_PERCENT) {
        add(&visit->line, record->name[0] != '\0' ? record->name : "unnamed", percent);
    }
}

static void log_threads(u64 elapsed)
{
    ThreadVisit visit = {{{0}, 0}, elapsed};
    add(&visit.line, "main", thread_percent(g_main_thread, &g_main_ticks, elapsed));
    android_pthread_visit(visit_thread, &visit);
    iamfish_log("console: threads: %s", visit.line.text);
}

static void log_graphics(void)
{
    u32 load = 0;
    s32 celsius = -1;
    bool known = g_gpu_open && R_SUCCEEDED(nvIoctl(g_gpu, GPU_LOAD_REQUEST, &load));
    if (R_SUCCEEDED(tsInitialize())) {
        if (R_FAILED(tsGetTemperature(TsLocation_Internal, &celsius))) {
            celsius = -1;
        }
        tsExit();
    }
    iamfish_log("console: graphics chip busy %.1f%%, %d degrees", known ? load / 10.0 : -1.0, (int)celsius);
}

static void log_reads(void)
{
    android_read_totals totals = android_read_meter_take();
    iamfish_log("console: files: %.1f MiB in %u reads, threads waited %.0f ms; archives: %.1f MiB in %u reads of the card",
                (double)totals.bytes / (1 << 20), totals.reads, (double)totals.nanoseconds / 1e6,
                (double)totals.card_bytes / (1 << 20), totals.card_reads);
    iamfish_log("console: opened %u files in %.0f ms", totals.opens, (double)totals.open_nanoseconds / 1e6);
}

static void log_frames(void)
{
    char text[96];
    mutexLock(&g_frames_lock);
    game_frame_times_take(&g_frames, armGetSystemTickFreq(), text, sizeof text);
    mutexUnlock(&g_frames_lock);
    iamfish_log("console: %s", text);
}

static void report_loop(void *unused)
{
    u64 before = armGetSystemTick();
    Line first = {{0}, 0}; /* a share needs an earlier count */
    (void)unused;
    visit_cores(&first, 0);
    while (R_FAILED(waitSingle(waiterForUEvent(&g_stop), SECONDS_PER_REPORT * 1000000000ull))) {
        u64 now = armGetSystemTick();
        log_frames();
        log_cores(now - before);
        log_threads(now - before);
        log_graphics();
        log_reads();
        log_clocks();
        before = now;
    }
}

/* The device answers only this one question here; the drawing keeps its own connection. The emulator stops the game
 * at this question, and only a console has Atmosphere. */
static void open_graphics_chip(void)
{
    if (!hosversionIsAtmosphere() || R_FAILED(nvInitialize())) {
        return;
    }
    g_gpu_open = R_SUCCEEDED(nvOpen(&g_gpu, GPU_DEVICE));
}

/* A measurement leaves the buttons alone, and a console sleeps after some minutes of that. */
static void keep_awake(bool awake)
{
    iamfish_log("console: automatic sleep %s, result 0x%x", awake ? "off" : "on again",
                appletSetMediaPlaybackState(awake));
}

void game_console_report_start(const char *arguments)
{
    Result result = 0;
    if (strstr(arguments, ARGUMENT) == NULL) {
        return;
    }
    g_main_thread = threadGetCurHandle();
    keep_awake(true);
    open_graphics_chip();
    ueventCreate(&g_stop, false);
    result = threadCreate(&g_thread, report_loop, NULL, NULL, REPORT_STACK_BYTES, REPORT_PRIORITY, FIRST_CORE);
    if (R_SUCCEEDED(result)) {
        result = threadStart(&g_thread);
        g_running = R_SUCCEEDED(result);
    }
    iamfish_log("console: report every %d s, result 0x%x", SECONDS_PER_REPORT, result);
}

void game_console_report_stop(void)
{
    if (!g_running) {
        return;
    }
    ueventSignal(&g_stop);
    threadWaitForExit(&g_thread);
    threadClose(&g_thread);
    g_running = false;
    keep_awake(false);
}

void game_console_report_frame(void)
{
    if (!g_running) {
        return;
    }
    mutexLock(&g_frames_lock);
    game_frame_times_add(&g_frames, armGetSystemTick(), armGetSystemTickFreq());
    mutexUnlock(&g_frames_lock);
}

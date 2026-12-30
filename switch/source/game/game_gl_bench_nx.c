/* Times small operations once, when the probe is on, to tell a slow machine from a slow driver: plain arithmetic,
 * a lock, thread memory, memory copies and the simplest OpenGL calls. */
#include "game_gl_bench.h"

#include <GLES3/gl3.h>
#include <malloc.h>
#include <string.h>
#include <switch.h>

#include "iamfish_exports.h"

#define ROUNDS 20000u
#define COPY_BYTES 4096u

static Mutex g_lock;
static __thread volatile unsigned g_thread_value;
static volatile unsigned g_plain_value;
static unsigned char g_from[COPY_BYTES];
static unsigned char g_to[COPY_BYTES];

static void arithmetic(void) { g_plain_value = g_plain_value * 31u + 7u; }
static void lock_pair(void) { mutexLock(&g_lock); mutexUnlock(&g_lock); }
static void thread_memory(void) { g_thread_value++; }
static void copy_4_kib(void) { memcpy(g_to, g_from, COPY_BYTES); __asm__ volatile("" : : "r"(g_to), "r"(g_from) : "memory"); }
static void allocate(void) { void *block = malloc(64); __asm__ volatile("" : : "r"(block) : "memory"); free(block); }
static void get_error(void) { (void)glGetError(); }
static void active_texture(void) { glActiveTexture(GL_TEXTURE0); }
static void is_enabled(void) { (void)glIsEnabled(GL_BLEND); }
static void unbind_buffer(void) { glBindBuffer(GL_ARRAY_BUFFER, 0); }

static const struct {
    const char *name;
    void (*run)(void);
} OPERATIONS[] = {
    {"arithmetic", arithmetic}, {"lock and unlock", lock_pair}, {"thread memory", thread_memory},
    {"copy 4 KiB", copy_4_kib}, {"malloc and free", allocate}, {"glGetError", get_error},
    {"glActiveTexture", active_texture}, {"glIsEnabled", is_enabled}, {"glBindBuffer", unbind_buffer},
};

/* What the C library's allocator costs grows with the free pieces between the used ones. */
void game_heap_bench(const char *moment)
{
    struct mallinfo heap = mallinfo();
    u64 started = armGetSystemTick();
    for (unsigned round = 0; round < ROUNDS; round++) {
        allocate();
    }
    iamfish_log("heap bench: %s, malloc and free %.0f ns, %zu free pieces, %zu MiB free inside", moment,
                (double)armTicksToNs(armGetSystemTick() - started) / ROUNDS, (size_t)heap.ordblks, (size_t)heap.fordblks >> 20);
}

void game_gl_bench(void)
{
    game_heap_bench("graphics start");
    for (size_t index = 0; index < sizeof OPERATIONS / sizeof OPERATIONS[0]; index++) {
        u64 started = 0;
        for (unsigned round = 0; round < ROUNDS; round++) { /* the first pass lets an emulator translate the code */
            OPERATIONS[index].run();
        }
        started = armGetSystemTick();
        for (unsigned round = 0; round < ROUNDS; round++) {
            OPERATIONS[index].run();
        }
        iamfish_log("gl bench: core %u, %s %.0f ns", svcGetCurrentProcessorNumber(), OPERATIONS[index].name,
                    (double)armTicksToNs(armGetSystemTick() - started) / ROUNDS);
    }
}

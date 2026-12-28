/*
 * Host tests for the pure game services. Built and run by tests/test_switch_game_host.py.
 * Covers display sizing, EGL state, pad layout and ABI, Android conversion, the audio ring and
 * the atomic save commit against a stdio filesystem and a rename that refuses to overwrite.
 */
#define _POSIX_C_SOURCE 200809L
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

#include "game_audio_ring.h"
#include "game_bridge.h"
#include "game_display.h"
#include "game_egl.h"
#include "game_pad_abi.h"
#include "game_pad_android.h"
#include "game_pad_layout.h"
#include "game_save.h"

static int g_checks = 0;
static int g_failures = 0;

#define CHECK(expr)                                                              \
    do {                                                                         \
        g_checks++;                                                              \
        if (!(expr)) {                                                           \
            g_failures++;                                                        \
            fprintf(stderr, "%s:%d: CHECK failed: %s\n", __FILE__, __LINE__, #expr); \
        }                                                                        \
    } while (0)

static void test_display(void) {
    uint32_t w = 0;
    uint32_t h = 0;
    CHECK(game_display_size_for_mode(0, &w, &h) == 0 && w == 1280 && h == 720);
    CHECK(game_display_size_for_mode(1, &w, &h) == 0 && w == 1920 && h == 1080);
    CHECK(game_display_size_for_mode(1, NULL, &h) == -1);
}

static void test_egl_state(void) {
    GameEglFakeSurface *a;
    int i;
    int ctx_a = 0;
    int ctx_b = 0;
    CHECK(game_egl_window_only_mask(GAME_EGL_PBUFFER_BIT) == GAME_EGL_WINDOW_BIT);
    CHECK(game_egl_window_only_mask(GAME_EGL_PBUFFER_BIT | GAME_EGL_WINDOW_BIT) == GAME_EGL_WINDOW_BIT);
    CHECK(game_egl_window_only_mask(0) == GAME_EGL_WINDOW_BIT);
    a = game_egl_fake_alloc(640, 480);
    CHECK(a != NULL && a->width == 640 && a->height == 480);
    CHECK(game_egl_fake_owns(a) == 1);
    CHECK(game_egl_fake_owns(&ctx_a) == 0);
    CHECK(game_egl_fake_alloc(0, 10) == NULL);
    game_egl_fake_release(a);
    CHECK(game_egl_fake_owns(a) == 0);
    for (i = 0; i < GAME_EGL_FAKE_SURFACES; i++) {
        CHECK(game_egl_fake_alloc(1, 1) != NULL);
    }
    CHECK(game_egl_fake_alloc(1, 1) == NULL);
    game_egl_binding_set(1, &ctx_a, NULL, NULL);
    CHECK(game_egl_binding_check(&ctx_a, 1) == 0);
    CHECK(game_egl_binding_check(&ctx_a, 2) == -1);
    CHECK(game_egl_binding_check(&ctx_b, 2) == 0);
    game_egl_binding_set(1, NULL, NULL, NULL);
    CHECK(game_egl_binding_for_thread(1) == NULL);
    CHECK(game_egl_binding_check(&ctx_a, 2) == 0);
}

static void test_egl_binding_moves_between_threads(void) {
    int ctx = 0;
    int draw = 0;
    const GameEglBinding *held;
    game_egl_binding_set(10, &ctx, &draw, &draw);
    game_egl_binding_set(10, NULL, NULL, NULL);
    game_egl_binding_set(20, &ctx, &draw, NULL);
    held = game_egl_binding_for_thread(20);
    CHECK(held != NULL && held->context == &ctx && held->draw == &draw);
    CHECK(game_egl_binding_for_thread(10) == NULL);
    game_egl_binding_set(20, NULL, NULL, NULL);
}

static IamFishPadRaw g_raw;
static int g_source_calls = 0;
static int g_rumble_low_count = 0;
static float g_last_low = -1.0f;
static float g_last_high = -1.0f;

static int fake_source(int32_t player, IamFishPadRaw *out) {
    g_source_calls++;
    if (player != 0) {
        return -1;
    }
    *out = g_raw;
    return g_raw.connected ? 0 : -1;
}

static int fake_sink(int32_t player, float low, float high) {
    (void)player;
    g_rumble_low_count++;
    g_last_low = low;
    g_last_high = high;
    return 0;
}

static void test_pad_layout(void) {
    IamFishPadState s;
    int32_t x = 0;
    int32_t y = 0;
    uint32_t pro_buttons = game_pad_layout_buttons(IAMFISH_RAW_A | IAMFISH_RAW_UP | IAMFISH_RAW_ZR, IAMFISH_PAD_LAYOUT_PRO);
    CHECK(pro_buttons == (IAMFISH_PAD_A | IAMFISH_PAD_UP | IAMFISH_PAD_ZR));
    CHECK(game_pad_layout_buttons(IAMFISH_RAW_LEFT_SL | IAMFISH_RAW_RIGHT_SR, IAMFISH_PAD_LAYOUT_JOYCON_PAIR) ==
          (IAMFISH_PAD_SL | IAMFISH_PAD_SR));
    /* Sideways right Joy-Con: the ring turns one quarter, so the right face button (A) becomes the down button (B). */
    CHECK(game_pad_layout_buttons(IAMFISH_RAW_A, IAMFISH_PAD_LAYOUT_JOYCON_RIGHT_SIDEWAYS) == IAMFISH_PAD_B);
    CHECK(game_pad_layout_buttons(IAMFISH_RAW_UP, IAMFISH_PAD_LAYOUT_JOYCON_RIGHT_SIDEWAYS) == IAMFISH_PAD_RIGHT);
    CHECK(game_pad_layout_buttons(IAMFISH_RAW_A, IAMFISH_PAD_LAYOUT_JOYCON_LEFT_SIDEWAYS) == IAMFISH_PAD_X);
    /* Four quarter turns return to the start. */
    CHECK(game_pad_layout_buttons(IAMFISH_RAW_A | IAMFISH_RAW_Y, IAMFISH_PAD_LAYOUT_JOYCON_RIGHT_SIDEWAYS) ==
          (IAMFISH_PAD_B | IAMFISH_PAD_X));
    game_pad_layout_stick(1000, 2000, IAMFISH_PAD_LAYOUT_PRO, &x, &y);
    CHECK(x == 1000 && y == 2000);
    game_pad_layout_stick(1000, 2000, IAMFISH_PAD_LAYOUT_JOYCON_RIGHT_SIDEWAYS, &x, &y);
    CHECK(x == 2000 && y == -1000);
    game_pad_layout_stick(-40000, 40000, IAMFISH_PAD_LAYOUT_PRO, &x, &y);
    CHECK(x == -32767 && y == 32767);
    memset(&g_raw, 0, sizeof(g_raw));
    g_raw.buttons = IAMFISH_RAW_R | IAMFISH_RAW_RIGHT_SL;
    g_raw.connected = 1;
    g_raw.layout = IAMFISH_PAD_LAYOUT_JOYCON_RIGHT_VERTICAL;
    game_pad_layout_apply(&g_raw, &s);
    CHECK(s.connected == 1 && s.buttons == (IAMFISH_PAD_R | IAMFISH_PAD_SL));
}

static void test_pad_abi(void) {
    IamFishPadState s;
    game_pad_abi_install(NULL, NULL);
    CHECK(iamfish_pad_read(0, &s) == -1);
    CHECK(iamfish_pad_rumble(0, 0.5f, 0.5f) == -1);
    game_pad_abi_install(fake_source, fake_sink);
    memset(&g_raw, 0, sizeof(g_raw));
    g_raw.connected = 1;
    g_raw.buttons = IAMFISH_RAW_B;
    CHECK(iamfish_pad_read(0, &s) == 0 && s.buttons == IAMFISH_PAD_B && s.connected == 1);
    CHECK(iamfish_pad_read(1, &s) == -1);
    CHECK(iamfish_pad_read(-1, &s) == -1);
    CHECK(iamfish_pad_read(IAMFISH_PAD_MAX_PLAYERS, &s) == -1);
    CHECK(iamfish_pad_read(0, NULL) == -1);
    g_raw.connected = 0;
    CHECK(iamfish_pad_read(0, &s) == -1);
    CHECK(iamfish_pad_rumble(0, 2.0f, -1.0f) == 0);
    CHECK(g_last_low == 1.0f && g_last_high == 0.0f);
    CHECK(iamfish_pad_rumble(0, __builtin_nanf(""), 0.25f) == 0);
    CHECK(g_last_low == 0.0f && g_last_high == 0.25f);
    CHECK(iamfish_pad_rumble(9, 0.1f, 0.1f) == -1);
    CHECK(g_rumble_low_count == 2);
    CHECK(g_source_calls > 0);
    game_pad_abi_install(NULL, NULL);
}

static void test_android_convert(void) {
    IamFishPadState s;
    IamFishAndroidPad a;
    memset(&s, 0, sizeof(s));
    s.connected = 1;
    s.buttons = IAMFISH_PAD_B | IAMFISH_PAD_UP | IAMFISH_PAD_ZL;
    s.left_x = 32767;
    s.left_y = 32767;
    s.right_y = -16384;
    game_pad_android_convert(&s, &a);
    /* B is keycode A (slot 0), UP is DPAD_UP (slot 12), ZL is also keycode L2 (slot 6). */
    CHECK(a.pressed_keycodes_mask == ((1u << 0) | (1u << 6) | (1u << 12)));
    CHECK(IAMFISH_ANDROID_KEY_SLOTS_CODES[0] == 96);
    CHECK(IAMFISH_ANDROID_KEY_SLOTS_CODES[12] == 19);
    CHECK(a.axis_x == 1.0f && a.axis_y == -1.0f);
    CHECK(a.axis_rz > 0.49f && a.axis_rz < 0.51f);
    CHECK(a.axis_ltrigger == 1.0f && a.axis_rtrigger == 0.0f);
    s.connected = 0;
    game_pad_android_convert(&s, &a);
    CHECK(a.pressed_keycodes_mask == 0 && a.axis_x == 0.0f && a.axis_ltrigger == 0.0f);
}

static void test_audio_ring(void) {
    int16_t storage[4 * 2];
    int16_t frames[6 * 2];
    int16_t out[8 * 2];
    GameAudioRing ring;
    size_t i;
    for (i = 0; i < sizeof(frames) / sizeof(frames[0]); i++) {
        frames[i] = (int16_t)(i + 1);
    }
    CHECK(game_audio_format_supported(48000, 2, 16) == 0);
    CHECK(game_audio_format_supported(44100, 2, 16) == -1);
    CHECK(game_audio_format_supported(48000, 1, 16) == -1);
    CHECK(game_audio_format_supported(48000, 2, 24) == -1);
    CHECK(game_audio_ring_init(&ring, NULL, 4) == -1);
    CHECK(game_audio_ring_init(&ring, storage, 0) == -1);
    CHECK(game_audio_ring_init(&ring, storage, 4) == 0);
    CHECK(game_audio_ring_write(&ring, frames, 6) == 3);
    CHECK(ring.dropped_frames == 3);
    CHECK(game_audio_ring_available(&ring) == 3);
    CHECK(game_audio_ring_read(&ring, out, 2) == 2);
    CHECK(out[0] == 1 && out[1] == 2 && out[2] == 3 && out[3] == 4);
    CHECK(game_audio_ring_write(&ring, frames, 2) == 2);
    CHECK(game_audio_ring_read(&ring, out, 8) == 3);
    CHECK(out[0] == 5 && out[1] == 6 && out[2] == 1 && out[3] == 2);
    CHECK(out[4] == 3 && out[5] == 4 && out[6] == 0 && out[15] == 0);
    CHECK(ring.underrun_frames == 5);
    CHECK(game_audio_ring_available(&ring) == 0);
}

static void test_audio_ring_wraps_with_second_copy(void) {
    int16_t storage[5 * 2];
    int16_t frames[3 * 2];
    int16_t out[3 * 2];
    GameAudioRing ring;
    game_audio_ring_init(&ring, storage, 5);
    for (size_t i = 0; i < 6; i++) {
        frames[i] = (int16_t)(100 + i);
    }
    CHECK(game_audio_ring_write(&ring, frames, 3) == 3);
    CHECK(game_audio_ring_read(&ring, out, 2) == 2);
    CHECK(game_audio_ring_write(&ring, frames, 3) == 3);
    CHECK(game_audio_ring_read(&ring, out, 3) == 3);
    CHECK(out[0] == 104 && out[1] == 105 && out[2] == 100 && out[3] == 101 && out[4] == 102 && out[5] == 103);
    CHECK(ring.dropped_frames == 0);
}

/* A filesystem that keeps everything in memory and refuses to replace an existing file on rename. */
typedef struct {
    char names[16][64];
    unsigned char data[16][512];
    size_t lengths[16];
    int used[16];
} MemFs;

static MemFs g_mem;
static int g_fail_rename_at = 0;
static int g_renames = 0;

static int mem_index(const char *path) {
    for (int i = 0; i < 16; i++) {
        if (g_mem.used[i] && strcmp(g_mem.names[i], path) == 0) {
            return i;
        }
    }
    return -1;
}

static int mem_slot(const char *path) {
    int found = mem_index(path);
    if (found >= 0) {
        return found;
    }
    for (int i = 0; i < 16; i++) {
        if (!g_mem.used[i]) {
            snprintf(g_mem.names[i], sizeof(g_mem.names[i]), "%s", path);
            g_mem.used[i] = 1;
            return i;
        }
    }
    return -1;
}

static int mem_exists(const char *path) { return mem_index(path) >= 0; }
static int mem_mkdir(const char *path) { (void)path; return 0; }

static int mem_write(const char *path, const void *data, size_t length) {
    int slot;
    if (length > sizeof(g_mem.data[0])) {
        return -1;
    }
    slot = mem_slot(path);
    if (slot < 0) {
        return -1;
    }
    memcpy(g_mem.data[slot], data, length);
    g_mem.lengths[slot] = length;
    return 0;
}

static long mem_read(const char *path, void *buffer, size_t capacity) {
    int slot = mem_index(path);
    if (slot < 0 || g_mem.lengths[slot] > capacity) {
        return -1;
    }
    memcpy(buffer, g_mem.data[slot], g_mem.lengths[slot]);
    return (long)g_mem.lengths[slot];
}

static int mem_rename(const char *from, const char *to) {
    int source = mem_index(from);
    int target;
    g_renames++;
    if (g_fail_rename_at != 0 && g_renames == g_fail_rename_at) {
        return -1;
    }
    if (source < 0 || mem_exists(to)) {
        return -1;
    }
    target = mem_slot(to);
    if (target < 0) {
        return -1;
    }
    memcpy(g_mem.data[target], g_mem.data[source], g_mem.lengths[source]);
    g_mem.lengths[target] = g_mem.lengths[source];
    g_mem.used[source] = 0;
    return 0;
}

static int mem_remove(const char *path) {
    int slot = mem_index(path);
    if (slot < 0) {
        return -1;
    }
    g_mem.used[slot] = 0;
    return 0;
}

static const GameSaveFs MEM_FS = { mem_exists, mem_mkdir, mem_write, mem_read, mem_rename, mem_remove };

static void reset_mem(void) {
    memset(&g_mem, 0, sizeof(g_mem));
    g_fail_rename_at = 0;
    g_renames = 0;
}

static void test_save_names_and_paths(void) {
    char path[GAME_SAVE_PATH_MAX];
    CHECK(game_save_validate_name("_SaveData_0.sav") == 0);
    CHECK(game_save_validate_name("../x") == -1);
    CHECK(game_save_validate_name("a..b") == -1);
    CHECK(game_save_validate_name("/etc") == -1);
    CHECK(game_save_validate_name("a\\b") == -1);
    CHECK(game_save_validate_name(".hidden") == -1);
    CHECK(game_save_validate_name("") == -1);
    CHECK(game_save_validate_name(NULL) == -1);
    CHECK(game_save_build_path("sdmc:/switch/iamfish", "slot.sav", ".tmp", path, sizeof(path)) == 0);
    CHECK(strcmp(path, "sdmc:/switch/iamfish/saves/slot.sav.tmp") == 0);
    CHECK(game_save_build_path("r", "n", "", path, 3) == -1);
}

static void test_save_round_trip_and_recovery(void) {
    char buffer[64];
    const char *first = "first";
    const char *second = "second!";
    reset_mem();
    CHECK(game_save_exists(&MEM_FS, "root", "s.sav") == 0);
    CHECK(game_save_commit(&MEM_FS, "root", "s.sav", first, 5) == 0);
    CHECK(game_save_exists(&MEM_FS, "root", "s.sav") == 1);
    CHECK(game_save_commit(&MEM_FS, "root", "s.sav", second, 7) == 0);
    CHECK(game_save_load(&MEM_FS, "root", "s.sav", buffer, sizeof(buffer)) == 7);
    CHECK(memcmp(buffer, second, 7) == 0);
    CHECK(!mem_exists("root/saves/s.sav.tmp"));
    CHECK(!mem_exists("root/saves/s.sav.bak"));
    /* Interrupted between the two renames: only the backup is left, and load restores it. */
    reset_mem();
    CHECK(game_save_commit(&MEM_FS, "root", "s.sav", first, 5) == 0);
    CHECK(mem_rename("root/saves/s.sav", "root/saves/s.sav.bak") == 0);
    CHECK(game_save_exists(&MEM_FS, "root", "s.sav") == 1);
    CHECK(game_save_load(&MEM_FS, "root", "s.sav", buffer, sizeof(buffer)) == 5);
    CHECK(memcmp(buffer, first, 5) == 0);
    CHECK(!mem_exists("root/saves/s.sav.bak"));
}

static void test_save_failed_publish_restores_old_save(void) {
    char buffer[64];
    reset_mem();
    CHECK(game_save_commit(&MEM_FS, "root", "s.sav", "old", 3) == 0);
    g_fail_rename_at = 3; /* move aside is rename 2, publish is rename 3 */
    CHECK(game_save_commit(&MEM_FS, "root", "s.sav", "newer", 5) == -1);
    CHECK(game_save_load(&MEM_FS, "root", "s.sav", buffer, sizeof(buffer)) == 3);
    CHECK(memcmp(buffer, "old", 3) == 0);
    CHECK(!mem_exists("root/saves/s.sav.tmp"));
}

static void test_save_stale_backup_is_replaced(void) {
    char buffer[16];
    reset_mem();
    CHECK(game_save_commit(&MEM_FS, "root", "s.sav", "one", 3) == 0);
    CHECK(mem_write("root/saves/s.sav.bak", "zzz", 3) == 0);
    CHECK(game_save_commit(&MEM_FS, "root", "s.sav", "two", 3) == 0);
    CHECK(game_save_load(&MEM_FS, "root", "s.sav", buffer, sizeof(buffer)) == 3);
    CHECK(memcmp(buffer, "two", 3) == 0);
    CHECK(!mem_exists("root/saves/s.sav.bak"));
}

static void test_save_remove_clears_all_copies(void) {
    reset_mem();
    CHECK(game_save_commit(&MEM_FS, "root", "r.sav", "data", 4) == 0);
    CHECK(mem_rename("root/saves/r.sav", "root/saves/r.sav.bak") == 0);
    CHECK(game_save_exists(&MEM_FS, "root", "r.sav") == 1);
    CHECK(game_save_remove(&MEM_FS, "root", "r.sav") == 0);
    CHECK(game_save_exists(&MEM_FS, "root", "r.sav") == 0);
    CHECK(!mem_exists("root/saves/r.sav.bak"));
    CHECK(game_save_remove(&MEM_FS, "root", "r.sav") == 0);
    CHECK(game_save_remove(&MEM_FS, "root", "../escape.sav") == -1);
    CHECK(game_save_remove(NULL, "root", "r.sav") == -1);
}

static void test_save_real_filesystem(void) {
    char root[] = "/tmp/iamfish_game_host_XXXXXX";
    char buffer[32];
    const GameSaveFs *fs = game_save_stdio_fs();
    CHECK(mkdtemp(root) != NULL);
    CHECK(game_save_commit(fs, root, "slot.sav", "payload", 7) == 0);
    CHECK(game_save_commit(fs, root, "slot.sav", "replaced", 8) == 0);
    CHECK(game_save_load(fs, root, "slot.sav", buffer, sizeof(buffer)) == 8);
    CHECK(memcmp(buffer, "replaced", 8) == 0);
    CHECK(game_save_load(fs, root, "slot.sav", buffer, 4) == -1);
    CHECK(game_save_load(fs, root, "missing.sav", buffer, sizeof(buffer)) == -1);
    CHECK(game_save_exists(fs, root, "slot.sav") == 1);
    CHECK(game_save_exists(fs, root, "../x") == -1);
    {
        char path[GAME_SAVE_PATH_MAX];
        game_save_build_path(root, "slot.sav", "", path, sizeof(path));
        remove(path);
        snprintf(path, sizeof(path), "%s/saves", root);
        rmdir(path);
        rmdir(root);
    }
}

static void test_abi_names_reject_traversal(void) {
    CHECK(iamfish_save_exists("../x") == -1);
}

int main(void) {
    test_display();
    test_egl_state();
    test_egl_binding_moves_between_threads();
    test_pad_layout();
    test_pad_abi();
    test_android_convert();
    test_audio_ring();
    test_audio_ring_wraps_with_second_copy();
    test_save_names_and_paths();
    test_save_round_trip_and_recovery();
    test_save_failed_publish_restores_old_save();
    test_save_stale_backup_is_replaced();
    test_save_remove_clears_all_copies();
    test_save_real_filesystem();
    test_abi_names_reject_traversal();
    printf("game host checks: %d, failures: %d\n", g_checks, g_failures);
    return g_failures == 0 ? 0 : 1;
}

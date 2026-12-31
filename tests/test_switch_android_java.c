/* Host checks for the Java classes the Switch layer imitates: references, arguments, exceptions,
 * preferences, controller events, message queues and the calls back into Unity. */
#include <fcntl.h>
#include <errno.h>
#include <pthread.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

#include "android_boot.h"
#include "android_input.h"
#include "android_java.h"
#include "android_java_proxy.h"
#include "android_jni_calls.h"
#include "android_package.h"
#include "android_memory_meter.h"
#include "android_parts.h"
#include "android_read_cache.h"
#include "android_read_heads.h"
#include "android_read_meter.h"
#include "android_system_files.h"
#include "game_bridge.h"

#define POOL_SIZE 8192
#define BRIDGE "bitter/jnibridge/JNIBridge"
#define INVOKE "(JLjava/lang/Class;Ljava/lang/reflect/Method;[Ljava/lang/Object;)Ljava/lang/Object;"
#define SLOT_FROM_REFLECTED_METHOD 7
#define SLOT_GET_OBJECT_ELEMENT 173
#define PREFERENCES "Landroid/content/SharedPreferences;"
#define EDITOR "Landroid/content/SharedPreferences$Editor;"

static int failures = 0;
static volatile int messages = 0;
static volatile int frames = 0;
static volatile jlong frame_time = 0;

#define CHECK(condition)                                                    \
    do {                                                                    \
        if (!(condition)) {                                                 \
            fprintf(stderr, "FAIL %s:%d: %s\n", __FILE__, __LINE__, #condition); \
            failures++;                                                     \
        }                                                                   \
    } while (0)

static jmethodID method(const char *name, const char *signature)
{
    const android_served_method *found = android_jni_find_method(NULL, name, signature);
    CHECK(found != NULL);
    return (jmethodID)found;
}

static void *slot(int index)
{
    return ((void *const *)*android_jni_env())[index];
}

static void test_references(void)
{
    jobject list = android_jni_new_object_list("java/util/ArrayList", 0);
    jobject item = android_jni_new_object("java/lang/String", "item");
    android_jni_list_add(list, item);
    android_jni_release(item);
    CHECK(strcmp(android_jni_object_text(item), "item") == 0); /* the list still holds it */
    android_jni_release(list);
    CHECK(android_jni_object_text(item) == NULL);
}

static void test_local_frames(void)
{
    int round = 0;
    jobject kept = NULL;
    for (round = 0; round < 3 * POOL_SIZE; round++) {
        android_jni_push_frame();
        CHECK(android_jni_local(android_jni_new_object("java/lang/Long", "1")) != NULL);
        android_jni_pop_frame(NULL);
    }
    android_jni_push_frame();
    kept = android_jni_local(android_jni_new_object("java/lang/String", "kept"));
    android_jni_delete_local(android_jni_local(android_jni_new_object("java/lang/String", "gone")));
    kept = android_jni_pop_frame(kept);
    CHECK(strcmp(android_jni_object_text(kept), "kept") == 0);
    android_jni_release(kept);
    CHECK(android_jni_object_text(kept) == NULL);
}

static void test_exceptions_and_long(void)
{
    jobject number = java_boxed_long(9007199254740993LL); /* a double cannot hold it */
    CHECK(android_jni_CallLongMethod(android_jni_env(), number, method("longValue", "()J")) == 9007199254740993LL);
    android_jni_release(number);
}

/* As android.net.Uri does it on a phone: Unity asks for this before it stores or reads any preference. */
static int encodes_to(const char *text, const char *wanted)
{
    const android_served_method *encode = android_jni_find_method(NULL, "encode", "(Ljava/lang/String;)Ljava/lang/String;");
    jvalue name = {.l = android_jni_new_object("java/lang/String", text)};
    return encode != NULL && encode->is_static
        && strcmp(android_jni_object_text(encode->function(NULL, &name).l), wanted) == 0;
}

static void test_preferences(void)
{
    JNIEnv *env = android_jni_env();
    char stored[256];
    jobject activity = android_boot_activity();
    jobject name = android_jni_new_object("java/lang/String", "prefs");
    jobject key = android_jni_new_object("java/lang/String", "volume");
    jobject text_key = android_jni_new_object("java/lang/String", "name");
    jobject text = android_jni_new_object("java/lang/String", "a=b\nc");
    jobject store = android_jni_CallObjectMethod(env, activity, method("getSharedPreferences", "(Ljava/lang/String;I)" PREFERENCES), name, 0);
    jobject editor = android_jni_CallObjectMethod(env, store, method("edit", "()" EDITOR));
    CHECK(android_jni_CallIntMethod(env, store, method("getInt", "(Ljava/lang/String;I)I"), key, 7) == 7);
    android_jni_CallObjectMethod(env, editor, method("putInt", "(Ljava/lang/String;I)" EDITOR), key, -42);
    android_jni_CallObjectMethod(env, editor, method("putString", "(Ljava/lang/String;Ljava/lang/String;)" EDITOR), text_key, text);
    CHECK(android_jni_CallBooleanMethod(env, editor, method("commit", "()Z")));
    CHECK(iamfish_save_read("playerprefs.txt", stored, sizeof stored) > 0);
    CHECK(android_jni_CallIntMethod(env, store, method("getInt", "(Ljava/lang/String;I)I"), key, 7) == -42);
    CHECK(strcmp(android_jni_object_text(android_jni_CallObjectMethod(
              env, store, method("getString", "(Ljava/lang/String;Ljava/lang/String;)Ljava/lang/String;"), text_key, key)), "a=b\nc") == 0);
    CHECK(encodes_to("iamfish.tilt_1", "iamfish.tilt_1"));
    CHECK(encodes_to("a b/\xC3\xA9%\n", "a%20b%2F%C3%A9%25%0A"));
}

static int key_events = 0;
static int motion_events = 0;

static void count_event(jobject event)
{
    int is_key = strcmp(android_jni_object_class(event), "android/view/KeyEvent") == 0;
    key_events += is_key;
    motion_events += !is_key;
}

static void test_input(void)
{
    IamFishAndroidPad idle = {0};
    IamFishAndroidPad pressed = {0};
    android_input_send_changes(&idle, &idle, 1, count_event);
    CHECK(key_events == 0 && motion_events == 0);
    pressed.pressed_keycodes_mask = 1;
    pressed.axis_x = 0.5f;
    android_input_send_changes(&idle, &pressed, 2, count_event);
    CHECK(key_events == 1 && motion_events == 1);
}

/* Unity reads the axes from this list, keeps those of a joystick, and leaves every other stick at zero. */
static void test_controller_lists_its_axes(void)
{
    static const jint EXPECTED[] = {0, 1, 11, 14, 15, 16, 17, 18};
    JNIEnv *env = android_jni_env();
    jobject device = android_jni_new_object("android/view/InputDevice", "pad");
    jobject list = android_jni_CallObjectMethod(env, device, method("getMotionRanges", "()Ljava/util/List;"));
    jobject each = android_jni_CallObjectMethod(env, list, method("iterator", "()Ljava/util/Iterator;"));
    size_t count = 0;
    while (android_jni_CallBooleanMethod(env, each, method("hasNext", "()Z"))) {
        jobject range = android_jni_CallObjectMethod(env, each, method("next", "()Ljava/lang/Object;"));
        CHECK(strcmp(android_jni_object_class(range), "android/view/InputDevice$MotionRange") == 0);
        CHECK(android_jni_CallIntMethod(env, range, method("getAxis", "()I")) == EXPECTED[count]);
        CHECK((android_jni_CallIntMethod(env, range, method("getSource", "()I")) & 0x10) != 0);
        count++;
    }
    CHECK(count == 8);
    CHECK(android_jni_CallObjectMethod(env, device, method("getMotionRange", "(I)Landroid/view/InputDevice$MotionRange;"), 12) == NULL);
}

static void test_package_text(void)
{
    android_package package = {0};
    android_package_parse("version_code=3\nunknown=1\nversion_name=1.1.1\nbuild_id=abc-1\n", &package);
    CHECK(package.version_code == 3);
    CHECK(strcmp(package.version_name, "1.1.1") == 0 && strcmp(package.build_id, "abc-1") == 0);
}

/* Without arguments.txt Unity must see an intent with no extras; with a key it asks for the text of the bundle. */
static void test_player_arguments(void)
{
    JNIEnv *env = android_jni_env();
    jobject key = android_jni_new_object("java/lang/String", "unity");
    jobject fallback = android_jni_new_object("java/lang/String", "none");
    jobject bundle = android_jni_new_object("android/os/Bundle", NULL);
    jobject intent = android_jni_CallObjectMethod(env, android_boot_activity(), method("getIntent", "()Landroid/content/Intent;"));
    jobject text = NULL;
    CHECK(intent != NULL);
    CHECK(android_jni_CallObjectMethod(env, intent, method("getExtras", "()Landroid/os/Bundle;")) == NULL);
    text = android_jni_CallObjectMethod(env, bundle, method("getString", "(Ljava/lang/String;Ljava/lang/String;)Ljava/lang/String;"), key, fallback);
    CHECK(strcmp(android_jni_object_text(text), "") == 0);
}

static void write_piece(const char *root, const char *name, const char *text)
{
    char path[160];
    FILE *file = NULL;
    snprintf(path, sizeof path, "%s/%s", root, name);
    file = fopen(path, "wb");
    CHECK(file != NULL && fwrite(text, 1, strlen(text), file) == strlen(text) && fclose(file) == 0);
}

static void test_read_meter(const char *root)
{
    char path[256];
    char text[8];
    int file = -1;
    android_read_totals totals;
    snprintf(path, sizeof path, "%s/a.obb.part000", root);
    file = open(path, O_RDONLY);
    (void)android_read_meter_take();
    CHECK(android_read(file, text, sizeof text) == 5);
    CHECK(android_read(-1, text, sizeof text) == -1 && errno == EBADF);
    totals = android_read_meter_take();
    CHECK(totals.bytes == 5 && totals.reads == 2 && totals.nanoseconds > 0);
    CHECK(android_read_meter_take().reads == 0);
    close(file);
}

static void test_file_in_pieces(void)
{
    char root[] = "/tmp/iamfish-parts-XXXXXX";
    char path[128];
    char mapped[256];
    char text[32] = "";
    android_parts parts;
    CHECK(mkdtemp(root) != NULL);
    snprintf(path, sizeof path, "%s/a.obb", root);
    CHECK(android_parts_open(&parts, path) == -1);
    write_piece(root, "a.obb.part000", "01234");
    write_piece(root, "a.obb.part001", "56789");
    write_piece(root, "a.obb.part002", "xy");
    CHECK(android_locate_file(path, mapped, sizeof mapped) == 0);
    CHECK(strncmp(mapped, "parts:", 6) == 0 && strcmp(mapped + 6, path) == 0);
    CHECK(android_parts_size(path) == 12);
    CHECK(android_parts_open(&parts, path) == 0);
    CHECK(android_parts_seek(&parts, 3, SEEK_SET) == 3);
    CHECK(android_parts_read(&parts, text, 8) == 8 && memcmp(text, "3456789x", 8) == 0);
    CHECK(android_parts_read(&parts, text, 8) == 1 && text[0] == 'y');
    CHECK(android_parts_read(&parts, text, 8) == 0);
    test_read_meter(root);
    CHECK(android_parts_seek(&parts, -2, SEEK_END) == 10);
    CHECK(android_parts_seek(&parts, -20, SEEK_CUR) == -1);
    android_parts_close(&parts);
    CHECK(android_parts_open(&parts, path) == 0 && android_parts_size(path) == 12);
    CHECK(android_locate_file(path, mapped, sizeof mapped) == 0 && strncmp(mapped, "parts:", 6) == 0);
    android_archives_forget();
    write_piece(root, "a.obb.part001", "56"); /* the copy to the card stopped half way */
    CHECK(android_parts_open(&parts, path) == -1);
    write_piece(root, "a.obb", "whole");
    CHECK(android_locate_file(path, mapped, sizeof mapped) == 0 && strcmp(mapped, path) == 0);
    android_read_ahead_path(mapped, sizeof mapped);
    CHECK(strncmp(mapped, "parts:", 6) == 0 && strcmp(mapped + 6, path) == 0);
    snprintf(mapped, sizeof mapped, "%s/a.txt", root);
    android_read_ahead_path(mapped, sizeof mapped);
    CHECK(strncmp(mapped, "parts:", 6) != 0);
    CHECK(android_parts_size(path) == 5 && android_parts_open(&parts, path) == 0);
    CHECK(android_parts_read(&parts, text, 32) == 5 && memcmp(text, "whole", 5) == 0);
    android_parts_close(&parts);
    CHECK(android_locate_file(path, mapped, sizeof mapped) == 0 && strcmp(mapped, path) == 0);
    android_archives_forget();
}

/* What is freed leaves the count exactly, also when the size class changes on the way. */
static void test_memory_meter(void)
{
    android_memory_totals before = android_memory_meter_now();
    android_memory_totals now;
    char *memory = android_counted_malloc(100);
    char *other = android_counted_calloc(3, 40000);
    void *aligned = android_counted_memalign(4096, 5000);
    memory = android_counted_realloc(memory, 3u << 20);
    now = android_memory_meter_now();
    CHECK(now.large - before.large >= 3u << 20 && now.medium - before.medium >= 120000);
    CHECK(now.small - before.small >= 5000 && now.small - before.small < 20000);
    CHECK(((uintptr_t)aligned & 4095) == 0 && other[119999] == 0);
    android_counted_free(memory);
    android_counted_free(other);
    android_counted_free(aligned);
    android_counted_free(NULL);
    now = android_memory_meter_now();
    CHECK(now.small == before.small && now.medium == before.medium && now.large == before.large);
}

/* The engine opens the same archive for almost every asset: only the first time may cost a request to the card. */
static void test_archive_opens_once(void)
{
    char root[] = "/tmp/iamfish-once-XXXXXX";
    char path[128];
    char text[64] = "";
    android_parts first;
    android_parts second;
    CHECK(mkdtemp(root) != NULL);
    snprintf(path, sizeof path, "%s/c.apk", root);
    write_piece(root, "c.apk", "0123456789012345678901234567890123456789");
    CHECK(android_parts_open(&first, path) == 0 && remove(path) == 0);
    CHECK(android_parts_open(&second, path) == 0 && second.archive == first.archive);
    CHECK(android_parts_size(path) == 40);
    CHECK(android_parts_seek(&first, 5, SEEK_SET) == 5 && android_parts_read(&second, text, 2) == 2);
    CHECK(memcmp(text, "01", 2) == 0 && first.position == 5); /* each open file has its own place */
    (void)android_read_meter_take();
    CHECK(android_parts_read(&first, text, ANDROID_READ_HEAD_SIZE) == ANDROID_READ_HEAD_SIZE && text[0] == '5');
    CHECK(android_parts_seek(&second, 5, SEEK_SET) == 5);
    text[0] = '?';
    CHECK(android_parts_read(&second, text, ANDROID_READ_HEAD_SIZE) == ANDROID_READ_HEAD_SIZE);
    CHECK(text[0] == '5' && text[29] == '4' && second.position == 35);
    CHECK(android_parts_read(&second, text, ANDROID_READ_HEAD_SIZE) == 5); /* the end cuts it: not kept */
    CHECK(!android_read_head_get(second.archive->number, 35, text));
    android_archives_forget();
}

typedef struct {
    const char *path;
    const unsigned char *all;
    int size;
    unsigned seed;
    int wrong;
} Reader;

static void *read_at_random(void *context)
{
    Reader *reader = context;
    unsigned char *got = malloc(100000);
    android_parts parts;
    reader->wrong = got == NULL || android_parts_open(&parts, reader->path) != 0;
    for (int round = 0; round < 3000 && !reader->wrong; round++) {
        size_t size = 0;
        int64_t position = parts.position;
        ssize_t count = 0;
        reader->seed = reader->seed * 1103515245u + 12345u;
        size = (reader->seed >> 8) % 100000u;
        if (round % 5 == 0) {
            position = android_parts_seek(&parts, (reader->seed >> 4) % reader->size, SEEK_SET);
        }
        count = android_parts_read(&parts, got, size);
        reader->wrong = count < 0 || memcmp(got, reader->all + position, (size_t)count) != 0;
    }
    android_parts_close(&parts);
    free(got);
    return NULL;
}

/* The engine reads one archive from several threads, each with its own open file. */
static void check_threads(const char *path, const unsigned char *all, int size)
{
    enum { THREADS = 12 }; /* more than there are blocks */
    pthread_t threads[THREADS];
    Reader readers[THREADS];
    for (int i = 0; i < THREADS; i++) {
        readers[i] = (Reader){path, all, size, (unsigned)i + 7u, 0};
        CHECK(pthread_create(&threads[i], NULL, read_at_random, &readers[i]) == 0);
    }
    for (int i = 0; i < THREADS; i++) {
        CHECK(pthread_join(threads[i], NULL) == 0 && !readers[i].wrong);
    }
}

/* Reads of all sizes at all places, in pieces and whole, give the bytes of the file. */
static void test_read_ahead(void)
{
    enum { PIECE = 700001, SIZE = 1500000 };
    char root[] = "/tmp/iamfish-ahead-XXXXXX";
    char path[128];
    char name[160];
    unsigned char *all = malloc(SIZE);
    unsigned char *got = malloc(SIZE);
    android_parts parts;
    unsigned seed = 1;
    CHECK(mkdtemp(root) != NULL && all != NULL && got != NULL);
    for (int i = 0; i < SIZE; i++) {
        all[i] = (unsigned char)((i * 2654435761u) >> 24);
    }
    snprintf(path, sizeof path, "%s/b.obb", root);
    for (int whole = 0; whole < 2; whole++) {
        for (int start = 0, piece = 0; start < SIZE; start += whole ? SIZE : PIECE, piece++) {
            size_t length = whole || start + PIECE > SIZE ? (size_t)(SIZE - start) : PIECE;
            FILE *file = NULL;
            snprintf(name, sizeof name, whole ? "%s" : "%s.part%03d", path, piece);
            file = fopen(name, "wb");
            CHECK(file != NULL && fwrite(all + start, 1, length, file) == length && fclose(file) == 0);
        }
        CHECK(android_parts_open(&parts, path) == 0 && parts.archive->count == (whole ? 1 : 3));
        for (int round = 0; round < 4000; round++) {
            size_t size = 0;
            size_t left = 0;
            seed = seed * 1103515245u + 12345u;
            size = (seed >> 8) % (round % 50 == 0 ? 900000u : 20000u);
            if (round % 7 == 0) {
                CHECK(android_parts_seek(&parts, (seed >> 4) % SIZE, SEEK_SET) >= 0);
            }
            left = (size_t)(SIZE - parts.position);
            left = size < left ? size : left;
            {
                int64_t position = parts.position;
                CHECK(android_parts_read(&parts, got, size) == (ssize_t)left);
                CHECK(memcmp(got, all + position, left) == 0 && parts.position == position + (int64_t)left);
            }
        }
        android_parts_close(&parts);
        check_threads(path, all, SIZE);
        android_archives_forget();
    }
    CHECK(android_read_cache_block(0) == ANDROID_READ_CACHE_FIRST);
    CHECK(android_read_cache_block(1) == 2 * ANDROID_READ_CACHE_FIRST);
    CHECK(android_read_cache_block(1000) == ANDROID_READ_CACHE_MOST);
    free(all);
    free(got);
}

static void test_system_files(void)
{
    char root[] = "/tmp/iamfish-system-XXXXXX";
    char path[128];
    char text[256] = "";
    FILE *file = NULL;
    CHECK(mkdtemp(root) != NULL);
    CHECK(android_system_files_write(root, 2048, 1024) == 0);
    snprintf(path, sizeof path, "%s/system/proc/meminfo", root);
    file = fopen(path, "rb");
    CHECK(file != NULL && fread(text, 1, sizeof text - 1, file) > 0);
    CHECK(strstr(text, "MemTotal:       2 kB") != NULL && strstr(text, "MemFree:        1 kB") != NULL);
    if (file != NULL) {
        fclose(file);
    }
}

/* Stands for the native side: recognises the method as Unity does and reads its argument. */
static jobject fake_invoke(JNIEnv *env, jobject self, jlong target, jclass interface_class, jobject reflected, jobject arguments)
{
    jmethodID id = ((jmethodID (*)(JNIEnv *, jobject))slot(SLOT_FROM_REFLECTED_METHOD))(env, reflected);
    jobject argument = ((jobject (*)(JNIEnv *, jobject, jsize))slot(SLOT_GET_OBJECT_ELEMENT))(env, arguments, 0);
    (void)self;
    CHECK(target == 0x77);
    if (id == method("handleMessage", "(Landroid/os/Message;)Z")) {
        CHECK(interface_class == android_jni_find_class("android/os/Handler$Callback"));
        CHECK(android_jni_GetIntField(env, argument, (jfieldID)android_jni_find_field("what", "I")) == 5);
        messages++;
    }
    if (id == method("doFrame", "(J)V")) {
        frame_time = android_jni_CallLongMethod(env, argument, method("longValue", "()J"));
        frames++;
    }
    return NULL;
}

static void wait_for(volatile int *counter)
{
    int tries = 0;
    while (*counter == 0 && tries++ < 2000) {
        usleep(1000);
    }
    CHECK(*counter == 1);
}

static void test_message_queue(void)
{
    static const JNINativeMethod natives[] = {{"invoke", INVOKE, (void *)fake_invoke}};
    JNIEnv *env = android_jni_env();
    jclass bridge = android_jni_find_class(BRIDGE);
    jobject name = android_jni_new_object("java/lang/String", "worker");
    jobject proxy = NULL;
    jobject thread = NULL;
    jobject looper = NULL;
    jobject handler = NULL;
    jobject message = NULL;
    jobject choreographer = NULL;
    android_jni_register(BRIDGE, natives, 1);
    proxy = android_jni_CallObjectMethod(env, bridge, method("newInterfaceProxy", "(J[Ljava/lang/Class;)Ljava/lang/Object;"), (jlong)0x77, NULL);
    thread = android_jni_NewObject(env, android_jni_find_class("android/os/HandlerThread"), method("<init>", "(Ljava/lang/String;)V"), name);
    android_jni_CallVoidMethod(env, thread, method("start", "()V"));
    looper = android_jni_CallObjectMethod(env, thread, method("getLooper", "()Landroid/os/Looper;"));
    handler = android_jni_NewObject(env, android_jni_find_class("android/os/Handler"),
                                    method("<init>", "(Landroid/os/Looper;Landroid/os/Handler$Callback;)V"), looper, proxy);
    message = android_jni_CallObjectMethod(env, handler, method("obtainMessage", "(I)Landroid/os/Message;"), 5);
    android_jni_CallVoidMethod(env, message, method("sendToTarget", "()V"));
    wait_for(&messages);
    choreographer = android_jni_CallObjectMethod(env, bridge, method("getInstance", "()Landroid/view/Choreographer;"));
    android_jni_CallVoidMethod(env, choreographer, method("postFrameCallback", "(Landroid/view/Choreographer$FrameCallback;)V"), proxy);
    wait_for(&frames);
    CHECK(frame_time > 0);
    android_jni_CallVoidMethod(env, looper, method("quit", "()V"));
    android_jni_CallVoidMethod(env, thread, method("join", "()V"));
    CHECK(!android_jni_CallBooleanMethod(env, thread, method("isAlive", "()Z")));
    android_jni_CallVoidMethod(env, bridge, method("disableInterfaceProxy", "(Ljava/lang/Object;)V"), proxy);
    android_java_call_back(proxy, &(android_callback){"java/lang/Runnable", "run", "()V"}, NULL); /* would fail on target */
}

#define DEVICE "org/fmod/FMODAudioDevice"
extern volatile int heard_blocks;
extern volatile int heard_last;

static jint fake_get_info(JNIEnv *env, jobject device, jint what)
{
    static const jint ANSWERS[] = {48000, 256, 4, 1};
    (void)env;
    (void)device;
    return ANSWERS[what];
}

static jint fake_process(JNIEnv *env, jobject device, jobject buffer)
{
    typedef int16_t *(*address_fn)(JNIEnv *, jobject);
    address_fn address = (address_fn)((void *const *)*env)[230]; /* GetDirectBufferAddress */
    (void)device;
    address(env, buffer)[256 * 2 - 1] = 77;
    return 0;
}

static jmethodID device_method(const char *name, const char *signature)
{
    const android_served_method *found = android_jni_find_method(DEVICE, name, signature);
    CHECK(found != NULL);
    return (jmethodID)found;
}

static void test_audio_device(void)
{
    JNIEnv *env = android_jni_env();
    JNINativeMethod natives[] = {{"fmodGetInfo", "(I)I", (void *)fake_get_info}, {"fmodProcess", "(Ljava/nio/ByteBuffer;)I", (void *)fake_process}};
    jobject device = android_jni_NewObject(env, android_jni_find_class(DEVICE), device_method("<init>", "()V"));
    CHECK(device_method("start", "()V") != method("start", "()V")); /* HandlerThread has a start of its own */
    android_jni_CallVoidMethod(env, device, device_method("start", "()V")); /* no natives yet: no crash */
    CHECK(!android_jni_CallBooleanMethod(env, device, device_method("isRunning", "()Z")));
    android_jni_register(DEVICE, natives, 2);
    android_jni_CallVoidMethod(env, device, device_method("start", "()V"));
    CHECK(android_jni_CallBooleanMethod(env, device, device_method("isRunning", "()Z")));
    while (heard_blocks == 0) {
        usleep(1000);
    }
    CHECK(heard_last == 77);
    android_jni_CallVoidMethod(env, device, device_method("close", "()V"));
    CHECK(!android_jni_CallBooleanMethod(env, device, device_method("isRunning", "()Z")));
}

int main(void)
{
    android_jni_init_tables();
    test_references();
    test_local_frames();
    test_exceptions_and_long();
    test_preferences();
    test_input();
    test_controller_lists_its_axes();
    test_package_text();
    test_player_arguments();
    test_system_files();
    test_file_in_pieces();
    test_memory_meter();
    test_archive_opens_once();
    test_read_ahead();
    test_message_queue();
    test_audio_device();
    if (failures == 0) {
        puts("java host checks: all passed");
    }
    return failures != 0;
}

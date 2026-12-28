/* Host checks for the JNI table, served members, RegisterNatives and the UnityPlayer start-up
 * call. Calls go through the function slots, exactly as native code calls them. */
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#include "android_boot.h"
#include "android_jni.h"

static int failures = 0;
static int init_calls = 0;
static jobject init_context = NULL;

#define CHECK(condition)                                                    \
    do {                                                                    \
        if (!(condition)) {                                                 \
            fprintf(stderr, "FAIL %s:%d: %s\n", __FILE__, __LINE__, #condition); \
            failures++;                                                     \
        }                                                                   \
    } while (0)

#define UNITY_PLAYER "com/unity3d/player/UnityPlayer"
#define INIT_JNI_SIGNATURE "(Landroid/content/Context;)V"
#define SLOT_GET_VERSION 4
#define SLOT_FIND_CLASS 6
#define SLOT_GET_METHOD_ID 33
#define SLOT_NEW_STRING_UTF 167
#define SLOT_GET_STRING_UTF_CHARS 169
#define SLOT_NEW_BYTE_ARRAY 176
#define SLOT_REGISTER_NATIVES 215
#define SLOT_GET_JAVA_VM 219
#define SLOT_EXCEPTION_CHECK 228
#define SLOT_GET_ENV 6
#define VM_SLOT_GET_ENV 6

typedef void *const *SlotTable;

static SlotTable table_of(JNIEnv *env)
{
    return (SlotTable)*env;
}

static void check_every_slot_is_bound(JNIEnv *env)
{
    SlotTable slots = table_of(env);
    size_t index = 0;
    for (index = 0; index < JNI_SLOT_COUNT; index++) {
        CHECK(slots[index] != NULL);
    }
}

static void check_basic_calls(JNIEnv *env)
{
    SlotTable slots = table_of(env);
    jclass unity = NULL;
    jstring text = NULL;
    CHECK(((jint (*)(JNIEnv *))slots[SLOT_GET_VERSION])(env) == JNI_VERSION_1_6);
    unity = ((jclass (*)(JNIEnv *, const char *))slots[SLOT_FIND_CLASS])(env, UNITY_PLAYER);
    CHECK(unity != NULL);
    CHECK(((jmethodID (*)(JNIEnv *, jclass, const char *, const char *))slots[SLOT_GET_METHOD_ID])(
              env, unity, "getFilesDir", "()Ljava/io/File;") != NULL);
    CHECK(((jmethodID (*)(JNIEnv *, jclass, const char *, const char *))slots[SLOT_GET_METHOD_ID])(
              env, unity, "noSuchMethod", "()V") == NULL);
    text = ((jstring (*)(JNIEnv *, const char *))slots[SLOT_NEW_STRING_UTF])(env, "abc");
    CHECK(strcmp(((const char *(*)(JNIEnv *, jstring, jboolean *))slots[SLOT_GET_STRING_UTF_CHARS])(
                     env, text, NULL), "abc") == 0);
    CHECK(((void *(*)(JNIEnv *, jsize))slots[SLOT_NEW_BYTE_ARRAY])(env, 4) == NULL);
    CHECK(((jboolean (*)(JNIEnv *))slots[SLOT_EXCEPTION_CHECK])(env) == JNI_FALSE);
}

static void check_java_vm(JNIEnv *env)
{
    SlotTable slots = table_of(env);
    JavaVM *vm = NULL;
    void *got = NULL;
    SlotTable vm_slots = NULL;
    CHECK(((jint (*)(JNIEnv *, JavaVM **))slots[SLOT_GET_JAVA_VM])(env, &vm) == JNI_OK);
    CHECK(vm == android_jni_vm());
    vm_slots = (SlotTable)*vm;
    CHECK(((jint (*)(JavaVM *, void **, jint))vm_slots[VM_SLOT_GET_ENV])(vm, &got, JNI_VERSION_1_6) == JNI_OK);
    CHECK(got == (void *)env);
    CHECK(((jint (*)(JavaVM *, void **, jint))vm_slots[VM_SLOT_GET_ENV])(vm, &got, 0x00020000) == JNI_EVERSION);
}

static int64_t fake_init_player(JNIEnv *env, jobject self, int64_t context, int64_t b, int64_t c, int64_t d)
{
    (void)env;
    (void)self;
    (void)b;
    (void)c;
    (void)d;
    init_calls++;
    init_context = (jobject)(uintptr_t)context;
    return 0;
}

static void check_boot_before_registration(void)
{
    CHECK(android_boot_init_player() != 0);
    CHECK(init_calls == 0);
}

static void register_unity_natives(JNIEnv *env)
{
    SlotTable slots = table_of(env);
    jclass unity = ((jclass (*)(JNIEnv *, const char *))slots[SLOT_FIND_CLASS])(env, UNITY_PLAYER);
    JNINativeMethod methods[1];
    methods[0].name = "initJni";
    methods[0].signature = INIT_JNI_SIGNATURE;
    methods[0].function = (void *)fake_init_player;
    CHECK(((jint (*)(JNIEnv *, jclass, const JNINativeMethod *, jint))slots[SLOT_REGISTER_NATIVES])(
              env, unity, methods, 1) == JNI_OK);
    CHECK(android_jni_find_native(UNITY_PLAYER, "initJni", INIT_JNI_SIGNATURE) == (void *)fake_init_player);
}

static void check_boot_after_registration(void)
{
    CHECK(android_boot_init_player() == 0);
    CHECK(init_calls == 1);
    CHECK(init_context == android_boot_activity());
}

int main(void)
{
    JNIEnv *env = NULL;
    android_jni_init_tables();
    env = android_jni_env();
    check_every_slot_is_bound(env);
    check_basic_calls(env);
    check_java_vm(env);
    check_boot_before_registration();
    register_unity_natives(env);
    check_boot_after_registration();
    if (failures == 0) {
        printf("jni host checks: all passed\n");
    }
    return failures == 0 ? 0 : 1;
}

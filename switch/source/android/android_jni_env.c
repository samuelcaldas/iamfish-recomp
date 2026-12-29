/* JNIEnv and JavaVM tables. Every slot is filled: implemented ones are bound by name,
 * all others log their name once and return zero. Slot order comes from jni_slots.def. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "android_jni.h"
#include "android_jni_calls.h"
#include "iamfish_exports.h"

enum {
#define JNI_SLOT(index, name) JNI_IDX_##name = index,
#include "jni_slots.def"
#undef JNI_SLOT
};

enum {
    VM_IDX_DestroyJavaVM = 3,
    VM_IDX_AttachCurrentThread = 4,
    VM_IDX_DetachCurrentThread = 5,
    VM_IDX_GetEnv = 6,
    VM_IDX_AttachCurrentThreadAsDaemon = 7,
};

static void *slots_flat[JNI_SLOT_COUNT];
static void *vm_flat[JNI_INVOKE_SLOT_COUNT];
static JNIEnv env_handle;
static JavaVM vm_handle;

static void *unimplemented(const char *name)
{
    android_log_once(name, "jni: unimplemented JNI function, returns 0");
    return NULL;
}

#define JNI_SLOT(index, name) static void *missing_##index(void) { return unimplemented(#name); }
#include "jni_slots.def"
#undef JNI_SLOT

static void *const MISSING_FUNCTIONS[JNI_SLOT_COUNT] = {
#define JNI_SLOT(index, name) (void *)missing_##index,
#include "jni_slots.def"
#undef JNI_SLOT
};

static void bind(int index, void *function)
{
    slots_flat[index] = function;
}

/* ---- version, classes, references ------------------------------------------------- */

static jint get_version(JNIEnv *env)
{
    (void)env;
    return JNI_VERSION_1_6;
}

static jclass find_class(JNIEnv *env, const char *name)
{
    (void)env;
    return android_jni_find_class(name);
}

static jclass get_object_class(JNIEnv *env, jobject object)
{
    const char *name = android_jni_object_class(object);
    (void)env;
    return name != NULL ? android_jni_find_class(name) : NULL;
}

static jboolean is_same_object(JNIEnv *env, jobject left, jobject right)
{
    (void)env;
    return left == right ? JNI_TRUE : JNI_FALSE;
}

static jobject new_global_ref(JNIEnv *env, jobject object)
{
    (void)env;
    android_jni_retain(object);
    return object;
}

static jobject new_local_ref(JNIEnv *env, jobject object)
{
    return android_jni_local(new_global_ref(env, object));
}

static void delete_local_ref(JNIEnv *env, jobject object)
{
    (void)env;
    android_jni_delete_local(object);
}

static void delete_ref(JNIEnv *env, jobject object)
{
    (void)env;
    android_jni_release(object);
}

/* The few parents Unity asks about. Everything is a java.lang.Object. */
static const char *const PARENTS[][2] = {
    {"com/unity3d/player/UnityPlayerActivity", "android/app/Activity"},
    {"com/unity3d/player/UnityPlayerActivity", "android/content/Context"},
    {"com/unity3d/player/UnityPlayerActivity", "android/view/ContextThemeWrapper"},
    {"android/view/KeyEvent", "android/view/InputEvent"},
    {"android/view/MotionEvent", "android/view/InputEvent"},
    {"java/io/FileNotFoundException", "java/io/IOException"},
    {"java/lang/Integer", "java/lang/Number"},
    {"java/lang/Float", "java/lang/Number"},
    {"java/lang/Long", "java/lang/Number"},
};

static jboolean is_instance_of(JNIEnv *env, jobject object, jclass clazz)
{
    const char *name = android_jni_object_class(object);
    const char *wanted = android_jni_object_text(clazz);
    size_t index = 0;
    (void)env;
    if (name == NULL) {
        return JNI_TRUE; /* null can be cast to anything */
    }
    if (wanted == NULL) {
        return JNI_FALSE;
    }
    if (strcmp(name, wanted) == 0 || strcmp(wanted, "java/lang/Object") == 0) {
        return JNI_TRUE;
    }
    for (index = 0; index < sizeof PARENTS / sizeof PARENTS[0]; index++) {
        if (strcmp(PARENTS[index][0], name) == 0 && strcmp(PARENTS[index][1], wanted) == 0) {
            return JNI_TRUE;
        }
    }
    return JNI_FALSE;
}

static jint ensure_local_capacity(JNIEnv *env, jint capacity)
{
    (void)env;
    (void)capacity;
    return JNI_OK;
}

static jint push_local_frame(JNIEnv *env, jint capacity)
{
    (void)env;
    (void)capacity;
    return android_jni_push_frame() == 0 ? JNI_OK : JNI_ERR;
}

static jobject pop_local_frame(JNIEnv *env, jobject result)
{
    (void)env;
    return android_jni_pop_frame(result);
}

/* A java.lang.reflect.Method object carries the id it stands for. */
static jmethodID from_reflected_method(JNIEnv *env, jobject method)
{
    size_t size = 0;
    const jmethodID *id = android_jni_object_data(method, &size);
    (void)env;
    return id != NULL && size == sizeof *id ? *id : NULL;
}

/* ---- member lookup ---------------------------------------------------------------- */

static void log_unserved(const char *kind, const char *name, const char *signature)
{
    char member[256];
    snprintf(member, sizeof member, "%s %s", name, signature);
    android_log_once(member, strcmp(kind, "field") == 0 ? "jni: field is not served, GetFieldID returns NULL"
                                                         : "jni: method is not served, GetMethodID returns NULL");
}

static jmethodID lookup_method(const char *class_name, const char *name, const char *signature)
{
    const android_served_method *served = android_jni_find_method(class_name, name, signature);
    if (served == NULL) {
        log_unserved("method", name, signature);
    }
    return (jmethodID)served;
}

static jmethodID get_method_id(JNIEnv *env, jclass clazz, const char *name, const char *signature)
{
    (void)env;
    return lookup_method(android_jni_object_text(clazz), name, signature);
}

static jmethodID get_static_method_id(JNIEnv *env, jclass clazz, const char *name, const char *signature)
{
    return get_method_id(env, clazz, name, signature);
}

static jfieldID lookup_field(const char *name, const char *signature)
{
    const android_served_field *served = android_jni_find_field(name, signature);
    if (served == NULL) {
        log_unserved("field", name, signature);
    }
    return (jfieldID)served;
}

static jfieldID get_field_id(JNIEnv *env, jclass clazz, const char *name, const char *signature)
{
    (void)env;
    (void)clazz;
    return lookup_field(name, signature);
}

static jfieldID get_static_field_id(JNIEnv *env, jclass clazz, const char *name, const char *signature)
{
    return get_field_id(env, clazz, name, signature);
}

/* ---- strings, arrays, natives, monitors ------------------------------------------- */

static jstring new_string_utf(JNIEnv *env, const char *text)
{
    (void)env;
    return android_jni_local(android_jni_new_object("java/lang/String", text));
}

static jsize get_string_utf_length(JNIEnv *env, jstring string)
{
    const char *text = android_jni_object_text(string);
    (void)env;
    return text != NULL ? (jsize)strlen(text) : 0;
}

static const char *get_string_utf_chars(JNIEnv *env, jstring string, jboolean *is_copy)
{
    (void)env;
    if (is_copy != NULL) {
        *is_copy = JNI_FALSE;
    }
    return android_jni_object_text(string);
}

static void release_string_utf_chars(JNIEnv *env, jstring string, const char *chars)
{
    (void)env;
    (void)string;
    (void)chars;
}

/* Unity only passes ASCII, where UTF-8 bytes and Java characters count the same. */
static void get_string_utf_region(JNIEnv *env, jstring string, jsize start, jsize count, char *out)
{
    const char *text = android_jni_object_text(string);
    (void)env;
    if (text == NULL || start < 0 || count < 0 || (size_t)start + (size_t)count > strlen(text)) {
        android_jni_throw("java/lang/StringIndexOutOfBoundsException", "string region");
        return;
    }
    memcpy(out, text + start, (size_t)count);
    out[count] = '\0';
}

static jclass get_superclass(JNIEnv *env, jclass clazz)
{
    (void)env;
    (void)clazz;
    return android_jni_find_class("java/lang/Object");
}

static jint register_natives(JNIEnv *env, jclass clazz, const JNINativeMethod *methods, jint count)
{
    const char *class_name = android_jni_object_text(clazz);
    (void)env;
    if (class_name == NULL) {
        iamfish_log("jni: RegisterNatives with a NULL class");
        return JNI_ERR;
    }
    return android_jni_register(class_name, methods, count);
}

static jint unregister_natives(JNIEnv *env, jclass clazz)
{
    (void)env;
    (void)clazz;
    return JNI_OK;
}

static jint monitor_enter(JNIEnv *env, jobject object)
{
    (void)env;
    (void)object;
    return JNI_OK;
}

static jint get_java_vm(JNIEnv *env, JavaVM **vm)
{
    (void)env;
    if (vm == NULL) {
        return JNI_ERR;
    }
    *vm = android_jni_vm();
    return JNI_OK;
}

/* One pending exception per thread, as in Java. */
static __thread jobject pending_exception = NULL;

void android_jni_throw(const char *class_name, const char *message)
{
    if (pending_exception == NULL) {
        pending_exception = android_jni_new_object(class_name, message);
    }
}

static jboolean exception_check(JNIEnv *env)
{
    (void)env;
    return pending_exception != NULL ? JNI_TRUE : JNI_FALSE;
}

static jobject exception_occurred(JNIEnv *env)
{
    (void)env;
    android_jni_retain(pending_exception);
    return android_jni_local(pending_exception);
}

static void exception_clear(JNIEnv *env)
{
    (void)env;
    android_jni_release(pending_exception);
    pending_exception = NULL;
}

static void exception_describe(JNIEnv *env)
{
    const char *message = android_jni_object_text(pending_exception);
    (void)env;
    if (pending_exception != NULL) {
        iamfish_log("jni: exception %s: %s", android_jni_object_class(pending_exception),
                    message != NULL ? message : "");
    }
}

static jint throw_object(JNIEnv *env, jobject exception)
{
    exception_clear(env);
    android_jni_retain(exception);
    pending_exception = exception;
    return exception != NULL ? JNI_OK : JNI_ERR;
}

static jint throw_new(JNIEnv *env, jclass clazz, const char *message)
{
    (void)env;
    iamfish_log("jni: ThrowNew %s: %s", android_jni_object_text(clazz), message != NULL ? message : "");
    android_jni_throw(android_jni_object_text(clazz), message);
    return JNI_OK;
}

static void fatal_error(JNIEnv *env, const char *message)
{
    (void)env;
    iamfish_log("jni: FatalError: %s", message != NULL ? message : "");
    abort();
}

static void bind_all(void)
{
    bind(JNI_IDX_GetVersion, (void *)get_version);
    bind(JNI_IDX_FindClass, (void *)find_class);
    bind(JNI_IDX_GetObjectClass, (void *)get_object_class);
    bind(JNI_IDX_IsSameObject, (void *)is_same_object);
    bind(JNI_IDX_NewGlobalRef, (void *)new_global_ref);
    bind(JNI_IDX_NewLocalRef, (void *)new_local_ref);
    bind(JNI_IDX_NewWeakGlobalRef, (void *)new_global_ref);
    bind(JNI_IDX_DeleteWeakGlobalRef, (void *)delete_ref);
    bind(JNI_IDX_IsInstanceOf, (void *)is_instance_of);
    bind(JNI_IDX_DeleteGlobalRef, (void *)delete_ref);
    bind(JNI_IDX_DeleteLocalRef, (void *)delete_local_ref);
    bind(JNI_IDX_FromReflectedMethod, (void *)from_reflected_method);
    bind(JNI_IDX_EnsureLocalCapacity, (void *)ensure_local_capacity);
    bind(JNI_IDX_PushLocalFrame, (void *)push_local_frame);
    bind(JNI_IDX_PopLocalFrame, (void *)pop_local_frame);
    bind(JNI_IDX_GetMethodID, (void *)get_method_id);
    bind(JNI_IDX_GetStaticMethodID, (void *)get_static_method_id);
    bind(JNI_IDX_GetFieldID, (void *)get_field_id);
    bind(JNI_IDX_GetStaticFieldID, (void *)get_static_field_id);
    bind(JNI_IDX_NewStringUTF, (void *)new_string_utf);
    bind(JNI_IDX_GetStringUTFLength, (void *)get_string_utf_length);
    bind(JNI_IDX_GetStringUTFChars, (void *)get_string_utf_chars);
    bind(JNI_IDX_ReleaseStringUTFChars, (void *)release_string_utf_chars);
    android_jni_bind_arrays(bind);
    bind(JNI_IDX_GetStringUTFRegion, (void *)get_string_utf_region);
    bind(JNI_IDX_GetStringLength, (void *)get_string_utf_length);
    bind(JNI_IDX_GetSuperclass, (void *)get_superclass);
    bind(JNI_IDX_RegisterNatives, (void *)register_natives);
    bind(JNI_IDX_UnregisterNatives, (void *)unregister_natives);
    bind(JNI_IDX_MonitorEnter, (void *)monitor_enter);
    bind(JNI_IDX_MonitorExit, (void *)monitor_enter);
    bind(JNI_IDX_GetJavaVM, (void *)get_java_vm);
    bind(JNI_IDX_ExceptionCheck, (void *)exception_check);
    bind(JNI_IDX_ExceptionClear, (void *)exception_clear);
    bind(JNI_IDX_ExceptionDescribe, (void *)exception_describe);
    bind(JNI_IDX_ExceptionOccurred, (void *)exception_occurred);
    bind(JNI_IDX_Throw, (void *)throw_object);
    bind(JNI_IDX_ThrowNew, (void *)throw_new);
    bind(JNI_IDX_FatalError, (void *)fatal_error);
    bind(JNI_IDX_NewObject, (void *)android_jni_NewObject);
    bind(JNI_IDX_NewObjectV, (void *)android_jni_NewObjectV);
    bind(JNI_IDX_NewObjectA, (void *)android_jni_NewObjectA);
    bind(JNI_IDX_CallObjectMethod, (void *)android_jni_CallObjectMethod);
    bind(JNI_IDX_CallStaticObjectMethod, (void *)android_jni_CallObjectMethod);
    bind(JNI_IDX_CallObjectMethodV, (void *)android_jni_CallObjectMethodV);
    bind(JNI_IDX_CallStaticObjectMethodV, (void *)android_jni_CallObjectMethodV);
    bind(JNI_IDX_CallObjectMethodA, (void *)android_jni_CallObjectMethodA);
    bind(JNI_IDX_CallStaticObjectMethodA, (void *)android_jni_CallObjectMethodA);
    bind(JNI_IDX_CallBooleanMethod, (void *)android_jni_CallBooleanMethod);
    bind(JNI_IDX_CallStaticBooleanMethod, (void *)android_jni_CallBooleanMethod);
    bind(JNI_IDX_CallBooleanMethodV, (void *)android_jni_CallBooleanMethodV);
    bind(JNI_IDX_CallStaticBooleanMethodV, (void *)android_jni_CallBooleanMethodV);
    bind(JNI_IDX_CallBooleanMethodA, (void *)android_jni_CallBooleanMethodA);
    bind(JNI_IDX_CallStaticBooleanMethodA, (void *)android_jni_CallBooleanMethodA);
    bind(JNI_IDX_CallByteMethod, (void *)android_jni_CallByteMethod);
    bind(JNI_IDX_CallStaticByteMethod, (void *)android_jni_CallByteMethod);
    bind(JNI_IDX_CallByteMethodV, (void *)android_jni_CallByteMethodV);
    bind(JNI_IDX_CallStaticByteMethodV, (void *)android_jni_CallByteMethodV);
    bind(JNI_IDX_CallByteMethodA, (void *)android_jni_CallByteMethodA);
    bind(JNI_IDX_CallStaticByteMethodA, (void *)android_jni_CallByteMethodA);
    bind(JNI_IDX_CallCharMethod, (void *)android_jni_CallCharMethod);
    bind(JNI_IDX_CallStaticCharMethod, (void *)android_jni_CallCharMethod);
    bind(JNI_IDX_CallCharMethodV, (void *)android_jni_CallCharMethodV);
    bind(JNI_IDX_CallStaticCharMethodV, (void *)android_jni_CallCharMethodV);
    bind(JNI_IDX_CallCharMethodA, (void *)android_jni_CallCharMethodA);
    bind(JNI_IDX_CallStaticCharMethodA, (void *)android_jni_CallCharMethodA);
    bind(JNI_IDX_CallShortMethod, (void *)android_jni_CallShortMethod);
    bind(JNI_IDX_CallStaticShortMethod, (void *)android_jni_CallShortMethod);
    bind(JNI_IDX_CallShortMethodV, (void *)android_jni_CallShortMethodV);
    bind(JNI_IDX_CallStaticShortMethodV, (void *)android_jni_CallShortMethodV);
    bind(JNI_IDX_CallShortMethodA, (void *)android_jni_CallShortMethodA);
    bind(JNI_IDX_CallStaticShortMethodA, (void *)android_jni_CallShortMethodA);
    bind(JNI_IDX_CallIntMethod, (void *)android_jni_CallIntMethod);
    bind(JNI_IDX_CallStaticIntMethod, (void *)android_jni_CallIntMethod);
    bind(JNI_IDX_CallIntMethodV, (void *)android_jni_CallIntMethodV);
    bind(JNI_IDX_CallStaticIntMethodV, (void *)android_jni_CallIntMethodV);
    bind(JNI_IDX_CallIntMethodA, (void *)android_jni_CallIntMethodA);
    bind(JNI_IDX_CallStaticIntMethodA, (void *)android_jni_CallIntMethodA);
    bind(JNI_IDX_CallLongMethod, (void *)android_jni_CallLongMethod);
    bind(JNI_IDX_CallStaticLongMethod, (void *)android_jni_CallLongMethod);
    bind(JNI_IDX_CallLongMethodV, (void *)android_jni_CallLongMethodV);
    bind(JNI_IDX_CallStaticLongMethodV, (void *)android_jni_CallLongMethodV);
    bind(JNI_IDX_CallLongMethodA, (void *)android_jni_CallLongMethodA);
    bind(JNI_IDX_CallStaticLongMethodA, (void *)android_jni_CallLongMethodA);
    bind(JNI_IDX_CallFloatMethod, (void *)android_jni_CallFloatMethod);
    bind(JNI_IDX_CallStaticFloatMethod, (void *)android_jni_CallFloatMethod);
    bind(JNI_IDX_CallFloatMethodV, (void *)android_jni_CallFloatMethodV);
    bind(JNI_IDX_CallStaticFloatMethodV, (void *)android_jni_CallFloatMethodV);
    bind(JNI_IDX_CallFloatMethodA, (void *)android_jni_CallFloatMethodA);
    bind(JNI_IDX_CallStaticFloatMethodA, (void *)android_jni_CallFloatMethodA);
    bind(JNI_IDX_CallDoubleMethod, (void *)android_jni_CallDoubleMethod);
    bind(JNI_IDX_CallStaticDoubleMethod, (void *)android_jni_CallDoubleMethod);
    bind(JNI_IDX_CallDoubleMethodV, (void *)android_jni_CallDoubleMethodV);
    bind(JNI_IDX_CallStaticDoubleMethodV, (void *)android_jni_CallDoubleMethodV);
    bind(JNI_IDX_CallDoubleMethodA, (void *)android_jni_CallDoubleMethodA);
    bind(JNI_IDX_CallStaticDoubleMethodA, (void *)android_jni_CallDoubleMethodA);
    bind(JNI_IDX_CallVoidMethod, (void *)android_jni_CallVoidMethod);
    bind(JNI_IDX_CallStaticVoidMethod, (void *)android_jni_CallVoidMethod);
    bind(JNI_IDX_CallVoidMethodV, (void *)android_jni_CallVoidMethodV);
    bind(JNI_IDX_CallStaticVoidMethodV, (void *)android_jni_CallVoidMethodV);
    bind(JNI_IDX_CallVoidMethodA, (void *)android_jni_CallVoidMethodA);
    bind(JNI_IDX_CallStaticVoidMethodA, (void *)android_jni_CallVoidMethodA);
    bind(JNI_IDX_GetObjectField, (void *)android_jni_GetObjectField);
    bind(JNI_IDX_GetStaticObjectField, (void *)android_jni_GetStaticObjectField);
    bind(JNI_IDX_GetBooleanField, (void *)android_jni_GetBooleanField);
    bind(JNI_IDX_GetStaticBooleanField, (void *)android_jni_GetStaticBooleanField);
    bind(JNI_IDX_GetIntField, (void *)android_jni_GetIntField);
    bind(JNI_IDX_GetStaticIntField, (void *)android_jni_GetStaticIntField);
    bind(JNI_IDX_GetLongField, (void *)android_jni_GetLongField);
    bind(JNI_IDX_GetStaticLongField, (void *)android_jni_GetStaticLongField);
    bind(JNI_IDX_GetFloatField, (void *)android_jni_GetFloatField);
    bind(JNI_IDX_GetStaticFloatField, (void *)android_jni_GetStaticFloatField);
}

/* ---- JavaVM ----------------------------------------------------------------------- */

static jint vm_destroy(JavaVM *vm)
{
    (void)vm;
    iamfish_log("jni: DestroyJavaVM is not supported");
    return JNI_ERR;
}

static jint vm_attach(JavaVM *vm, JNIEnv **penv, void *args)
{
    (void)vm;
    (void)args;
    if (penv == NULL) {
        return JNI_ERR;
    }
    *penv = android_jni_env();
    return JNI_OK;
}

static jint vm_detach(JavaVM *vm)
{
    (void)vm;
    return JNI_OK;
}

static jint vm_get_env(JavaVM *vm, void **penv, jint version)
{
    (void)vm;
    if (penv == NULL) {
        return JNI_ERR;
    }
    if (version > JNI_VERSION_1_6) {
        *penv = NULL;
        return JNI_EVERSION;
    }
    *penv = android_jni_env();
    return JNI_OK;
}

static void bind_vm(void)
{
    vm_flat[VM_IDX_DestroyJavaVM] = (void *)vm_destroy;
    vm_flat[VM_IDX_AttachCurrentThread] = (void *)vm_attach;
    vm_flat[VM_IDX_DetachCurrentThread] = (void *)vm_detach;
    vm_flat[VM_IDX_GetEnv] = (void *)vm_get_env;
    vm_flat[VM_IDX_AttachCurrentThreadAsDaemon] = (void *)vm_attach;
}

void android_jni_init_tables(void)
{
    memcpy(slots_flat, MISSING_FUNCTIONS, sizeof slots_flat);
    bind_all();
    memset(vm_flat, 0, sizeof vm_flat);
    bind_vm();
    env_handle = (JNIEnv)slots_flat;
    vm_handle = (JavaVM)vm_flat;
}

JNIEnv *android_jni_env(void)
{
    if (env_handle == NULL) {
        android_jni_init_tables();
    }
    return &env_handle;
}

JavaVM *android_jni_vm(void)
{
    if (vm_handle == NULL) {
        android_jni_init_tables();
    }
    return &vm_handle;
}

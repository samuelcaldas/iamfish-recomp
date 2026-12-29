/* Minimal JNI for the Android libraries: types, object handles and the internal API the
 * tables use. Only what Unity calls at start-up is served; the rest logs by name. */
#ifndef IAMFISH_ANDROID_JNI_H
#define IAMFISH_ANDROID_JNI_H

#include "android_log.h"

#include <stdarg.h>
#include <stddef.h>
#include <stdint.h>

typedef uint8_t jboolean;
typedef int8_t jbyte;
typedef uint16_t jchar;
typedef int16_t jshort;
typedef int32_t jint;
typedef int64_t jlong;
typedef float jfloat;
typedef double jdouble;
typedef jint jsize;
typedef void *jobject;
typedef jobject jclass;
typedef jobject jstring;
typedef void *jmethodID;
typedef void *jfieldID;

typedef union {
    jboolean z;
    jbyte b;
    jchar c;
    jshort s;
    jint i;
    jlong j;
    jfloat f;
    jdouble d;
    jobject l;
} jvalue;

typedef struct {
    const char *name;
    const char *signature;
    void *function;
} JNINativeMethod;

#define JNI_OK 0
#define JNI_ERR (-1)
#define JNI_EVERSION (-3)
#define JNI_VERSION_1_6 0x00010006
#define JNI_FALSE 0
#define JNI_TRUE 1
#define JNI_SLOT_COUNT 233
#define JNI_INVOKE_SLOT_COUNT 8

/* JNIEnv is a pointer to a table pointer: native code loads [env] and then the slot. */
struct JNINativeInterface_ {
    void *reserved[4];
    void *slots[JNI_SLOT_COUNT - 4];
};
typedef const struct JNINativeInterface_ *JNIEnvTable;
typedef JNIEnvTable JNIEnv;

struct JNIInvokeInterface_ {
    void *reserved[3];
    void *slots[JNI_INVOKE_SLOT_COUNT - 3];
};
typedef const struct JNIInvokeInterface_ *JavaVMTable;
typedef JavaVMTable JavaVM;

/* Served Java members. A method takes its receiver (NULL for static) and the arguments. */
typedef jvalue (*android_java_method_fn)(jobject self, const jvalue *args);
typedef jvalue (*android_java_field_fn)(jobject self);

typedef struct {
    const char *name;
    const char *signature;
    int is_static;
    android_java_method_fn function;
} android_served_method;

typedef struct {
    const char *name;
    const char *signature;
    int is_static;
    android_java_field_fn getter;
} android_served_field;

/* Object handles: index + 1 into a pool; NULL is the null reference. A new object has one reference. */
jobject android_jni_new_object(const char *class_name, const char *text);
void android_jni_set_text(jobject object, const char *text);
int android_jni_set_data(jobject object, const void *bytes, size_t size);
void *android_jni_object_data(jobject object, size_t *size);
jobject android_jni_new_object_list(const char *class_name, size_t count);
size_t android_jni_list_count(jobject list);
jobject android_jni_list_get(jobject list, size_t index);
void android_jni_list_set(jobject list, size_t index, jobject item);
int android_jni_list_add(jobject list, jobject item);
const char *android_jni_object_class(jobject object);
const char *android_jni_object_text(jobject object);
jclass android_jni_find_class(const char *name);
jobject android_jni_new_direct_buffer(void *address, jlong size); /* java.nio.ByteBuffer over the caller's memory */
void android_jni_pin_object(jobject object); /* never freed */
void android_jni_retain(jobject object);
void android_jni_release(jobject object);

/* Local references: android_jni_local records one, a frame frees all it recorded. */
jobject android_jni_local(jobject object);
void android_jni_delete_local(jobject object);
int android_jni_push_frame(void);
jobject android_jni_pop_frame(jobject result);

/* The pending Java exception of this thread, as native code sees it. */
void android_jni_throw(const char *class_name, const char *message);

/* Served members, looked up by name and signature. */
/* class_name is NULL when only the member is known. */
const android_served_method *android_jni_find_method(const char *class_name, const char *name, const char *signature);
const android_served_field *android_jni_find_field(const char *name, const char *signature);

/* Argument parsing for the variadic Call<Type>Method functions. Returns the arg count. */
int android_jni_read_varargs(const char *signature, va_list args, jvalue *out, int max);

/* Invokes a served method or field; a NULL id returns zero and logs once. */
jvalue android_jni_invoke(jmethodID method, jobject self, const jvalue *args);

/* RegisterNatives storage and lookup. */
int android_jni_register(const char *class_name, const JNINativeMethod *methods, jint count);
void *android_jni_find_native(const char *class_name, const char *name, const char *signature);

/* Slots of the array functions, bound by android_jni_env.c. */
typedef void (*android_jni_bind_fn)(int index, void *function);
void android_jni_bind_arrays(android_jni_bind_fn bind);

/* Table construction (JNIEnv and JavaVM), and the start-up of the JNI objects. */
void android_jni_init_tables(void);
JNIEnv *android_jni_env(void);
JavaVM *android_jni_vm(void);

#endif /* IAMFISH_ANDROID_JNI_H */

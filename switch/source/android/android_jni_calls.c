/* Call<Type>Method (plain, V and A forms; static uses the same functions), Get/Set<Type>Field. */
#include <string.h>

#include "android_jni.h"
#include "android_jni_calls.h"
#include "iamfish_exports.h"

#define MAX_ARGS 16

static jvalue zero_value(void)
{
    jvalue value;
    memset(&value, 0, sizeof value);
    return value;
}

/* Takes a pointer: on AArch64 a va_list passed by value would not advance for the caller. */
static int read_one(char kind, va_list *args, jvalue *out)
{
    switch (kind) {
    case 'Z': out->z = (jboolean)va_arg(*args, int); return 1;
    case 'B': out->b = (jbyte)va_arg(*args, int); return 1;
    case 'C': out->c = (jchar)va_arg(*args, int); return 1;
    case 'S': out->s = (jshort)va_arg(*args, int); return 1;
    case 'I': out->i = (jint)va_arg(*args, int); return 1;
    case 'J': out->j = (jlong)va_arg(*args, long long); return 1;
    case 'F': out->f = (jfloat)va_arg(*args, double); return 1;
    case 'D': out->d = (jdouble)va_arg(*args, double); return 1;
    default: out->l = va_arg(*args, jobject); return 1;
    }
}

static const char *skip_descriptor(const char *cursor)
{
    if (*cursor == '[') {
        while (*cursor == '[') {
            cursor++;
        }
    }
    if (*cursor == 'L') {
        while (*cursor != '\0' && *cursor != ';') {
            cursor++;
        }
        if (*cursor == ';') {
            cursor++;
        }
        return cursor;
    }
    return cursor + 1;
}

int android_jni_read_varargs(const char *signature, va_list args, jvalue *out, int max)
{
    const char *cursor = signature;
    int count = 0;
    va_list list;
    if (cursor == NULL || *cursor != '(') {
        return 0;
    }
    cursor++;
    va_copy(list, args);
    while (*cursor != '\0' && *cursor != ')' && count < max) {
        char kind = *cursor;
        read_one(kind == '[' ? 'L' : kind, &list, &out[count]);
        cursor = skip_descriptor(cursor);
        count++;
    }
    va_end(list);
    return count;
}

static jvalue invoke_with_list(jobject self, jmethodID method, va_list args)
{
    jvalue values[MAX_ARGS];
    const android_served_method *served = method;
    memset(values, 0, sizeof values);
    if (served == NULL) {
        return zero_value();
    }
    android_jni_read_varargs(served->signature, args, values, MAX_ARGS);
    return android_jni_invoke(method, self, values);
}

/* A constructor is a served method that fills an object which already exists. */
jobject android_jni_NewObjectV(JNIEnv *env, jclass clazz, jmethodID constructor, va_list args)
{
    jobject object = android_jni_new_object(android_jni_object_text(clazz), NULL);
    (void)env;
    if (object != NULL && constructor != NULL) {
        invoke_with_list(object, constructor, args);
    }
    return android_jni_local(object);
}

jobject android_jni_NewObject(JNIEnv *env, jclass clazz, jmethodID constructor, ...)
{
    jobject object = NULL;
    va_list args;
    va_start(args, constructor);
    object = android_jni_NewObjectV(env, clazz, constructor, args);
    va_end(args);
    return object;
}

jobject android_jni_NewObjectA(JNIEnv *env, jclass clazz, jmethodID constructor, const jvalue *args)
{
    jobject object = android_jni_new_object(android_jni_object_text(clazz), NULL);
    (void)env;
    if (object != NULL && constructor != NULL) {
        android_jni_invoke(constructor, object, args);
    }
    return android_jni_local(object);
}

static jvalue invoke_with_array(jobject self, jmethodID method, const jvalue *args)
{
    return android_jni_invoke(method, self, args);
}

#define AS_IS(value) (value)

#define DEFINE_CALL_FAMILY(NAME, CTYPE, MEMBER, GIVE)                                           \
    CTYPE android_jni_Call##NAME##Method(JNIEnv *env, jobject self, jmethodID method, ...)  \
    {                                                                                        \
        va_list args;                                                                        \
        jvalue result;                                                                       \
        (void)env;                                                                           \
        va_start(args, method);                                                              \
        result = invoke_with_list(self, method, args);                                       \
        va_end(args);                                                                        \
        return GIVE(result.MEMBER);                                                                \
    }                                                                                        \
    CTYPE android_jni_Call##NAME##MethodV(JNIEnv *env, jobject self, jmethodID method,       \
                                          va_list args)                                      \
    {                                                                                        \
        (void)env;                                                                           \
        return GIVE(invoke_with_list(self, method, args).MEMBER);                                  \
    }                                                                                        \
    CTYPE android_jni_Call##NAME##MethodA(JNIEnv *env, jobject self, jmethodID method,       \
                                          const jvalue *args)                                \
    {                                                                                        \
        (void)env;                                                                           \
        return GIVE(invoke_with_array(self, method, args).MEMBER);                                 \
    }

DEFINE_CALL_FAMILY(Object, jobject, l, android_jni_local)
DEFINE_CALL_FAMILY(Boolean, jboolean, z, AS_IS)
DEFINE_CALL_FAMILY(Byte, jbyte, b, AS_IS)
DEFINE_CALL_FAMILY(Char, jchar, c, AS_IS)
DEFINE_CALL_FAMILY(Short, jshort, s, AS_IS)
DEFINE_CALL_FAMILY(Int, jint, i, AS_IS)
DEFINE_CALL_FAMILY(Long, jlong, j, AS_IS)
DEFINE_CALL_FAMILY(Float, jfloat, f, AS_IS)
DEFINE_CALL_FAMILY(Double, jdouble, d, AS_IS)

void android_jni_CallVoidMethod(JNIEnv *env, jobject self, jmethodID method, ...)
{
    va_list args;
    (void)env;
    va_start(args, method);
    invoke_with_list(self, method, args);
    va_end(args);
}

void android_jni_CallVoidMethodV(JNIEnv *env, jobject self, jmethodID method, va_list args)
{
    (void)env;
    invoke_with_list(self, method, args);
}

void android_jni_CallVoidMethodA(JNIEnv *env, jobject self, jmethodID method, const jvalue *args)
{
    (void)env;
    invoke_with_array(self, method, args);
}

#define DEFINE_FIELD_FAMILY(NAME, CTYPE, MEMBER, GIVE)                                             \
    CTYPE android_jni_Get##NAME##Field(JNIEnv *env, jobject object, jfieldID field)          \
    {                                                                                        \
        const android_served_field *served = field;                                          \
        (void)env;                                                                           \
        if (served == NULL || served->getter == NULL) {                                      \
            return zero_value().MEMBER;                                                      \
        }                                                                                    \
        return GIVE(served->getter(object).MEMBER);                                                \
    }                                                                                        \
    CTYPE android_jni_GetStatic##NAME##Field(JNIEnv *env, jclass clazz, jfieldID field)     \
    {                                                                                        \
        return android_jni_Get##NAME##Field(env, clazz, field);                              \
    }

DEFINE_FIELD_FAMILY(Object, jobject, l, android_jni_local)
DEFINE_FIELD_FAMILY(Boolean, jboolean, z, AS_IS)
DEFINE_FIELD_FAMILY(Int, jint, i, AS_IS)
DEFINE_FIELD_FAMILY(Long, jlong, j, AS_IS)
DEFINE_FIELD_FAMILY(Float, jfloat, f, AS_IS)

jvalue android_jni_invoke(jmethodID method, jobject self, const jvalue *args)
{
    const android_served_method *served = method;
    if (served == NULL || served->function == NULL) {
        android_log_once("unserved", "jni: call through an unserved method id");
        return zero_value();
    }
    return served->function(self, args);
}

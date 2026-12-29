/* The Java classes the layer imitates. Each file serves one domain as a table of members. */
#ifndef IAMFISH_ANDROID_JAVA_H
#define IAMFISH_ANDROID_JAVA_H

#include "android_jni.h"

typedef struct {
    const android_served_method *methods;
    size_t method_count;
    const android_served_field *fields;
    size_t field_count;
    const char *class_name; /* the only class with these members, or NULL for any */
} android_java_domain;

extern const android_java_domain ANDROID_JAVA_AUDIO;
extern const android_java_domain ANDROID_JAVA_DISPLAY;
extern const android_java_domain ANDROID_JAVA_FILES;
extern const android_java_domain ANDROID_JAVA_INPUT;
extern const android_java_domain ANDROID_JAVA_LANGUAGE;
extern const android_java_domain ANDROID_JAVA_LOOPER;
extern const android_java_domain ANDROID_JAVA_PACKAGE;
extern const android_java_domain ANDROID_JAVA_PREFERENCES;
extern const android_java_domain ANDROID_JAVA_PROXY;

jobject java_boxed_long(jlong number); /* java.lang.Long */

#define ANDROID_COUNT(TABLE) (sizeof(TABLE) / sizeof((TABLE)[0]))

/* Every served method has this shape. */
#define JAVA_METHOD(NAME) static jvalue NAME(jobject self, const jvalue *args)
#define JAVA_UNUSED() (void)self; (void)args

static inline jvalue java_object(jobject object) { jvalue value = {0}; value.l = object; return value; }
static inline jvalue java_int(jint number) { jvalue value = {0}; value.i = number; return value; }
static inline jvalue java_long(jlong number) { jvalue value = {0}; value.j = number; return value; }
static inline jvalue java_float(jfloat number) { jvalue value = {0}; value.f = number; return value; }
static inline jvalue java_bool(int truth) { jvalue value = {0}; value.z = truth ? JNI_TRUE : JNI_FALSE; return value; }
static inline jvalue java_nothing(void) { jvalue value = {0}; return value; }

static inline jobject java_string(const char *text)
{
    return text != NULL ? android_jni_new_object("java/lang/String", text) : NULL;
}

/* Methods that return their receiver hand out a new reference to it. */
static inline jvalue java_self(jobject self)
{
    android_jni_retain(self);
    return java_object(self);
}

/* Text a Bundle holds under key, or NULL (android_java_package.c). */
const char *java_bundle_text(const char *key);

#endif /* IAMFISH_ANDROID_JAVA_H */

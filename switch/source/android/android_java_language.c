/* java.lang and java.util: strings, boxed numbers, builders and collections. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

#include "android_java.h"

JAVA_METHOD(construct_empty)
{
    (void)args;
    android_jni_set_text(self, "");
    return java_nothing();
}

JAVA_METHOD(construct_from_bytes)
{
    size_t size = 0;
    const char *bytes = android_jni_object_data(args[0].l, &size);
    char *text = bytes != NULL ? strndup(bytes, size) : NULL;
    android_jni_set_text(self, text != NULL ? text : "");
    free(text);
    return java_nothing();
}


static double number_of(jobject object)
{
    size_t size = 0;
    const double *number = android_jni_object_data(object, &size);
    return number != NULL && size == sizeof *number ? *number : 0.0;
}

static void set_number(jobject self, double number)
{
    char text[32];
    snprintf(text, sizeof text, "%.0f", number);
    android_jni_set_text(self, text);
    android_jni_set_data(self, &number, sizeof number);
}

JAVA_METHOD(construct_int) { set_number(self, args[0].i); return java_nothing(); }
JAVA_METHOD(construct_bool) { set_number(self, args[0].z); return java_nothing(); }
JAVA_METHOD(int_value) { (void)args; return java_int((jint)number_of(self)); }
/* A Long keeps all 64 bits as text, which a double would round. */
jobject java_boxed_long(jlong number)
{
    char text[24];
    snprintf(text, sizeof text, "%lld", (long long)number);
    return android_jni_new_object("java/lang/Long", text);
}

JAVA_METHOD(long_value)
{
    const char *text = android_jni_object_text(self);
    (void)args;
    return java_long(text != NULL ? strtoll(text, NULL, 10) : 0);
}

JAVA_METHOD(float_value) { (void)args; return java_float((jfloat)number_of(self)); }
JAVA_METHOD(boolean_value) { (void)args; return java_bool(number_of(self) != 0.0); }

JAVA_METHOD(parse_int)
{
    const char *text = android_jni_object_text(args[0].l);
    (void)self;
    return java_int(text != NULL ? atoi(text) : 0);
}

JAVA_METHOD(append_text)
{
    const char *old = android_jni_object_text(self);
    const char *more = android_jni_object_text(args[0].l);
    size_t size = 0;
    char *joined = NULL;
    old = old != NULL ? old : "";
    more = more != NULL ? more : "null";
    size = strlen(old) + strlen(more) + 1;
    joined = malloc(size);
    if (joined != NULL) {
        snprintf(joined, size, "%s%s", old, more);
        android_jni_set_text(self, joined);
        free(joined);
    }
    return java_self(self);
}

JAVA_METHOD(to_string)
{
    const char *text = android_jni_object_text(self);
    (void)args;
    return java_object(java_string(text != NULL ? text : android_jni_object_class(self)));
}

JAVA_METHOD(text_length)
{
    const char *text = android_jni_object_text(self);
    (void)args;
    return java_int(text != NULL ? (jint)strlen(text) : 0);
}

JAVA_METHOD(text_equals)
{
    const char *left = android_jni_object_text(self);
    const char *right = android_jni_object_text(args[0].l);
    return java_bool(self == args[0].l || (left != NULL && right != NULL && strcmp(left, right) == 0));
}

JAVA_METHOD(get_bytes)
{
    const char *text = android_jni_object_text(self);
    jobject bytes = android_jni_new_object("[B", NULL);
    (void)args;
    text = text != NULL ? text : "";
    android_jni_set_data(bytes, text, strlen(text));
    return java_object(bytes);
}

JAVA_METHOD(get_class)
{
    (void)args;
    return java_object(android_jni_find_class(android_jni_object_class(self)));
}

JAVA_METHOD(list_add) { return java_bool(android_jni_list_add(self, args[0].l) == 0); }
JAVA_METHOD(list_size) { (void)args; return java_int((jint)android_jni_list_count(self)); }
JAVA_METHOD(list_is_empty) { (void)args; return java_bool(android_jni_list_count(self) == 0); }
JAVA_METHOD(list_get) { return java_object(android_jni_list_get(self, (size_t)args[0].i)); }

/* An iterator is a list of one (the collection) whose text counts the items already given. */
JAVA_METHOD(list_iterator)
{
    jobject iterator = android_jni_new_object_list("java/util/Iterator", 1);
    (void)args;
    android_jni_list_set(iterator, 0, self);
    android_jni_set_text(iterator, "0");
    return java_object(iterator);
}

static size_t iterator_position(jobject iterator)
{
    const char *text = android_jni_object_text(iterator);
    return text != NULL ? (size_t)strtoul(text, NULL, 10) : 0;
}

JAVA_METHOD(iterator_has_next)
{
    jobject list = android_jni_list_get(self, 0);
    int more = iterator_position(self) < android_jni_list_count(list);
    (void)args;
    android_jni_release(list);
    return java_bool(more);
}

JAVA_METHOD(iterator_next)
{
    jobject list = android_jni_list_get(self, 0);
    size_t position = iterator_position(self);
    jobject item = android_jni_list_get(list, position);
    char text[24];
    (void)args;
    snprintf(text, sizeof text, "%zu", position + 1);
    android_jni_set_text(self, text);
    android_jni_release(list);
    return java_object(item);
}

JAVA_METHOD(identity_hash) { (void)self; return java_int((jint)(intptr_t)args[0].l); }

JAVA_METHOD(nano_time)
{
    struct timespec now;
    JAVA_UNUSED();
    clock_gettime(CLOCK_MONOTONIC, &now);
    return java_long((jlong)now.tv_sec * 1000000000LL + now.tv_nsec);
}

JAVA_METHOD(find_library)
{
    char path[256];
    const char *name = android_jni_object_text(args[0].l);
    (void)self;
    snprintf(path, sizeof path, "/data/app/com.example.iamfishport-1/lib/arm64/lib%s.so", name != NULL ? name : "");
    return java_object(java_string(path));
}

static const android_served_method METHODS[] = {
    {"<init>", "()V", 0, construct_empty},
    {"<init>", "([BLjava/lang/String;)V", 0, construct_from_bytes},
    {"<init>", "(I)V", 0, construct_int},
    {"<init>", "(Z)V", 0, construct_bool},
    {"intValue", "()I", 0, int_value},
    {"longValue", "()J", 0, long_value},
    {"floatValue", "()F", 0, float_value},
    {"booleanValue", "()Z", 0, boolean_value},
    {"parseInt", "(Ljava/lang/String;)I", 1, parse_int},
    {"append", "(Ljava/lang/String;)Ljava/lang/StringBuilder;", 0, append_text},
    {"toString", "()Ljava/lang/String;", 0, to_string},
    {"length", "()I", 0, text_length},
    {"equals", "(Ljava/lang/Object;)Z", 0, text_equals},
    {"getBytes", "(Ljava/lang/String;)[B", 0, get_bytes},
    {"getClass", "()Ljava/lang/Class;", 0, get_class},
    {"add", "(Ljava/lang/Object;)Z", 0, list_add},
    {"size", "()I", 0, list_size},
    {"isEmpty", "()Z", 0, list_is_empty},
    {"get", "(I)Ljava/lang/Object;", 0, list_get},
    {"iterator", "()Ljava/util/Iterator;", 0, list_iterator},
    {"hasNext", "()Z", 0, iterator_has_next},
    {"next", "()Ljava/lang/Object;", 0, iterator_next},
    {"identityHashCode", "(Ljava/lang/Object;)I", 1, identity_hash},
    {"nanoTime", "()J", 1, nano_time},
    {"findLibrary", "(Ljava/lang/String;)Ljava/lang/String;", 0, find_library},
};

const android_java_domain ANDROID_JAVA_LANGUAGE = {METHODS, ANDROID_COUNT(METHODS), NULL, 0, NULL};

/* RegisterNatives storage. Natives are looked up by class, name and signature. */
#include <stdlib.h>
#include <string.h>

#include "android_jni.h"
#include "iamfish_exports.h"

#define NATIVE_CAPACITY 512

typedef struct {
    char *class_name;
    char *name;
    char *signature;
    void *function;
} native_entry;

static native_entry natives[NATIVE_CAPACITY];
static size_t native_count = 0;

static char *copy_text(const char *text)
{
    size_t length = strlen(text) + 1;
    char *copy = malloc(length);
    if (copy != NULL) {
        memcpy(copy, text, length);
    }
    return copy;
}

static int store_native(const char *class_name, const JNINativeMethod *method)
{
    native_entry *slot = NULL;
    if (native_count == NATIVE_CAPACITY) {
        iamfish_log("jni: RegisterNatives table full, dropping %s", method->name);
        return JNI_ERR;
    }
    slot = &natives[native_count];
    slot->class_name = copy_text(class_name);
    slot->name = copy_text(method->name);
    slot->signature = copy_text(method->signature);
    slot->function = method->function;
    if (slot->class_name == NULL || slot->name == NULL || slot->signature == NULL) {
        return JNI_ERR;
    }
    native_count++;
    return JNI_OK;
}

int android_jni_register(const char *class_name, const JNINativeMethod *methods, jint count)
{
    jint index = 0;
    if (class_name == NULL || methods == NULL || count < 0) {
        return JNI_ERR;
    }
    for (index = 0; index < count; index++) {
        if (store_native(class_name, &methods[index]) != JNI_OK) {
            return JNI_ERR;
        }
        iamfish_log("jni: registered native %s.%s%s", class_name, methods[index].name,
                    methods[index].signature);
    }
    return JNI_OK;
}

static int same_text(const char *left, const char *right)
{
    return left != NULL && right != NULL && strcmp(left, right) == 0;
}

void *android_jni_find_native(const char *class_name, const char *name, const char *signature)
{
    size_t index = 0;
    for (index = 0; index < native_count; index++) {
        native_entry *entry = &natives[index];
        if (same_text(entry->class_name, class_name) && same_text(entry->name, name)
            && same_text(entry->signature, signature)) {
            return entry->function;
        }
    }
    return NULL;
}

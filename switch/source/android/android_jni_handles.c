/* Object handles for JNI: a fixed pool, so a leaked reference is bounded and logged. */
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

#include "android_jni.h"
#include "iamfish_exports.h"

#define HANDLE_POOL_SIZE 4096
#define CLASS_CLASS "java/lang/Class"

typedef struct {
    int used;
    int pinned;
    char *class_name;
    char *text;
} handle_entry;

static handle_entry handle_pool[HANDLE_POOL_SIZE];

static char *duplicate(const char *text)
{
    size_t length = 0;
    char *copy = NULL;
    if (text == NULL) {
        return NULL;
    }
    length = strlen(text) + 1;
    copy = malloc(length);
    if (copy != NULL) {
        memcpy(copy, text, length);
    }
    return copy;
}

static handle_entry *entry_of(jobject object)
{
    uintptr_t value = (uintptr_t)object;
    if (value == 0 || value > HANDLE_POOL_SIZE) {
        return NULL;
    }
    if (!handle_pool[value - 1].used) {
        return NULL;
    }
    return &handle_pool[value - 1];
}

static void free_entry(handle_entry *entry)
{
    free(entry->class_name);
    free(entry->text);
    memset(entry, 0, sizeof *entry);
}

jobject android_jni_new_object(const char *class_name, const char *text)
{
    size_t index = 0;
    for (index = 0; index < HANDLE_POOL_SIZE; index++) {
        if (!handle_pool[index].used) {
            break;
        }
    }
    if (index == HANDLE_POOL_SIZE) {
        iamfish_log("jni: object handle pool exhausted (%d), returning NULL", HANDLE_POOL_SIZE);
        return NULL;
    }
    handle_pool[index].used = 1;
    handle_pool[index].pinned = 0;
    handle_pool[index].class_name = duplicate(class_name);
    handle_pool[index].text = duplicate(text);
    return (jobject)(uintptr_t)(index + 1);
}

const char *android_jni_object_class(jobject object)
{
    handle_entry *entry = entry_of(object);
    return entry != NULL ? entry->class_name : NULL;
}

const char *android_jni_object_text(jobject object)
{
    handle_entry *entry = entry_of(object);
    return entry != NULL ? entry->text : NULL;
}

jclass android_jni_find_class(const char *name)
{
    size_t index = 0;
    if (name == NULL) {
        return NULL;
    }
    for (index = 0; index < HANDLE_POOL_SIZE; index++) {
        handle_entry *entry = &handle_pool[index];
        if (entry->used && strcmp(entry->class_name, CLASS_CLASS) == 0 && strcmp(entry->text, name) == 0) {
            return (jclass)(uintptr_t)(index + 1);
        }
    }
    return android_jni_new_object(CLASS_CLASS, name);
}

void android_jni_release_object(jobject object)
{
    handle_entry *entry = entry_of(object);
    if (entry != NULL) {
        free_entry(entry);
    }
}

void android_jni_pin_object(jobject object)
{
    handle_entry *entry = entry_of(object);
    if (entry != NULL) {
        entry->pinned = 1;
    }
}

void android_jni_release_local(jobject object)
{
    handle_entry *entry = entry_of(object);
    if (entry != NULL && !entry->pinned) {
        free_entry(entry);
    }
}

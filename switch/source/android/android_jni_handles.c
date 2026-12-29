/* Object handles for JNI: a fixed pool with reference counts. Local and global references share one
 * handle, so every New*Ref adds one and every Delete*Ref removes one. Classes and pinned objects stay. */
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

#include "android_jni.h"
#include "android_lock.h"
#include "iamfish_exports.h"

static android_recursive_lock pool_lock = ANDROID_RECURSIVE_LOCK_INIT;
static void lock_pool(void) { android_recursive_lock_take(&pool_lock); }
static void unlock_pool(void) { android_recursive_lock_give(&pool_lock); }

#define HANDLE_POOL_SIZE 8192
#define CLASS_CLASS "java/lang/Class"

typedef struct {
    int references;
    int pinned;
    int holds_objects;
    char *class_name;
    char *text;
    void *data;
    size_t data_size;
} handle_entry;

static handle_entry handle_pool[HANDLE_POOL_SIZE];
static size_t next_free = 0;

static char *duplicate(const char *text)
{
    return text != NULL ? strdup(text) : NULL;
}

static handle_entry *entry_of(jobject object)
{
    uintptr_t value = (uintptr_t)object;
    if (value == 0 || value > HANDLE_POOL_SIZE || handle_pool[value - 1].references == 0) {
        return NULL;
    }
    return &handle_pool[value - 1];
}

static void drop_reference(handle_entry *entry);

static void drop_held_objects(handle_entry *entry)
{
    jobject *items = entry->data;
    size_t count = entry->holds_objects ? entry->data_size / sizeof(jobject) : 0;
    size_t index = 0;
    for (index = 0; index < count; index++) {
        drop_reference(entry_of(items[index]));
    }
}

static void free_entry(handle_entry *entry)
{
    drop_held_objects(entry);
    free(entry->class_name);
    free(entry->text);
    free(entry->data);
    memset(entry, 0, sizeof *entry);
}

static void drop_reference(handle_entry *entry)
{
    if (entry == NULL || entry->pinned) {
        return;
    }
    if (--entry->references == 0) {
        free_entry(entry);
    }
}

static handle_entry *take_free_entry(void)
{
    size_t step = 0;
    for (step = 0; step < HANDLE_POOL_SIZE; step++) {
        size_t index = (next_free + step) % HANDLE_POOL_SIZE;
        if (handle_pool[index].references == 0) {
            next_free = index + 1;
            return &handle_pool[index];
        }
    }
    return NULL;
}

jobject android_jni_new_object(const char *class_name, const char *text)
{
    handle_entry *entry = NULL;
    lock_pool();
    entry = take_free_entry();
    if (entry != NULL) {
        entry->references = 1;
        entry->class_name = duplicate(class_name);
        entry->text = duplicate(text);
    }
    unlock_pool();
    if (entry == NULL) {
        android_log_once(class_name, "jni: object handle pool exhausted, returning NULL");
        return NULL;
    }
    return (jobject)(uintptr_t)(entry - handle_pool + 1);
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

void android_jni_set_text(jobject object, const char *text)
{
    handle_entry *entry = entry_of(object);
    char *copy = duplicate(text);
    if (entry == NULL) {
        free(copy);
        return;
    }
    lock_pool();
    free(entry->text);
    entry->text = copy;
    unlock_pool();
}

/* Copies size bytes (or zeroes when bytes is NULL) as the object's payload. */
int android_jni_set_data(jobject object, const void *bytes, size_t size)
{
    handle_entry *entry = entry_of(object);
    void *copy = calloc(1, size > 0 ? size : 1);
    if (entry == NULL || copy == NULL) {
        free(copy);
        return -1;
    }
    if (bytes != NULL) {
        memcpy(copy, bytes, size);
    }
    lock_pool();
    free(entry->data);
    entry->data = copy;
    entry->data_size = size;
    unlock_pool();
    return 0;
}

void *android_jni_object_data(jobject object, size_t *size)
{
    handle_entry *entry = entry_of(object);
    if (size != NULL) {
        *size = entry != NULL ? entry->data_size : 0;
    }
    return entry != NULL ? entry->data : NULL;
}

/* A Java array or collection: the payload is a list of handles, each holding one reference. */
jobject android_jni_new_object_list(const char *class_name, size_t count)
{
    jobject list = android_jni_new_object(class_name, NULL);
    handle_entry *entry = entry_of(list);
    if (entry == NULL || android_jni_set_data(list, NULL, count * sizeof(jobject)) != 0) {
        return NULL;
    }
    entry->holds_objects = 1;
    return list;
}

size_t android_jni_list_count(jobject list)
{
    handle_entry *entry = entry_of(list);
    return entry != NULL && entry->holds_objects ? entry->data_size / sizeof(jobject) : 0;
}

/* The caller gets a reference of its own. */
jobject android_jni_list_get(jobject list, size_t index)
{
    jobject item = NULL;
    lock_pool();
    if (index < android_jni_list_count(list)) {
        item = ((jobject *)entry_of(list)->data)[index];
        android_jni_retain(item);
    }
    unlock_pool();
    return item;
}

void android_jni_list_set(jobject list, size_t index, jobject item)
{
    lock_pool();
    if (index < android_jni_list_count(list)) {
        jobject *slot = &((jobject *)entry_of(list)->data)[index];
        jobject previous = *slot;
        android_jni_retain(item);
        *slot = item;
        drop_reference(entry_of(previous));
    }
    unlock_pool();
}

int android_jni_list_add(jobject list, jobject item)
{
    size_t count = android_jni_list_count(list);
    handle_entry *entry = entry_of(list);
    void *grown = NULL;
    if (entry == NULL) {
        return -1;
    }
    lock_pool();
    grown = realloc(entry->data, (count + 1) * sizeof(jobject));
    if (grown != NULL) {
        entry->data = grown;
        entry->data_size = (count + 1) * sizeof(jobject);
        entry->holds_objects = 1;
        ((jobject *)grown)[count] = NULL;
        android_jni_list_set(list, count, item);
    }
    unlock_pool();
    return grown != NULL ? 0 : -1;
}

jclass android_jni_find_class(const char *name)
{
    size_t index = 0;
    jclass found = NULL;
    if (name == NULL) {
        return NULL;
    }
    lock_pool();
    for (index = 0; index < HANDLE_POOL_SIZE && found == NULL; index++) {
        handle_entry *entry = &handle_pool[index];
        if (entry->pinned && strcmp(entry->class_name, CLASS_CLASS) == 0 && strcmp(entry->text, name) == 0) {
            found = (jclass)(uintptr_t)(index + 1);
        }
    }
    if (found == NULL) {
        found = android_jni_new_object(CLASS_CLASS, name);
        android_jni_pin_object(found);
    }
    unlock_pool();
    return found;
}

void android_jni_pin_object(jobject object)
{
    handle_entry *entry = entry_of(object);
    if (entry != NULL) {
        entry->pinned = 1;
    }
}

void android_jni_retain(jobject object)
{
    handle_entry *entry = NULL;
    lock_pool();
    entry = entry_of(object);
    if (entry != NULL) {
        entry->references++;
    }
    unlock_pool();
}

void android_jni_release(jobject object)
{
    lock_pool();
    drop_reference(entry_of(object));
    unlock_pool();
}

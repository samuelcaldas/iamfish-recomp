/* System properties, locale queries, C runtime hooks and abort helpers. */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "android_config.h"
#include "android_libc.h"
#include "android_log.h"

#define PROPERTY_VALUE_CAPACITY 92
#define PROPERTY_MAX_NAME 32

typedef struct {
    const char *name;
    const char *value;
} property_entry;

static const property_entry PROPERTIES[] = {
    {"ro.build.version.sdk", "29"},
    {"ro.build.version.release", ANDROID_RELEASE_NAME},
    {"ro.product.cpu.abi", "arm64-v8a"},
    {"ro.product.model", "Nintendo Switch"},
    {"ro.build.type", "user"},
};

#define PROPERTY_COUNT (sizeof PROPERTIES / sizeof PROPERTIES[0])

static const property_entry *property_named(const char *name)
{
    size_t index = 0;
    if (name == NULL) {
        return NULL;
    }
    for (index = 0; index < PROPERTY_COUNT; index++) {
        if (strcmp(PROPERTIES[index].name, name) == 0) {
            return &PROPERTIES[index];
        }
    }
    return NULL;
}

int android_system_property_get(const char *name, char *value)
{
    const property_entry *entry = property_named(name);
    size_t length = 0;
    if (entry == NULL) {
        value[0] = '\0';
        return 0;
    }
    length = strlen(entry->value);
    if (length >= PROPERTY_VALUE_CAPACITY) {
        length = PROPERTY_VALUE_CAPACITY - 1;
    }
    memcpy(value, entry->value, length);
    value[length] = '\0';
    return (int)length;
}

const void *android_system_property_find(const char *name)
{
    return property_named(name);
}

int android_system_property_read(const void *info, char *name, char *value)
{
    const property_entry *entry = info;
    if (entry == NULL) {
        return 0;
    }
    snprintf(name, PROPERTY_MAX_NAME, "%s", entry->name);
    return android_system_property_get(entry->name, value);
}

int android_ctype_mb_cur_max(void)
{
    return 1;
}

const char *android_basename(char *path)
{
    char *slash = NULL;
    if (path == NULL || path[0] == '\0') {
        return ".";
    }
    slash = strrchr(path, '/');
    return slash != NULL ? slash + 1 : path;
}

const char *android_gai_strerror(int code)
{
    (void)code;
    return "name resolution is not available on Switch";
}

int android_cxa_finalize(void *handle)
{
    (void)handle;
    return 0;
}

void android_stack_chk_fail(void)
{
    android_log_write(ANDROID_LOG_FATAL, "libc", "stack smashing detected");
    abort();
}

void android_set_abort_message(const char *message)
{
    (void)message;
}

/* dlopen family. Libraries are loaded by the loader from IAMFISH_DATA_ROOT/lib, so a handle
 * is the library's file name. System names Unity opens (libvulkan, libOpenSLES, ...) are
 * either served by the export tables or fail with a dlerror message. */
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#include "android_dl.h"
#include "android_hooks.h"
#include "iamfish_exports.h"

#define ERROR_CAPACITY 256
#define NAME_CAPACITY 128
#define MAX_HANDLES 16

static char last_error[ERROR_CAPACITY];
static int has_error = 0;
static char handle_names[MAX_HANDLES][NAME_CAPACITY];
static size_t handle_count = 0;
static const char BUILTIN_HANDLE_TAG[] = "builtin";

static const char *const BUILTIN_NAMES[] = {
    "libc.so", "libm.so", "libdl.so", "liblog.so", "libandroid.so",
    "libEGL.so", "libGLESv2.so", "libGLESv3.so", "libz.so",
};

static const char *const UNAVAILABLE_NAMES[] = {
    "libvulkan.so", "libmediandk.so", "libOpenSLES.so",
};

#define COUNT_OF(list) (sizeof(list) / sizeof((list)[0]))

static void set_error(const char *message)
{
    snprintf(last_error, sizeof last_error, "%s", message);
    has_error = 1;
}

static const char *base_name(const char *path)
{
    const char *slash = strrchr(path, '/');
    return slash != NULL ? slash + 1 : path;
}

static int name_in(const char *name, const char *const *list, size_t count)
{
    size_t index = 0;
    for (index = 0; index < count; index++) {
        if (strcmp(name, list[index]) == 0) {
            return 1;
        }
    }
    return 0;
}

static int is_builtin(const void *handle)
{
    return handle == (const void *)BUILTIN_HANDLE_TAG;
}

static const char *handle_library(const void *handle)
{
    return (const char *)handle;
}

static void *remember_library(const char *name)
{
    size_t index = 0;
    for (index = 0; index < handle_count; index++) {
        if (strcmp(handle_names[index], name) == 0) {
            return handle_names[index];
        }
    }
    if (handle_count == MAX_HANDLES || strlen(name) >= NAME_CAPACITY) {
        set_error("dlopen failed: too many libraries open");
        return NULL;
    }
    snprintf(handle_names[handle_count], NAME_CAPACITY, "%s", name);
    return handle_names[handle_count++];
}

/* The loader passes a LoaderPhdrInfo for each library. */
static int has_name(const LoaderPhdrInfo *info, size_t size, void *data)
{
    const char *loaded = info->name;
    (void)size;
    return strcmp(base_name(loaded), (const char *)data) == 0;
}

/* Unity tries optional libraries, such as graphics debuggers, and uses whatever opens. */
static void *open_loaded_library(const char *name)
{
    char message[ERROR_CAPACITY];
    if (android_dl_iterate_phdr((void *)has_name, (void *)name) != 0) {
        return remember_library(name);
    }
    snprintf(message, sizeof message, "dlopen failed: library \"%s\" not found", name);
    set_error(message);
    return NULL;
}

static void *open_system_name(const char *name, int *routed)
{
    char message[ERROR_CAPACITY];
    *routed = 1;
    if (name_in(name, BUILTIN_NAMES, COUNT_OF(BUILTIN_NAMES))) {
        return (void *)BUILTIN_HANDLE_TAG;
    }
    if (name_in(name, UNAVAILABLE_NAMES, COUNT_OF(UNAVAILABLE_NAMES))) {
        snprintf(message, sizeof message, "dlopen failed: library \"%s\" not found", name);
        set_error(message);
        return NULL;
    }
    *routed = 0;
    return NULL;
}

void *android_dlopen(const char *path, int flags)
{
    const char *name = NULL;
    void *handle = NULL;
    int routed = 0;
    (void)flags;
    has_error = 0;
    if (path == NULL) {
        return (void *)BUILTIN_HANDLE_TAG;
    }
    name = base_name(path);
    handle = open_system_name(name, &routed);
    if (routed) {
        return handle;
    }
    return open_loaded_library(name);
}

/* Unity finds every GL function with dlsym on its own handle, where Android's linker sees libGLESv2. */
static void *builtin_symbol(const char *name)
{
    void *symbol = iamfish_find_symbol(name);
    if (symbol != NULL || iamfish_graphics_symbol == NULL) {
        return symbol;
    }
    return iamfish_graphics_symbol(name);
}

static void *symbol_address(void *handle, const char *name)
{
    uint64_t address = 0;
    if (handle == NULL || is_builtin(handle)) {
        return builtin_symbol(name);
    }
    if (loader_symbol_in_library == NULL) {
        return NULL;
    }
    address = loader_symbol_in_library(handle_library(handle), name);
    return (void *)(uintptr_t)address;
}

void *android_dlsym(void *handle, const char *name)
{
    void *symbol = NULL;
    char message[ERROR_CAPACITY];
    has_error = 0;
    if (name == NULL) {
        set_error("dlsym failed: no name");
        return NULL;
    }
    symbol = symbol_address(handle, name);
    if (symbol == NULL) {
        snprintf(message, sizeof message, "undefined symbol: %s", name);
        set_error(message);
    }
    return symbol;
}

int android_dlclose(void *handle)
{
    (void)handle;
    return 0;
}

char *android_dlerror(void)
{
    if (!has_error) {
        return NULL;
    }
    has_error = 0;
    return last_error;
}

int android_dladdr(const void *address, void *info)
{
    (void)address;
    (void)info;
    return 0;
}

int android_dl_iterate_phdr(void *callback, void *data)
{
    if (loader_iterate_phdr == NULL) {
        return 0;
    }
    return loader_iterate_phdr((LoaderPhdrCallback)callback, data);
}

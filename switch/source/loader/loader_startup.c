#include <stdio.h>

#include "iamfish_exports.h"
#include "init_runner.h"
#include "loader_api.h"
#include "loader_mem_backend.h"
#include "loader_module_load.h"
#include "loader_platform.h"
#include "loader_registry.h"
#include "loader_startup.h"

#define PATH_MAX_BYTES 512u

static int join_path(char *out, const char *dir, const char *name) {
    int written = snprintf(out, PATH_MAX_BYTES, "%s/%s", dir, name);
    return written > 0 && (size_t)written < PATH_MAX_BYTES;
}

static LoaderStatus check_one(const char *lib_dir, const char *name) {
    char path[PATH_MAX_BYTES];
    FILE *file;
    if (!join_path(path, lib_dir, name)) {
        return LOADER_ERR_IO;
    }
    file = fopen(path, "rb");
    if (file == NULL) {
        iamfish_log("missing library: %s", path);
        return LOADER_ERR_IO;
    }
    fclose(file);
    return LOADER_OK;
}

LoaderStatus loader_preflight(const char *lib_dir, const char *const *names, size_t count) {
    LoaderStatus result = LOADER_OK;
    for (size_t i = 0; i < count; i++) {
        if (check_one(lib_dir, names[i]) != LOADER_OK) {
            result = LOADER_ERR_IO;
        }
    }
    return result;
}

/* Opens the library and reports its size; the stream is rewound to the start. */
static LoaderStatus open_and_size(const char *path, FILE **file, uint64_t *size) {
    long end;
    *file = fopen(path, "rb");
    if (*file == NULL) {
        return LOADER_ERR_IO;
    }
    if (fseek(*file, 0, SEEK_END) != 0 || (end = ftell(*file)) <= 0 || fseek(*file, 0, SEEK_SET) != 0) {
        fclose(*file);
        *file = NULL;
        return LOADER_ERR_IO;
    }
    *size = (uint64_t)end;
    return LOADER_OK;
}

static LoaderStatus load_one(const char *lib_dir, const char *name, const LoaderMemBackend *backend) {
    char path[PATH_MAX_BYTES];
    FILE *file = NULL;
    uint64_t size = 0;
    LoaderModule module;
    LoaderModule *stored = NULL;
    LoaderStatus status;
    if (!join_path(path, lib_dir, name)) {
        return LOADER_ERR_IO;
    }
    if ((status = open_and_size(path, &file, &size)) != LOADER_OK) {
        iamfish_log("cannot open library: %s", path);
        return status;
    }
    status = loader_module_load(file, size, name, backend, &module);
    fclose(file);
    if (status != LOADER_OK) {
        return status;
    }
    if ((status = loader_registry_add(&module, &stored)) != LOADER_OK) {
        return status;
    }
    status = loader_run_initializers(stored);
    if (status == LOADER_OK) {
        status = loader_run_jni_onload(stored, iamfish_jni_vm());
    }
    return status;
}

static LoaderStatus run_module_init(void) {
    if (iamfish_android_init() != 0 || iamfish_game_init() != 0) {
        iamfish_log("module start-up failed");
        return LOADER_ERR_INIT_FAILED;
    }
    return LOADER_OK;
}

LoaderStatus loader_startup(const char *lib_dir, const char *const *names, size_t count) {
    const LoaderMemBackend *backend = loader_mem_backend();
    LoaderStatus status = run_module_init();
    for (size_t i = 0; status == LOADER_OK && i < count; i++) {
        status = load_one(lib_dir, names[i], backend);
        if (status != LOADER_OK) {
            iamfish_log("%s: start-up stopped: %s", names[i], loader_status_name(status));
        }
    }
    return status;
}

LoaderStatus loader_startup_optional(const char *lib_dir, const char *name) {
    LoaderStatus status;
    if (check_one(lib_dir, name) != LOADER_OK) {
        return LOADER_OK;
    }
    status = load_one(lib_dir, name, loader_mem_backend());
    if (status != LOADER_OK) {
        iamfish_log("%s: not loaded: %s", name, loader_status_name(status));
    }
    return status;
}

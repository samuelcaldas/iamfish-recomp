/*
 * Host probe for the portable loader core. Loads one AArch64 shared object into a plain buffer
 * (runtime base 0x7100000000, so the write view and the runtime view differ) and prints facts
 * as "key=value" lines on stdout. Used by tests/test_switch_loader_core.py.
 *
 * Usage: probe <library.so> [--slot VADDR_HEX]... [--symbol NAME]...
 *   --slot    prints slot=<vaddr>:<64-bit value in the loaded image>
 *   --symbol  prints symbol=<name>:<address through iamfish_find_symbol, 0 if none>
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "iamfish_exports.h"
#include "loader_module_load.h"
#include "loader_registry.h"
#include "loader_resolve.h"
#include "loader_unresolved.h"

typedef struct {
    int argc;
    char **argv;
    int index;
} ArgCursor;

static void print_slots(const LoaderModule *module, const ArgCursor *args) {
    const uint8_t *view = NULL;
    uint64_t view_size = 0;
    (void)args;
    if (!loader_buffer_last_view(&view, &view_size)) {
        return;
    }
    for (int i = 0; i < args->argc; i++) {
        if (strcmp(args->argv[i], "--slot") == 0 && i + 1 < args->argc) {
            uint64_t vaddr = strtoull(args->argv[i + 1], NULL, 16);
            uint64_t value = 0;
            if (vaddr >= module->layout.min_vaddr && vaddr - module->layout.min_vaddr + 8 <= view_size) {
                for (int b = 7; b >= 0; b--) {
                    value = (value << 8) | view[vaddr - module->layout.min_vaddr + (uint64_t)b];
                }
            }
            printf("slot=%s:0x%llx\n", args->argv[i + 1], (unsigned long long)value);
        }
    }
}

static void print_symbols(const ArgCursor *args) {
    for (int i = 0; i < args->argc; i++) {
        if (strcmp(args->argv[i], "--symbol") == 0 && i + 1 < args->argc) {
            printf("symbol=%s:0x%llx\n", args->argv[i + 1],
                   (unsigned long long)(uintptr_t)iamfish_find_symbol(args->argv[i + 1]));
        }
    }
}

static void print_facts(const LoaderModule *module, const char *name) {
    size_t unresolved = loader_unresolved_count();
    printf("name=%s\n", name);
    printf("bias=0x%llx\n", (unsigned long long)module->bias);
    printf("spans=%zu\n", module->layout.span_count);
    printf("image_size=0x%llx\n", (unsigned long long)module->layout.size);
    printf("init_count=%zu\n", module->init_count);
    for (size_t i = 0; i < module->init_count; i++) {
        printf("init=0x%llx\n", (unsigned long long)module->init_funcs[i]);
    }
    printf("unresolved_count=%zu\n", unresolved);
    for (size_t i = 0; i < unresolved; i++) {
        printf("unresolved=%s\n", loader_unresolved_name(i));
    }
}

static FILE *open_with_size(const char *path, uint64_t *size) {
    FILE *file = fopen(path, "rb");
    long end;
    if (file == NULL || fseek(file, 0, SEEK_END) != 0 || (end = ftell(file)) < 0 || fseek(file, 0, SEEK_SET) != 0) {
        return NULL;
    }
    *size = (uint64_t)end;
    return file;
}

int main(int argc, char **argv) {
    FILE *file;
    LoaderModule module;
    LoaderModule *stored = NULL;
    LoaderStatus status;
    uint64_t size = 0;
    ArgCursor args = {argc - 2, argv + 2, 0};
    const char *base = argc >= 2 ? strrchr(argv[1], '/') : NULL;
    if (argc < 2) {
        fprintf(stderr, "usage: probe <library.so> [--slot HEX] [--symbol NAME]\n");
        return 2;
    }
    file = open_with_size(argv[1], &size);
    if (file == NULL) {
        fprintf(stderr, "cannot open %s\n", argv[1]);
        return 2;
    }
    status = loader_module_load(file, size, base != NULL ? base + 1 : argv[1], loader_buffer_backend(), &module);
    fclose(file);
    printf("status=%s\n", loader_status_name(status));
    if (status != LOADER_OK) {
        return 1;
    }
    if (loader_registry_add(&module, &stored) != LOADER_OK) {
        return 3;
    }
    print_facts(stored, stored->name);
    print_slots(stored, &args);
    print_symbols(&args);
    return 0;
}

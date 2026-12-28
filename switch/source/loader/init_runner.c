#include <stdint.h>

#include "elf_symbols.h"
#include "iamfish_exports.h"
#include "init_runner.h"

#define JNI_VERSION_FLOOR 0x00010000

typedef void (*InitFunc)(int argc, char **argv, char **envp);
typedef int32_t (*JniOnLoadFunc)(void *vm, void *reserved);

LoaderStatus loader_run_initializers(const LoaderModule *module) {
    for (size_t i = 0; i < module->init_count; i++) {
        ((InitFunc)(uintptr_t)module->init_funcs[i])(0, NULL, NULL);
    }
    iamfish_log("%s: %zu initializers ran", module->name, module->init_count);
    return LOADER_OK;
}

static uint64_t jni_onload_address(const LoaderModule *module) {
    size_t index = elf_symbols_find(&module->symbols, "JNI_OnLoad");
    if (index == 0) {
        return 0;
    }
    return loader_module_address(module, module->symbols.syms[index].value);
}

LoaderStatus loader_run_jni_onload(const LoaderModule *module, void *vm) {
    uint64_t address = jni_onload_address(module);
    int32_t version;
    if (address == 0) {
        return LOADER_OK;
    }
    if (vm == NULL) {
        iamfish_log("%s: JNI_OnLoad skipped, no JavaVM from the Android layer", module->name);
        return LOADER_OK;
    }
    version = ((JniOnLoadFunc)(uintptr_t)address)(vm, NULL);
    iamfish_log("%s: JNI_OnLoad returned 0x%x", module->name, (unsigned)version);
    if (version < JNI_VERSION_FLOOR) {
        return LOADER_ERR_INIT_FAILED;
    }
    return LOADER_OK;
}

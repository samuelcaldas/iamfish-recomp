/* Runs a library's initializers (DT_INIT, DT_INIT_ARRAY) and its JNI_OnLoad. */
#ifndef IAMFISH_INIT_RUNNER_H
#define IAMFISH_INIT_RUNNER_H

#include "loader_module.h"
#include "loader_status.h"

LoaderStatus loader_run_initializers(const LoaderModule *module);

/* Calls JNI_OnLoad(vm, NULL) when the library exports it. A missing VM skips the call with a log line. */
LoaderStatus loader_run_jni_onload(const LoaderModule *module, void *vm);

#endif /* IAMFISH_INIT_RUNNER_H */

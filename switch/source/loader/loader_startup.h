/* Start-up sequence: module init, then each library in order (load, initializers, JNI_OnLoad). */
#ifndef IAMFISH_LOADER_STARTUP_H
#define IAMFISH_LOADER_STARTUP_H

#include <stddef.h>

#include "loader_status.h"

/* Checks that every named library exists in lib_dir. Logs each missing one; returns LOADER_ERR_IO if any. */
LoaderStatus loader_preflight(const char *lib_dir, const char *const *names, size_t count);

/* Runs iamfish_android_init and iamfish_game_init, then loads the libraries in the given order. */
LoaderStatus loader_startup(const char *lib_dir, const char *const *names, size_t count);

/* Loads one more library after loader_startup when its file exists. An absent file is not an error. */
LoaderStatus loader_startup_optional(const char *lib_dir, const char *name);

#endif /* IAMFISH_LOADER_STARTUP_H */

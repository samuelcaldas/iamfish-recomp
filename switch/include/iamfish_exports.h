/* Contract between the loader and the modules that provide symbols to the Android libraries. */
#ifndef IAMFISH_EXPORTS_H
#define IAMFISH_EXPORTS_H

#include <stddef.h>

#define IAMFISH_DATA_ROOT "sdmc:/switch/iamfish"

typedef struct {
    const char *name;    /* symbol as imported by the .so */
    const void *address; /* function or object */
} IamFishExport;

typedef struct {
    const IamFishExport *entries;
    size_t count;
} IamFishExportTable;

/* The loader searches the tables in this order: game, android. The first match wins. */
IamFishExportTable iamfish_game_exports(void);
IamFishExportTable iamfish_android_exports(void);

/* Module start-up, called once before any library initializer runs. Return 0 on success. */
int iamfish_android_init(void);
int iamfish_game_init(void);

/* Provided by the loader: address of a symbol in a loaded library or in the tables, or NULL. */
void *iamfish_find_symbol(const char *name);

/* Provided by the loader: one line to the log file. Safe from any thread. */
void iamfish_log(const char *format, ...) __attribute__((format(printf, 1, 2)));

/* Provided by the Android layer: a JavaVM pointer and the activity object for JNI_OnLoad and Unity's natives. */
void *iamfish_jni_vm(void);
void *iamfish_jni_env(void);
void *iamfish_jni_activity(void);

/* Provided by the Android layer: drive the Unity player after both libraries are loaded.
 * start returns 0 on success. render_frame returns 0 when the game asks to quit. */
int iamfish_android_start_player(void);
int iamfish_android_render_frame(void);
void iamfish_android_stop_player(void);

/* Provided by the game module: the native window handle EGL and ANativeWindow use. */
void *iamfish_native_window(void);

#endif

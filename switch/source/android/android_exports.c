/* The Android export table: every name the Android libraries import from the Switch side.
 * Entries come from android_exports_libc.inc and android_exports_system.inc; the stubs are
 * listed in android_stubs.def. The loader searches this table after the game table. */
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <locale.h>
#include <malloc.h>
#include <math.h>
#include <setjmp.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>
#include <utime.h>
#include <wchar.h>
#include <wctype.h>
#include <ctype.h>

#include "android_dl.h"
#include "android_jni.h"
#include "android_libandroid.h"
#include "android_libc.h"
#include "android_libc_runtime.h"
#include "android_log.h"
#include "android_memory_meter.h"
#include "android_pthread.h"
#include "android_pthread_sync.h"
#include "android_read_meter.h"
#include "android_sensors.h"
#include "android_stubs.h"
#include "iamfish_exports.h"

/* Newlib declares no __cxa_atexit prototype; the ABI is the usual (fn, arg, dso). */
extern int __cxa_atexit(void (*function)(void *), void *argument, void *dso);

/* Locale and GNU string names that newlib declares only under feature macros. */
extern int vasprintf(char **, const char *, __builtin_va_list);
extern void *memrchr(const void *, int, size_t);
extern long double strtold_l(const char *, char **, locale_t);
extern unsigned long long strtoull_l(const char *, char **, int, locale_t);
extern long long strtoll_l(const char *, char **, int, locale_t);

extern char **environ;

/* zlib comes from the devkitPro portlib (-lz); declared here because zlib.h is not in the base image. */
extern void inflate(void);
extern void inflateEnd(void);
extern void inflateInit2_(void);
extern void inflateInit_(void);
extern void zlibVersion(void);

static const IamFishExport ANDROID_EXPORTS[] = {
#include "android_exports_libc.inc"
#include "android_exports_system.inc"
#include "android_exports_runtime.inc"
#define ANDROID_STUB(name) {#name, (const void *)android_stub_##name},
#define ANDROID_STUB_ERR(name) {#name, (const void *)android_stub_##name},
#include "android_stubs.def"
#undef ANDROID_STUB
#undef ANDROID_STUB_ERR
};

IamFishExportTable iamfish_android_exports(void)
{
    IamFishExportTable table;
    table.entries = ANDROID_EXPORTS;
    table.count = sizeof ANDROID_EXPORTS / sizeof ANDROID_EXPORTS[0];
    return table;
}

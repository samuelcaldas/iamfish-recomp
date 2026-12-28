/* dlopen family for the Android libraries. Libraries come from the loader; the Android
 * system libraries that Unity names are served from the export tables. */
#ifndef IAMFISH_ANDROID_DL_H
#define IAMFISH_ANDROID_DL_H

#define ANDROID_RTLD_LAZY 0x1
#define ANDROID_RTLD_NOW 0x2

void *android_dlopen(const char *path, int flags);
void *android_dlsym(void *handle, const char *name);
int android_dlclose(void *handle);
char *android_dlerror(void);
int android_dladdr(const void *address, void *info);
int android_dl_iterate_phdr(void *callback, void *data);

#endif /* IAMFISH_ANDROID_DL_H */

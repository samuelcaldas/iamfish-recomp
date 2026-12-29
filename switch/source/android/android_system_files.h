/* The /proc and /sys files that Unity reads to learn about cores and memory. */
#ifndef IAMFISH_ANDROID_SYSTEM_FILES_H
#define IAMFISH_ANDROID_SYSTEM_FILES_H

/* Writes them below ROOT/system, where android_map_path sends /proc and /sys. Returns 0 on success. */
int android_system_files_write(const char *root, unsigned long long total_bytes, unsigned long long free_bytes);

/* The same with the memory of this console (android_system_files_nx.c). */
void android_system_files_prepare(void);

#endif /* IAMFISH_ANDROID_SYSTEM_FILES_H */

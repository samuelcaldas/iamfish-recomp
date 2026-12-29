/* Android (bionic) entry points for C library functions whose ABI differs from devkitA64's
 * newlib. Each wrapper translates paths, structs, flags or errno, then calls newlib. */
#ifndef IAMFISH_ANDROID_LIBC_H
#define IAMFISH_ANDROID_LIBC_H

#include <stdarg.h>
#include <stdint.h>
#include <stddef.h>

#include "android_bionic.h"

/* Files and paths (android_libc_files.c) */
int android_open(const char *path, int flags, ...);
void *android_fopen(const char *path, const char *mode);
int android_stat(const char *path, bionic_stat *out);
int android_lstat(const char *path, bionic_stat *out);
int android_fstat(int fd, bionic_stat *out);
void *android_opendir(const char *path);
bionic_dirent *android_readdir(void *dir);
int android_mkdir(const char *path, unsigned int mode);
int android_rmdir(const char *path);
int android_unlink(const char *path);
int android_remove(const char *path);
int android_rename(const char *from, const char *to);
int android_access(const char *path, int mode);
int android_chmod(const char *path, unsigned int mode);
int android_truncate(const char *path, int64_t length);
int android_utime(const char *path, const void *times);
char *android_realpath(const char *path, char *resolved);
int android_statfs(const char *path, void *out);
int64_t android_lseek64(int fd, int64_t offset, int whence);
int android_fcntl(int fd, int command, ...);

/* stdio (android_libc_stdio.c) */
extern unsigned char android_sF[];
int android_fclose(void *file);
size_t android_fread(void *buffer, size_t size, size_t count, void *file);
size_t android_fwrite(const void *buffer, size_t size, size_t count, void *file);
int android_fseek(void *file, long offset, int whence);
int android_fseeko(void *file, int64_t offset, int whence);
long android_ftell(void *file);
int64_t android_ftello(void *file);
int android_feof(void *file);
int android_ferror(void *file);
void android_clearerr(void *file);
int android_fflush(void *file);
char *android_fgets(char *buffer, int size, void *file);
int android_fputs(const char *text, void *file);
int android_fputc(int character, void *file);
int android_getc(void *file);
int android_ungetc(int character, void *file);
int android_setvbuf(void *file, char *buffer, int mode, size_t size);
int android_fprintf(void *file, const char *format, ...);
int android_vfprintf(void *file, const char *format, va_list args);
int android_fscanf(void *file, const char *format, ...);

/* System and process (android_libc_sys.c) */
long android_sysconf(int name);
int android_getpagesize(void);
int android_getpid(void);
int android_gettid(void);
int android_getuid(void);
int android_getpriority(int which, int who);
int android_setpriority(int which, int who, int value);
int android_getrusage(int who, void *usage);
int android_prctl(int option, ...);
long android_syscall(long number, ...);
int android_sched_getaffinity(int pid, size_t size, void *mask);
int android_sched_setaffinity(int pid, size_t size, const void *mask);
int android_sigemptyset(void *set);
int android_sigaltstack(const void *stack, void *old);
int android_raise(int signal);
void android_fd_set_check(int fd, void *set, size_t size);
int android_fd_isset_check(int fd, const void *set, size_t size);

/* Time (android_libc_time.c) */
int android_clock_gettime(int clock_id, void *timespec);
int android_usleep(unsigned int microseconds);
int android_sched_yield(void);

/* Memory (android_libc_mem.c) */
void *android_mmap(void *address, size_t length, int prot, int flags, int fd, int64_t offset);
int android_munmap(void *address, size_t length);
int android_mprotect(void *address, size_t length, int prot);
int android_madvise(void *address, size_t length, int advice);

/* Properties, locale, runtime (android_libc_misc.c) */
int android_system_property_get(const char *name, char *value);
const void *android_system_property_find(const char *name);
int android_system_property_read(const void *info, char *name, char *value);
int android_ctype_mb_cur_max(void);
const char *android_basename(char *path);
int android_cxa_finalize(void *handle);
const char *android_gai_strerror(int code);
int *android_errno_location(void);
void android_stack_chk_fail(void);
void android_set_abort_message(const char *message);

/* The lock of the mapping table. The holder may take it again. */
void android_mappings_lock(void);
void android_mappings_unlock(void);

#endif /* IAMFISH_ANDROID_LIBC_H */

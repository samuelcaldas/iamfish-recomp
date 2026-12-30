/* stdio. libunity holds FILE pointers into the Android __sF table (fixed 152-byte stride).
 * Those slots map to newlib's stdin, stdout and stderr; every other FILE is newlib's own. */
#include <stdarg.h>
#include <errno.h>
#include <stdio.h>
#include <stdint.h>
#include <string.h>

#include "android_bionic.h"
#include "android_errno.h"
#include "android_libc.h"
#include "android_pthread.h"
#include "android_read_meter.h"

#define STANDARD_STREAMS 3

unsigned char android_sF[STANDARD_STREAMS * BIONIC_FILE_SIZE];

static FILE *standard_stream(size_t index)
{
    if (index == 0) {
        return stdin;
    }
    return index == 1 ? stdout : stderr;
}

static FILE *as_file(void *file)
{
    unsigned char *slot = file;
    ptrdiff_t offset = slot - android_sF;
    if (offset < 0 || offset >= (ptrdiff_t)sizeof android_sF) {
        return file;
    }
    if (offset % BIONIC_FILE_SIZE != 0) {
        return NULL;
    }
    return standard_stream((size_t)(offset / BIONIC_FILE_SIZE));
}

static int fail_with_errno(void)
{
    *android_errno_slot() = android_errno_from_newlib(errno);
    return -1;
}

int android_fclose(void *file)
{
    FILE *target = as_file(file);
    if (target == NULL) {
        return -1;
    }
    return fclose(target) != 0 ? fail_with_errno() : 0;
}

size_t android_fread(void *buffer, size_t size, size_t count, void *file)
{
    FILE *target = as_file(file);
    uint64_t begun = android_read_meter_begin();
    size_t got = target == NULL ? 0 : fread(buffer, size, count, target);
    android_read_meter_add(begun, got * size);
    return got;
}

size_t android_fwrite(const void *buffer, size_t size, size_t count, void *file)
{
    FILE *target = as_file(file);
    return target == NULL ? 0 : fwrite(buffer, size, count, target);
}

int android_fseek(void *file, long offset, int whence)
{
    FILE *target = as_file(file);
    return target == NULL ? -1 : fseek(target, offset, whence);
}

int android_fseeko(void *file, int64_t offset, int whence)
{
    FILE *target = as_file(file);
    return target == NULL ? -1 : fseeko(target, (off_t)offset, whence);
}

long android_ftell(void *file)
{
    FILE *target = as_file(file);
    return target == NULL ? -1L : ftell(target);
}

int64_t android_ftello(void *file)
{
    FILE *target = as_file(file);
    return target == NULL ? -1 : (int64_t)ftello(target);
}

int android_feof(void *file)
{
    FILE *target = as_file(file);
    return target == NULL ? 1 : feof(target);
}

int android_ferror(void *file)
{
    FILE *target = as_file(file);
    return target == NULL ? 1 : ferror(target);
}

void android_clearerr(void *file)
{
    FILE *target = as_file(file);
    if (target != NULL) {
        clearerr(target);
    }
}

int android_fflush(void *file)
{
    FILE *target = as_file(file);
    return target == NULL ? -1 : fflush(target);
}

char *android_fgets(char *buffer, int size, void *file)
{
    FILE *target = as_file(file);
    return target == NULL ? NULL : fgets(buffer, size, target);
}

int android_fputs(const char *text, void *file)
{
    FILE *target = as_file(file);
    return target == NULL ? -1 : fputs(text, target);
}

int android_fputc(int character, void *file)
{
    FILE *target = as_file(file);
    return target == NULL ? -1 : fputc(character, target);
}

int android_getc(void *file)
{
    FILE *target = as_file(file);
    return target == NULL ? -1 : fgetc(target);
}

int android_ungetc(int character, void *file)
{
    FILE *target = as_file(file);
    return target == NULL ? -1 : ungetc(character, target);
}

int android_setvbuf(void *file, char *buffer, int mode, size_t size)
{
    FILE *target = as_file(file);
    return target == NULL ? -1 : setvbuf(target, buffer, mode, size);
}

int android_fprintf(void *file, const char *format, ...)
{
    FILE *target = as_file(file);
    va_list args;
    int written = 0;
    if (target == NULL) {
        return -1;
    }
    va_start(args, format);
    written = vfprintf(target, format, args);
    va_end(args);
    return written;
}

int android_vfprintf(void *file, const char *format, va_list args)
{
    FILE *target = as_file(file);
    return target == NULL ? -1 : vfprintf(target, format, args);
}

int android_fscanf(void *file, const char *format, ...)
{
    FILE *target = as_file(file);
    va_list args;
    int matched = 0;
    if (target == NULL) {
        return -1;
    }
    va_start(args, format);
    matched = vfscanf(target, format, args);
    va_end(args);
    return matched;
}

/* liblog: Android log priorities and the line format written through iamfish_log. */
#ifndef IAMFISH_ANDROID_LOG_H
#define IAMFISH_ANDROID_LOG_H

#include <stdarg.h>
#include <stddef.h>

#define ANDROID_LOG_VERBOSE 2
#define ANDROID_LOG_DEBUG 3
#define ANDROID_LOG_INFO 4
#define ANDROID_LOG_WARN 5
#define ANDROID_LOG_ERROR 6
#define ANDROID_LOG_FATAL 7

/* Writes "I/tag: message" style text. Returns the length, or -1 when it does not fit. */
int android_format_log_line(char *out, size_t out_size, int priority, const char *tag, const char *message);

/* Writes the line to iamfish_log at most once per key; later calls with the key are silent. */
void android_log_once(const char *key, const char *message);

/* liblog entry points (bionic names are __android_log_*). Each writes one log line. */
int android_log_print(int priority, const char *tag, const char *format, ...);
int android_log_vprint(int priority, const char *tag, const char *format, va_list args);
int android_log_write(int priority, const char *tag, const char *text);

#endif /* IAMFISH_ANDROID_LOG_H */

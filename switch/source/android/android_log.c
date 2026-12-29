#include <stdio.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "android_log.h"
#include "iamfish_exports.h"

static char priority_letter(int priority)
{
    static const char LETTERS[] = "??VDIWEFF";
    if (priority < ANDROID_LOG_VERBOSE || priority > ANDROID_LOG_FATAL) {
        return '?';
    }
    return LETTERS[priority];
}

int android_format_log_line(char *out, size_t out_size, int priority, const char *tag, const char *message)
{
    int written = snprintf(out, out_size, "%c/%s: %s", priority_letter(priority),
                           tag != NULL ? tag : "", message != NULL ? message : "");
    if (written < 0 || (size_t)written >= out_size) {
        return -1;
    }
    return written;
}

#define ONCE_CAPACITY 512
#define LOG_LINE_CAPACITY 1024
#define LOG_PIECE_CAPACITY 900

static char *once_keys[ONCE_CAPACITY];
static size_t once_count = 0;

static int already_logged(const char *key)
{
    size_t index = 0;
    for (index = 0; index < once_count; index++) {
        if (strcmp(once_keys[index], key) == 0) {
            return 1;
        }
    }
    return 0;
}

static void remember(const char *key)
{
    size_t length = strlen(key) + 1;
    char *copy = NULL;
    if (once_count == ONCE_CAPACITY) {
        return;
    }
    copy = malloc(length);
    if (copy == NULL) {
        return;
    }
    memcpy(copy, key, length);
    once_keys[once_count++] = copy;
}

void android_log_once(const char *key, const char *message)
{
    if (key == NULL || already_logged(key)) {
        return;
    }
    remember(key);
    iamfish_log("%s: %s", message, key);
}

static const char *log_text(char *buffer, size_t size, const char *format, va_list args)
{
    vsnprintf(buffer, size, format, args);
    return buffer;
}

/* A long text, such as the timer list of the speed probe, becomes several lines: none of it is lost. */
static void emit(int priority, const char *tag, const char *text)
{
    char line[LOG_LINE_CAPACITY];
    char piece[LOG_PIECE_CAPACITY];
    const char *rest = text != NULL ? text : "";
    do {
        snprintf(piece, sizeof piece, "%s", rest);
        rest += strlen(piece);
        if (android_format_log_line(line, sizeof line, priority, tag, piece) < 0) {
            iamfish_log("log tag too long");
            return;
        }
        iamfish_log("%s", line);
    } while (*rest != '\0');
}

int android_log_vprint(int priority, const char *tag, const char *format, va_list args)
{
    char text[LOG_LINE_CAPACITY];
    emit(priority, tag, log_text(text, sizeof text, format, args));
    return (int)strlen(text);
}

int android_log_print(int priority, const char *tag, const char *format, ...)
{
    va_list args;
    int length = 0;
    va_start(args, format);
    length = android_log_vprint(priority, tag, format, args);
    va_end(args);
    return length;
}

int android_log_write(int priority, const char *tag, const char *text)
{
    emit(priority, tag, text);
    return (int)strlen(text);
}

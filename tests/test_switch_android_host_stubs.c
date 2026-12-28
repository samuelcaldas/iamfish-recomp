/* Host stand-ins for the functions the Android layer imports from the loader and the game.
 * Used only by the host drivers (test_switch_android_host.py); never linked into the .nro. */
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#include "iamfish_exports.h"

#define FAKE_SYMBOL_ADDRESS 0x1234u
#define FAKE_PHDR_ANSWER 0

void iamfish_log(const char *format, ...)
{
    (void)format;
}

void *iamfish_find_symbol(const char *name)
{
    if (strcmp(name, "strlen") == 0) {
        return (void *)strlen;
    }
    return NULL;
}

uint64_t loader_symbol_in_library(const char *library, const char *symbol)
{
    (void)library;
    return strcmp(symbol, "JNI_OnLoad") == 0 ? FAKE_SYMBOL_ADDRESS : 0;
}

int loader_iterate_phdr(int (*callback)(const void *info, size_t size, void *data), void *data)
{
    return callback(NULL, 0, data) + FAKE_PHDR_ANSWER;
}

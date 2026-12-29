#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "android_package.h"
#include "iamfish_exports.h"

#define PACKAGE_FILE IAMFISH_DATA_ROOT "/package.txt"
#define MAX_BYTES 1024

static void copy_value(char *out, size_t size, const char *value, size_t length)
{
    snprintf(out, size, "%.*s", (int)length, value);
}

static void read_line(const char *line, size_t length, android_package *out)
{
    const char *equals = memchr(line, '=', length);
    const char *value = equals != NULL ? equals + 1 : NULL;
    size_t key_length = equals != NULL ? (size_t)(equals - line) : 0;
    size_t value_length = equals != NULL ? length - key_length - 1 : 0;
    if (value == NULL) {
        return;
    }
    if (key_length == 12 && memcmp(line, "version_code", 12) == 0) {
        out->version_code = atoi(value);
    }
    if (key_length == 12 && memcmp(line, "version_name", 12) == 0) {
        copy_value(out->version_name, sizeof out->version_name, value, value_length);
    }
    if (key_length == 8 && memcmp(line, "build_id", 8) == 0) {
        copy_value(out->build_id, sizeof out->build_id, value, value_length);
    }
}

void android_package_parse(const char *text, android_package *out)
{
    const char *line = text;
    memset(out, 0, sizeof *out);
    out->version_code = 1;
    while (*line != '\0') {
        size_t length = strcspn(line, "\r\n");
        read_line(line, length, out);
        line += length;
        line += strspn(line, "\r\n");
    }
}

const android_package *android_package_get(void)
{
    static android_package package;
    static int loaded = 0;
    char text[MAX_BYTES + 1] = "";
    FILE *file = NULL;
    if (loaded) {
        return &package;
    }
    file = fopen(PACKAGE_FILE, "rb");
    if (file != NULL) {
        text[fread(text, 1, MAX_BYTES, file)] = '\0';
        fclose(file);
    }
    android_package_parse(text, &package);
    loaded = 1;
    iamfish_log("package: version %s (%d), build %s", package.version_name, package.version_code, package.build_id);
    return &package;
}

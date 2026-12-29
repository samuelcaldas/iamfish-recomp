/* Identity of the packaged game, read from package.txt on the SD card (scripts/switch/package_data.py). */
#ifndef IAMFISH_ANDROID_PACKAGE_H
#define IAMFISH_ANDROID_PACKAGE_H

typedef struct {
    int version_code;
    char version_name[32];
    char build_id[64]; /* Unity accepts an expansion file only when it carries this id */
} android_package;

/* Parses "key=value" lines; unknown keys are ignored. */
void android_package_parse(const char *text, android_package *out);
const android_package *android_package_get(void);

/* Player arguments from arguments.txt on the card, as `am start -e unity "..."` gives them on Android. "" without the file. */
const char *android_package_arguments(void);

#endif /* IAMFISH_ANDROID_PACKAGE_H */

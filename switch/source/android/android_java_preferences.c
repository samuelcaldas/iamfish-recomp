/* SharedPreferences, which holds Unity's PlayerPrefs. Kept in memory and written to one save file on
 * apply or commit. Values are text; Unity itself encodes keys and strings, so no line breaks occur. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "../game/game_bridge.h"
#include "android_java.h"

#define SAVE_NAME "playerprefs.txt"
#define MAX_PREFERENCES 1024
#define MAX_FILE_BYTES (1024 * 1024)
#define READER_CLASS "android/content/SharedPreferences"
#define EDITOR_CLASS "android/content/SharedPreferences$Editor"

typedef struct {
    char *key;
    char *value;
} preference;

static preference preferences[MAX_PREFERENCES];
static size_t preference_count = 0;
static int loaded = 0;

static size_t find_index(const char *key)
{
    size_t index = 0;
    while (index < preference_count && (key == NULL || strcmp(preferences[index].key, key) != 0)) {
        index++;
    }
    return index;
}

static void put(const char *key, const char *value)
{
    size_t index = find_index(key);
    if (key == NULL || value == NULL || index == MAX_PREFERENCES) {
        return;
    }
    if (index == preference_count) {
        preferences[index].key = strdup(key);
        preferences[index].value = NULL;
        preference_count++;
    }
    free(preferences[index].value);
    preferences[index].value = strdup(value);
}

static void remove_key(const char *key)
{
    size_t index = find_index(key);
    if (index == preference_count) {
        return;
    }
    free(preferences[index].key);
    free(preferences[index].value);
    preferences[index] = preferences[--preference_count];
}

static void read_lines(char *text)
{
    char *line = text;
    while (*line != '\0') {
        size_t length = strcspn(line, "\n");
        char *next = line + length + (line[length] == '\n');
        char *equals = NULL;
        line[length] = '\0';
        equals = strchr(line, '\t');
        if (equals != NULL) {
            *equals = '\0';
            put(line, equals + 1);
        }
        line = next;
    }
}

static void load_once(void)
{
    char *text = NULL;
    int32_t length = 0;
    if (loaded) {
        return;
    }
    loaded = 1;
    text = malloc(MAX_FILE_BYTES + 1);
    length = text != NULL ? iamfish_save_read(SAVE_NAME, text, MAX_FILE_BYTES) : -1;
    if (length > 0) {
        text[length] = '\0';
        read_lines(text);
    }
    free(text);
}

static int save_all(void)
{
    char *text = malloc(MAX_FILE_BYTES);
    size_t used = 0;
    size_t index = 0;
    int32_t written = -1;
    for (index = 0; text != NULL && index < preference_count; index++) {
        int length = snprintf(text + used, MAX_FILE_BYTES - used, "%s\t%s\n", preferences[index].key,
                              preferences[index].value);
        if (length < 0 || (size_t)length >= MAX_FILE_BYTES - used) {
            android_log_once("prefs-full", "preferences do not fit the save file");
            free(text);
            return 0;
        }
        used += (size_t)length;
    }
    if (text != NULL) {
        written = iamfish_save_write(SAVE_NAME, text, used);
    }
    free(text);
    return written >= 0;
}

static const char *value_of(jobject key)
{
    size_t index = 0;
    load_once();
    index = find_index(android_jni_object_text(key));
    return index < preference_count ? preferences[index].value : NULL;
}

static jvalue put_text(jobject self, jobject key, const char *value)
{
    load_once();
    put(android_jni_object_text(key), value);
    return java_self(self);
}

static jvalue put_number(jobject self, jobject key, double number, const char *format)
{
    char text[40];
    snprintf(text, sizeof text, format, number);
    return put_text(self, key, text);
}

JAVA_METHOD(get_preferences) { JAVA_UNUSED(); return java_object(android_jni_new_object(READER_CLASS, NULL)); }
JAVA_METHOD(edit) { JAVA_UNUSED(); return java_object(android_jni_new_object(EDITOR_CLASS, NULL)); }
JAVA_METHOD(contains) { (void)self; return java_bool(value_of(args[0].l) != NULL); }

JAVA_METHOD(get_int)
{
    const char *value = value_of(args[0].l);
    (void)self;
    return java_int(value != NULL ? (jint)strtol(value, NULL, 10) : args[1].i);
}

JAVA_METHOD(get_float)
{
    const char *value = value_of(args[0].l);
    (void)self;
    return java_float(value != NULL ? strtof(value, NULL) : args[1].f);
}

JAVA_METHOD(get_boolean)
{
    const char *value = value_of(args[0].l);
    (void)self;
    return java_bool(value != NULL ? value[0] == '1' : args[1].z);
}

/* Bundle.getString has the same name and signature. */
static int is_bundle(jobject self)
{
    const char *name = android_jni_object_class(self);
    return name != NULL && strcmp(name, "android/os/Bundle") == 0;
}

JAVA_METHOD(get_string)
{
    const char *value = is_bundle(self) ? java_bundle_text(android_jni_object_text(args[0].l)) : value_of(args[0].l);
    return java_object(java_string(value != NULL ? value : android_jni_object_text(args[1].l)));
}

JAVA_METHOD(put_int) { return put_number(self, args[0].l, args[1].i, "%.0f"); }
JAVA_METHOD(put_float) { return put_number(self, args[0].l, args[1].f, "%.9g"); }
JAVA_METHOD(put_boolean) { return put_number(self, args[0].l, args[1].z, "%.0f"); }
JAVA_METHOD(put_string) { return put_text(self, args[0].l, android_jni_object_text(args[1].l)); }

JAVA_METHOD(remove_preference)
{
    load_once();
    remove_key(android_jni_object_text(args[0].l));
    return java_self(self);
}

JAVA_METHOD(clear)
{
    (void)args;
    load_once();
    while (preference_count > 0) {
        remove_key(preferences[0].key);
    }
    return java_self(self);
}

JAVA_METHOD(apply) { JAVA_UNUSED(); save_all(); return java_nothing(); }
JAVA_METHOD(commit) { JAVA_UNUSED(); return java_bool(save_all()); }

/* Unity lists the entries only to upgrade a store older than any this port writes. */
JAVA_METHOD(get_all) { JAVA_UNUSED(); return java_object(android_jni_new_object_list("java/util/Map", 0)); }
JAVA_METHOD(entry_set) { (void)args; return java_self(self); }

/* android.net.Uri.encode, which Unity applies to the name of every preference. Without it nothing is stored. */
static int is_plain(unsigned char byte)
{
    return (byte >= 'a' && byte <= 'z') || (byte >= 'A' && byte <= 'Z') || (byte >= '0' && byte <= '9')
        || (byte != '\0' && strchr("_-!.~'()*", byte) != NULL);
}

JAVA_METHOD(uri_encode)
{
    const char *text = android_jni_object_text(args[0].l);
    char *encoded = text != NULL ? malloc(strlen(text) * 3 + 1) : NULL;
    char *end = encoded;
    jobject result = NULL;
    (void)self;
    if (encoded == NULL) {
        return java_object(NULL);
    }
    for (; *text != '\0'; text++) {
        end += sprintf(end, is_plain((unsigned char)*text) ? "%c" : "%%%02X", (unsigned char)*text);
    }
    *end = '\0';
    result = java_string(encoded);
    free(encoded);
    return java_object(result);
}

#define EDITOR "Landroid/content/SharedPreferences$Editor;"
static const android_served_method METHODS[] = {
    {"getSharedPreferences", "(Ljava/lang/String;I)Landroid/content/SharedPreferences;", 0, get_preferences},
    {"getPreferences", "(I)Landroid/content/SharedPreferences;", 0, get_preferences},
    {"encode", "(Ljava/lang/String;)Ljava/lang/String;", 1, uri_encode},
    {"edit", "()" EDITOR, 0, edit},
    {"contains", "(Ljava/lang/String;)Z", 0, contains},
    {"getInt", "(Ljava/lang/String;I)I", 0, get_int},
    {"getFloat", "(Ljava/lang/String;F)F", 0, get_float},
    {"getBoolean", "(Ljava/lang/String;Z)Z", 0, get_boolean},
    {"getString", "(Ljava/lang/String;Ljava/lang/String;)Ljava/lang/String;", 0, get_string},
    {"putInt", "(Ljava/lang/String;I)" EDITOR, 0, put_int},
    {"putFloat", "(Ljava/lang/String;F)" EDITOR, 0, put_float},
    {"putBoolean", "(Ljava/lang/String;Z)" EDITOR, 0, put_boolean},
    {"putString", "(Ljava/lang/String;Ljava/lang/String;)" EDITOR, 0, put_string},
    {"remove", "(Ljava/lang/String;)" EDITOR, 0, remove_preference},
    {"clear", "()" EDITOR, 0, clear},
    {"apply", "()V", 0, apply},
    {"commit", "()Z", 0, commit},
    {"getAll", "()Ljava/util/Map;", 0, get_all},
    {"entrySet", "()Ljava/util/Set;", 0, entry_set},
};

const android_java_domain ANDROID_JAVA_PREFERENCES = {METHODS, ANDROID_COUNT(METHODS), NULL, 0, NULL};

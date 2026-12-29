/* Local references. Java frees the ones a native call created when that call returns, or when its local
 * frame is popped, and Unity relies on it. Outside any frame they stay until DeleteLocalRef. */
#include <stdlib.h>

#include "android_jni.h"

#define MAX_FRAMES 64
#define GROW_STEP 64

typedef struct {
    jobject *items;
    size_t count;
    size_t capacity;
    size_t marks[MAX_FRAMES];
    int depth;
} local_table;

static __thread local_table locals;

static int grow(void)
{
    jobject *items = realloc(locals.items, (locals.capacity + GROW_STEP) * sizeof *items);
    if (items == NULL) {
        return -1;
    }
    locals.items = items;
    locals.capacity += GROW_STEP;
    return 0;
}

jobject android_jni_local(jobject object)
{
    if (object == NULL || locals.depth == 0 || (locals.count == locals.capacity && grow() != 0)) {
        return object;
    }
    locals.items[locals.count++] = object;
    return object;
}

void android_jni_delete_local(jobject object)
{
    size_t index = locals.count;
    while (index > 0 && locals.items[index - 1] != object) {
        index--;
    }
    if (index > 0) {
        locals.items[index - 1] = NULL;
    }
    android_jni_release(object);
}

int android_jni_push_frame(void)
{
    if (locals.depth == MAX_FRAMES) {
        return -1;
    }
    locals.marks[locals.depth++] = locals.count;
    return 0;
}

jobject android_jni_pop_frame(jobject result)
{
    size_t mark = 0;
    if (locals.depth == 0) {
        return result;
    }
    android_jni_retain(result);
    mark = locals.marks[--locals.depth];
    while (locals.count > mark) {
        android_jni_release(locals.items[--locals.count]);
    }
    if (locals.depth == 0) {
        free(locals.items);
        locals.items = NULL;
        locals.capacity = 0;
    }
    return android_jni_local(result);
}

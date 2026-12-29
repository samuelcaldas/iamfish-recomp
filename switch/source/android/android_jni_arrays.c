/* Java arrays. Element access hands out the storage itself, so Release has nothing to copy back. */
#include <string.h>

#include "android_jni.h"

enum {
#define JNI_SLOT(index, name) JNI_IDX_##name = index,
#include "jni_slots.def"
#undef JNI_SLOT
};

static size_t element_size(const char *class_name)
{
    if (class_name == NULL || class_name[0] != '[') {
        return 1;
    }
    switch (class_name[1]) {
    case 'C': case 'S': return 2;
    case 'I': case 'F': return 4;
    case 'J': case 'D': return 8;
    case 'L': case '[': return sizeof(jobject);
    default: return 1;
    }
}

static jsize get_array_length(JNIEnv *env, jobject array)
{
    size_t size = 0;
    (void)env;
    android_jni_object_data(array, &size);
    return (jsize)(size / element_size(android_jni_object_class(array)));
}

static jobject new_primitive_array(const char *class_name, jsize count)
{
    jobject array = NULL;
    if (count < 0) {
        android_jni_throw("java/lang/NegativeArraySizeException", class_name);
        return NULL;
    }
    array = android_jni_new_object(class_name, NULL);
    if (array != NULL && android_jni_set_data(array, NULL, (size_t)count * element_size(class_name)) != 0) {
        android_jni_release(array);
        return NULL;
    }
    return android_jni_local(array);
}

static void *get_elements(JNIEnv *env, jobject array, jboolean *is_copy)
{
    (void)env;
    if (is_copy != NULL) {
        *is_copy = JNI_FALSE;
    }
    return android_jni_object_data(array, NULL);
}

static void release_elements(JNIEnv *env, jobject array, void *elements, jint mode)
{
    (void)env;
    (void)array;
    (void)elements;
    (void)mode;
}

/* Start of a region, or NULL with a pending exception when it leaves the array. */
static char *region(jobject array, jsize start, jsize count, size_t *bytes)
{
    size_t width = element_size(android_jni_object_class(array));
    size_t size = 0;
    char *data = android_jni_object_data(array, &size);
    if (data == NULL || start < 0 || count < 0 || ((size_t)start + (size_t)count) * width > size) {
        android_jni_throw("java/lang/ArrayIndexOutOfBoundsException", "array region");
        return NULL;
    }
    *bytes = (size_t)count * width;
    return data + (size_t)start * width;
}

static void get_region(JNIEnv *env, jobject array, jsize start, jsize count, void *out)
{
    size_t bytes = 0;
    char *from = region(array, start, count, &bytes);
    (void)env;
    if (from != NULL) {
        memcpy(out, from, bytes);
    }
}

static void set_region(JNIEnv *env, jobject array, jsize start, jsize count, const void *values)
{
    size_t bytes = 0;
    char *to = region(array, start, count, &bytes);
    (void)env;
    if (to != NULL) {
        memcpy(to, values, bytes);
    }
}

static jobject new_object_array(JNIEnv *env, jsize count, jclass element_class, jobject initial)
{
    char class_name[256] = "[L";
    const char *element = android_jni_object_text(element_class);
    jobject array = NULL;
    jsize index = 0;
    (void)env;
    if (count < 0) {
        android_jni_throw("java/lang/NegativeArraySizeException", "object array");
        return NULL;
    }
    strncat(class_name, element != NULL ? element : "java/lang/Object", sizeof class_name - 4);
    strcat(class_name, ";");
    array = android_jni_new_object_list(class_name, (size_t)count);
    for (index = 0; index < count && initial != NULL; index++) {
        android_jni_list_set(array, (size_t)index, initial);
    }
    return android_jni_local(array);
}

static jobject get_object_element(JNIEnv *env, jobject array, jsize index)
{
    (void)env;
    if (index < 0 || (size_t)index >= android_jni_list_count(array)) {
        android_jni_throw("java/lang/ArrayIndexOutOfBoundsException", "object array element");
        return NULL;
    }
    return android_jni_local(android_jni_list_get(array, (size_t)index));
}

static void set_object_element(JNIEnv *env, jobject array, jsize index, jobject value)
{
    (void)env;
    android_jni_list_set(array, (size_t)index, value);
}

#define PRIMITIVE_ARRAY(NAME, CODE)                                   \
    static jobject new_##NAME##_array(JNIEnv *env, jsize count)       \
    {                                                                 \
        (void)env;                                                    \
        return new_primitive_array("[" CODE, count);                  \
    }

PRIMITIVE_ARRAY(Boolean, "Z")
PRIMITIVE_ARRAY(Byte, "B")
PRIMITIVE_ARRAY(Char, "C")
PRIMITIVE_ARRAY(Short, "S")
PRIMITIVE_ARRAY(Int, "I")
PRIMITIVE_ARRAY(Long, "J")
PRIMITIVE_ARRAY(Float, "F")
PRIMITIVE_ARRAY(Double, "D")

#define BIND_PRIMITIVE(NAME)                                                        \
    bind(JNI_IDX_New##NAME##Array, (void *)new_##NAME##_array);                     \
    bind(JNI_IDX_Get##NAME##ArrayElements, (void *)get_elements);                   \
    bind(JNI_IDX_Release##NAME##ArrayElements, (void *)release_elements);           \
    bind(JNI_IDX_Get##NAME##ArrayRegion, (void *)get_region);                       \
    bind(JNI_IDX_Set##NAME##ArrayRegion, (void *)set_region)

/* java.nio.ByteBuffer over native memory: the object holds the address and the size. */
typedef struct {
    void *address;
    jlong size;
} direct_buffer;

jobject android_jni_new_direct_buffer(void *address, jlong size)
{
    direct_buffer content = {address, size};
    jobject buffer = android_jni_new_object("java/nio/ByteBuffer", NULL);
    android_jni_set_data(buffer, &content, sizeof content);
    return buffer;
}

static direct_buffer content_of(jobject buffer)
{
    static const direct_buffer NONE = {NULL, -1};
    size_t size = 0;
    const direct_buffer *content = android_jni_object_data(buffer, &size);
    return content != NULL && size == sizeof *content ? *content : NONE;
}

static jobject new_direct_buffer(JNIEnv *env, void *address, jlong size)
{
    (void)env;
    return android_jni_local(android_jni_new_direct_buffer(address, size));
}

static void *get_direct_address(JNIEnv *env, jobject buffer) { (void)env; return content_of(buffer).address; }
static jlong get_direct_capacity(JNIEnv *env, jobject buffer) { (void)env; return content_of(buffer).size; }

void android_jni_bind_arrays(android_jni_bind_fn bind)
{
    BIND_PRIMITIVE(Boolean);
    BIND_PRIMITIVE(Byte);
    BIND_PRIMITIVE(Char);
    BIND_PRIMITIVE(Short);
    BIND_PRIMITIVE(Int);
    BIND_PRIMITIVE(Long);
    BIND_PRIMITIVE(Float);
    BIND_PRIMITIVE(Double);
    bind(JNI_IDX_GetArrayLength, (void *)get_array_length);
    bind(JNI_IDX_NewObjectArray, (void *)new_object_array);
    bind(JNI_IDX_GetObjectArrayElement, (void *)get_object_element);
    bind(JNI_IDX_SetObjectArrayElement, (void *)set_object_element);
    bind(JNI_IDX_GetPrimitiveArrayCritical, (void *)get_elements);
    bind(JNI_IDX_ReleasePrimitiveArrayCritical, (void *)release_elements);
    bind(JNI_IDX_NewDirectByteBuffer, (void *)new_direct_buffer);
    bind(JNI_IDX_GetDirectBufferAddress, (void *)get_direct_address);
    bind(JNI_IDX_GetDirectBufferCapacity, (void *)get_direct_capacity);
}

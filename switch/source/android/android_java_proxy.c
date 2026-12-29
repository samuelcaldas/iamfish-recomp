/* bitter.jnibridge.JNIBridge, through which Unity implements Java interfaces in native code. */
#include "android_java_proxy.h"

#include "android_boot.h"
#include "android_java.h"

#define BRIDGE_CLASS "bitter/jnibridge/JNIBridge"
#define INVOKE_SIGNATURE \
    "(JLjava/lang/Class;Ljava/lang/reflect/Method;[Ljava/lang/Object;)Ljava/lang/Object;"

/* The payload is the address of Unity's object, zero once disabled. */
JAVA_METHOD(new_interface_proxy)
{
    jobject proxy = android_jni_new_object("java/lang/reflect/Proxy", NULL);
    (void)self;
    android_jni_set_data(proxy, &args[0].j, sizeof args[0].j);
    return java_object(proxy);
}

static jlong target_of(jobject proxy)
{
    size_t size = 0;
    const jlong *target = android_jni_object_data(proxy, &size);
    return target != NULL && size == sizeof *target ? *target : 0;
}

JAVA_METHOD(disable_interface_proxy)
{
    jlong none = 0;
    (void)self;
    android_jni_set_data(args[0].l, &none, sizeof none);
    return java_nothing();
}

static jobject reflected(jmethodID method, const char *name)
{
    jobject object = android_jni_new_object("java/lang/reflect/Method", name);
    android_jni_set_data(object, &method, sizeof method);
    return object;
}

static jobject argument_list(jobject argument)
{
    jobject list = android_jni_new_object_list("[Ljava/lang/Object;", argument != NULL ? 1 : 0);
    if (argument != NULL) {
        android_jni_list_set(list, 0, argument);
    }
    return list;
}

void android_java_call_back(jobject proxy, const android_callback *callback, jobject argument)
{
    const android_served_method *method = android_jni_find_method(NULL, callback->method, callback->signature);
    jlong target = target_of(proxy);
    jobject method_object = NULL;
    jobject arguments = NULL;
    int64_t values[4];
    if (target == 0 || method == NULL) {
        return;
    }
    method_object = reflected((jmethodID)method, callback->method);
    arguments = argument_list(argument);
    values[0] = target;
    values[1] = (int64_t)(uintptr_t)android_jni_find_class(callback->interface_name);
    values[2] = (int64_t)(uintptr_t)method_object;
    values[3] = (int64_t)(uintptr_t)arguments;
    android_call_native(BRIDGE_CLASS, "invoke", INVOKE_SIGNATURE, android_jni_find_class(BRIDGE_CLASS), values, 4);
    android_jni_release(method_object);
    android_jni_release(arguments);
}

/* The interface methods Unity compares against. They are only ever called through its own objects. */
JAVA_METHOD(answered_by_unity) { JAVA_UNUSED(); return java_nothing(); }

static const android_served_method METHODS[] = {
    {"newInterfaceProxy", "(J[Ljava/lang/Class;)Ljava/lang/Object;", 1, new_interface_proxy},
    {"disableInterfaceProxy", "(Ljava/lang/Object;)V", 1, disable_interface_proxy},
    {"handleMessage", "(Landroid/os/Message;)Z", 0, answered_by_unity},
    {"doFrame", "(J)V", 0, answered_by_unity},
    {"run", "()V", 0, answered_by_unity},
};

const android_java_domain ANDROID_JAVA_PROXY = {METHODS, ANDROID_COUNT(METHODS), NULL, 0, NULL};

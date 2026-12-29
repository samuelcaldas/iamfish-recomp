/* Calls from Java into Unity: an object that stands for a native listener, and the call through it. */
#ifndef IAMFISH_ANDROID_JAVA_PROXY_H
#define IAMFISH_ANDROID_JAVA_PROXY_H

#include "android_jni.h"

typedef struct {
    const char *interface_name;
    const char *method;
    const char *signature;
} android_callback;

/* Calls the listener with one argument, or none when argument is NULL. Does nothing for a listener that
 * Unity has already disabled. */
void android_java_call_back(jobject proxy, const android_callback *callback, jobject argument);

#endif /* IAMFISH_ANDROID_JAVA_PROXY_H */

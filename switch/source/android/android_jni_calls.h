/* Call<Type>Method and Get/Set<Type>Field entry points bound into the JNI table. */
#ifndef IAMFISH_ANDROID_JNI_CALLS_H
#define IAMFISH_ANDROID_JNI_CALLS_H

#include "android_jni.h"

jobject android_jni_NewObject(JNIEnv *env, jclass clazz, jmethodID constructor, ...);
jobject android_jni_NewObjectV(JNIEnv *env, jclass clazz, jmethodID constructor, va_list args);
jobject android_jni_NewObjectA(JNIEnv *env, jclass clazz, jmethodID constructor, const jvalue *args);
jobject android_jni_CallObjectMethod(JNIEnv *env, jobject self, jmethodID method, ...);
jobject android_jni_CallObjectMethodV(JNIEnv *env, jobject self, jmethodID method, va_list args);
jobject android_jni_CallObjectMethodA(JNIEnv *env, jobject self, jmethodID method, const jvalue *args);
jboolean android_jni_CallBooleanMethod(JNIEnv *env, jobject self, jmethodID method, ...);
jboolean android_jni_CallBooleanMethodV(JNIEnv *env, jobject self, jmethodID method, va_list args);
jboolean android_jni_CallBooleanMethodA(JNIEnv *env, jobject self, jmethodID method, const jvalue *args);
jbyte android_jni_CallByteMethod(JNIEnv *env, jobject self, jmethodID method, ...);
jbyte android_jni_CallByteMethodV(JNIEnv *env, jobject self, jmethodID method, va_list args);
jbyte android_jni_CallByteMethodA(JNIEnv *env, jobject self, jmethodID method, const jvalue *args);
jchar android_jni_CallCharMethod(JNIEnv *env, jobject self, jmethodID method, ...);
jchar android_jni_CallCharMethodV(JNIEnv *env, jobject self, jmethodID method, va_list args);
jchar android_jni_CallCharMethodA(JNIEnv *env, jobject self, jmethodID method, const jvalue *args);
jshort android_jni_CallShortMethod(JNIEnv *env, jobject self, jmethodID method, ...);
jshort android_jni_CallShortMethodV(JNIEnv *env, jobject self, jmethodID method, va_list args);
jshort android_jni_CallShortMethodA(JNIEnv *env, jobject self, jmethodID method, const jvalue *args);
jint android_jni_CallIntMethod(JNIEnv *env, jobject self, jmethodID method, ...);
jint android_jni_CallIntMethodV(JNIEnv *env, jobject self, jmethodID method, va_list args);
jint android_jni_CallIntMethodA(JNIEnv *env, jobject self, jmethodID method, const jvalue *args);
jlong android_jni_CallLongMethod(JNIEnv *env, jobject self, jmethodID method, ...);
jlong android_jni_CallLongMethodV(JNIEnv *env, jobject self, jmethodID method, va_list args);
jlong android_jni_CallLongMethodA(JNIEnv *env, jobject self, jmethodID method, const jvalue *args);
jfloat android_jni_CallFloatMethod(JNIEnv *env, jobject self, jmethodID method, ...);
jfloat android_jni_CallFloatMethodV(JNIEnv *env, jobject self, jmethodID method, va_list args);
jfloat android_jni_CallFloatMethodA(JNIEnv *env, jobject self, jmethodID method, const jvalue *args);
jdouble android_jni_CallDoubleMethod(JNIEnv *env, jobject self, jmethodID method, ...);
jdouble android_jni_CallDoubleMethodV(JNIEnv *env, jobject self, jmethodID method, va_list args);
jdouble android_jni_CallDoubleMethodA(JNIEnv *env, jobject self, jmethodID method, const jvalue *args);
void android_jni_CallVoidMethod(JNIEnv *env, jobject self, jmethodID method, ...);
void android_jni_CallVoidMethodV(JNIEnv *env, jobject self, jmethodID method, va_list args);
void android_jni_CallVoidMethodA(JNIEnv *env, jobject self, jmethodID method, const jvalue *args);

jobject android_jni_GetObjectField(JNIEnv *env, jobject object, jfieldID field);
jobject android_jni_GetStaticObjectField(JNIEnv *env, jclass clazz, jfieldID field);
jboolean android_jni_GetBooleanField(JNIEnv *env, jobject object, jfieldID field);
jboolean android_jni_GetStaticBooleanField(JNIEnv *env, jclass clazz, jfieldID field);
jint android_jni_GetIntField(JNIEnv *env, jobject object, jfieldID field);
jint android_jni_GetStaticIntField(JNIEnv *env, jclass clazz, jfieldID field);
jlong android_jni_GetLongField(JNIEnv *env, jobject object, jfieldID field);
jlong android_jni_GetStaticLongField(JNIEnv *env, jclass clazz, jfieldID field);
jfloat android_jni_GetFloatField(JNIEnv *env, jobject object, jfieldID field);
jfloat android_jni_GetStaticFloatField(JNIEnv *env, jclass clazz, jfieldID field);

#endif /* IAMFISH_ANDROID_JNI_CALLS_H */

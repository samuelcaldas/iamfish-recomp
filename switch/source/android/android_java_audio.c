/* org.fmod.FMODAudioDevice: the Java class that carries Unity's finished sound to the speaker when OpenSL ES is
 * absent. Its thread asks FMOD for the format, then for one block after the other. */
#include <stdlib.h>
#include <unistd.h>

#include "android_audio_out.h"
#include "android_java.h"
#include "android_lock.h"
#include "iamfish_exports.h"

#define DEVICE_CLASS "org/fmod/FMODAudioDevice"
#define IDLE_MICROSECONDS 5000

enum { INFO_RATE, INFO_BLOCK_FRAMES, INFO_BLOCK_COUNT, INFO_MIXING };

typedef jint (*fmod_get_info_fn)(JNIEnv *env, jobject device, jint what);
typedef jint (*fmod_process_fn)(JNIEnv *env, jobject device, jobject buffer);

typedef struct {
    jobject device;
    android_worker worker;
    int started;
    volatile int wanted;
    fmod_get_info_fn get_info;
    fmod_process_fn process;
} audio_device;

static audio_device only; /* Unity makes one */

static jint info(jint what) { return only.get_info(android_jni_env(), only.device, what); }

static void play_blocks(jobject buffer, const int16_t *samples, size_t frames)
{
    while (only.wanted) {
        if (info(INFO_MIXING) != 1) {
            usleep(IDLE_MICROSECONDS);
            continue;
        }
        only.process(android_jni_env(), only.device, buffer);
        android_audio_write(samples, frames);
    }
}

static void *run_device(void *argument)
{
    size_t frames = (size_t)info(INFO_BLOCK_FRAMES);
    size_t bytes = frames * ANDROID_AUDIO_CHANNELS * sizeof(int16_t);
    int16_t *samples = calloc(1, bytes);
    jobject buffer = NULL;
    (void)argument;
    if (samples == NULL || android_audio_open(info(INFO_RATE), frames) != 0) {
        free(samples);
        return NULL;
    }
    buffer = android_jni_new_direct_buffer(samples, (jlong)bytes);
    play_blocks(buffer, samples, frames);
    android_audio_close();
    android_jni_release(buffer);
    free(samples);
    return NULL;
}

JAVA_METHOD(construct) { JAVA_UNUSED(); return java_nothing(); }

JAVA_METHOD(stop)
{
    JAVA_UNUSED();
    only.wanted = 0;
    if (only.started) {
        android_worker_join(only.worker);
        only.started = 0;
        android_jni_release(only.device);
    }
    return java_nothing();
}

JAVA_METHOD(start)
{
    stop(self, args);
    only.get_info = (fmod_get_info_fn)android_jni_find_native(DEVICE_CLASS, "fmodGetInfo", "(I)I");
    only.process = (fmod_process_fn)android_jni_find_native(DEVICE_CLASS, "fmodProcess", "(Ljava/nio/ByteBuffer;)I");
    if (only.get_info == NULL || only.process == NULL) {
        iamfish_log("audio: Unity registered no sound functions");
        return java_nothing();
    }
    android_jni_retain(self);
    only.device = self;
    only.wanted = 1;
    only.started = android_worker_start(&only.worker, run_device, NULL) == 0;
    return java_nothing();
}

JAVA_METHOD(is_running) { JAVA_UNUSED(); return java_bool(only.started && only.wanted); }

/* No microphone. */
JAVA_METHOD(start_record) { JAVA_UNUSED(); return java_int(0); }

static const android_served_method METHODS[] = {
    {"<init>", "()V", 0, construct},
    {"start", "()V", 0, start},
    {"stop", "()V", 0, stop},
    {"close", "()V", 0, stop},
    {"isRunning", "()Z", 0, is_running},
    {"startAudioRecord", "(III)I", 0, start_record},
    {"stopAudioRecord", "()V", 0, construct},
};

const android_java_domain ANDROID_JAVA_AUDIO = {METHODS, ANDROID_COUNT(METHODS), NULL, 0, DEVICE_CLASS};

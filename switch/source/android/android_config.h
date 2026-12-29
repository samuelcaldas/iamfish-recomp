/* Values the game sees from Android. Change them here and nowhere else. */
#ifndef IAMFISH_ANDROID_CONFIG_H
#define IAMFISH_ANDROID_CONFIG_H

/* Package of the Android build; used to recognise its /data/data paths. */
#define ANDROID_PACKAGE_NAME "com.example.iamfishport"
#define ANDROID_SDK_INT 29
/* POSIX TZ string for Brasilia time, the only zone the game needs. */
#define ANDROID_TIME_ZONE "<-03>3"
#define ANDROID_RELEASE_NAME "10"
#define ANDROID_LOCALE_LANGUAGE "pt"
#define ANDROID_LOCALE_COUNTRY "BR"
/* Used when the game module does not give the size of the screen. */
#define ANDROID_DISPLAY_WIDTH 1280
#define ANDROID_DISPLAY_HEIGHT 720
#define ANDROID_DENSITY 1.5f
#define ANDROID_DENSITY_DPI 240
#define ANDROID_AUDIO_SAMPLE_RATE 48000
#define ANDROID_AUDIO_FRAMES_PER_BUFFER 256
/* Horizon exposes cores 0 to 2 to applications; core 3 belongs to the system. */
#define ANDROID_GAME_CORES 3
#define ANDROID_PAGE_SIZE 4096UL
#define ANDROID_DEFAULT_STACK_SIZE (1024UL * 1024UL)
#define ANDROID_MIN_STACK_SIZE (64UL * 1024UL)
#define ANDROID_MAX_PTHREADS 128
#define ANDROID_MAX_MAPPINGS 1024

#endif /* IAMFISH_ANDROID_CONFIG_H */

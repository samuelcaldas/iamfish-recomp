/* The speaker: finished stereo sound of 16 bits, block by block. */
#ifndef IAMFISH_ANDROID_AUDIO_OUT_H
#define IAMFISH_ANDROID_AUDIO_OUT_H

#include <stddef.h>
#include <stdint.h>

#define ANDROID_AUDIO_CHANNELS 2

/* Returns 0 when sound can be written. frames is the size of every block. */
int android_audio_open(int rate, size_t frames);

/* Waits until there is room for the block, as AudioTrack.write does. */
void android_audio_write(const int16_t *samples, size_t frames);

void android_audio_close(void);

#endif /* IAMFISH_ANDROID_AUDIO_OUT_H */

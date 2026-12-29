/* audout: three blocks go round. More would only add delay, fewer would crackle when a level loads. */
#include <malloc.h>
#include <string.h>
#include <switch.h>

#include "android_audio_out.h"
#include "iamfish_exports.h"

#define BLOCK_COUNT 3
#define PAGE 0x1000u
#define WAIT_NS 1000000000ull
#define AUDIO_PRIORITY 0x2B /* one step above the game, which only waits for sound for a moment */

typedef struct {
    AudioOutBuffer buffer;
    int queued;
} audio_block;

static audio_block blocks[BLOCK_COUNT];
static size_t block_bytes = 0;
static int heard = 0;

static int prepare_blocks(void)
{
    size_t size = (block_bytes + PAGE - 1) & ~(size_t)(PAGE - 1);
    int index = 0;
    for (index = 0; index < BLOCK_COUNT; index++) {
        void *memory = memalign(PAGE, size);
        if (memory == NULL) {
            return -1;
        }
        memset(memory, 0, size);
        blocks[index] = (audio_block){{NULL, memory, size, block_bytes, 0}, 0};
    }
    return 0;
}

static void free_blocks(void)
{
    int index = 0;
    for (index = 0; index < BLOCK_COUNT; index++) {
        free(blocks[index].buffer.buffer);
        blocks[index] = (audio_block){0};
    }
}

int android_audio_open(int rate, size_t frames)
{
    Result result = audoutInitialize();
    if (R_FAILED(result)) {
        iamfish_log("audio: audout does not open (0x%x)", result);
        return -1;
    }
    block_bytes = frames * ANDROID_AUDIO_CHANNELS * sizeof(int16_t);
    if ((u32)rate != audoutGetSampleRate() || prepare_blocks() != 0 || R_FAILED(audoutStartAudioOut())) {
        iamfish_log("audio: cannot play %d Hz in blocks of %zu frames", rate, frames);
        android_audio_close();
        return -1;
    }
    svcSetThreadPriority(CUR_THREAD_HANDLE, AUDIO_PRIORITY);
    iamfish_log("audio: %d Hz, blocks of %zu frames", rate, frames);
    return 0;
}

static void take_back(AudioOutBuffer *released)
{
    int index = 0;
    for (index = 0; index < BLOCK_COUNT; index++) {
        if (&blocks[index].buffer == released) {
            blocks[index].queued = 0;
        }
    }
}

static audio_block *free_block(void)
{
    int index = 0;
    for (index = 0; index < BLOCK_COUNT; index++) {
        if (!blocks[index].queued) {
            return &blocks[index];
        }
    }
    return NULL;
}

static audio_block *wait_for_block(void)
{
    audio_block *block = free_block();
    while (block == NULL) {
        AudioOutBuffer *released = NULL;
        u32 count = 0;
        if (R_FAILED(audoutWaitPlayFinish(&released, &count, WAIT_NS))) {
            return NULL;
        }
        take_back(released);
        block = free_block();
    }
    return block;
}

static void note_first_sound(const int16_t *samples, size_t count)
{
    size_t index = 0;
    for (index = 0; !heard && index < count; index++) {
        if (samples[index] != 0) {
            heard = 1;
            iamfish_log("audio: first sound");
        }
    }
}

void android_audio_write(const int16_t *samples, size_t frames)
{
    audio_block *block = wait_for_block();
    size_t bytes = frames * ANDROID_AUDIO_CHANNELS * sizeof(int16_t);
    if (block == NULL || bytes > block_bytes) {
        return;
    }
    note_first_sound(samples, frames * ANDROID_AUDIO_CHANNELS);
    memcpy(block->buffer.buffer, samples, bytes);
    armDCacheFlush(block->buffer.buffer, bytes);
    block->buffer.data_size = bytes;
    block->queued = R_SUCCEEDED(audoutAppendAudioOutBuffer(&block->buffer));
}

void android_audio_close(void)
{
    audoutStopAudioOut();
    audoutExit();
    free_blocks();
}

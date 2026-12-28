/*
 * Single-producer, single-consumer ring of 16-bit stereo frames. The game thread (or the Android
 * layer's AudioTrack/OpenSL bridge) writes; the audout pump reads. Overflow drops the newest frames,
 * underflow fills silence, and both are counted so the log shows them.
 */
#ifndef IAMFISH_GAME_AUDIO_RING_H
#define IAMFISH_GAME_AUDIO_RING_H

#include <stddef.h>
#include <stdint.h>

#define GAME_AUDIO_SAMPLE_RATE 48000u
#define GAME_AUDIO_CHANNELS 2u
#define GAME_AUDIO_BITS 16u

typedef struct {
    int16_t *storage;          /* capacity_frames * 2 samples, owned by the caller */
    size_t capacity_frames;
    size_t head;               /* next frame to read, written only by the consumer */
    size_t tail;               /* next frame to write, written only by the producer */
    uint64_t dropped_frames;
    uint64_t underrun_frames;
} GameAudioRing;

/* Returns 0 for the only format audout accepts: 48 kHz, 2 channels, 16-bit PCM. */
int game_audio_format_supported(uint32_t sample_rate, uint32_t channels, uint32_t bits);

/* Returns 0 on success, -1 for missing storage or zero capacity. */
int game_audio_ring_init(GameAudioRing *ring, int16_t *storage, size_t capacity_frames);

/* Copies up to count frames in. Returns the number accepted; the rest are counted as dropped. */
size_t game_audio_ring_write(GameAudioRing *ring, const int16_t *frames, size_t count);

/* Copies up to count frames out. Missing frames are zeroed and counted. Returns real frames copied. */
size_t game_audio_ring_read(GameAudioRing *ring, int16_t *out, size_t count);

/* Returns the number of frames waiting to be read. */
size_t game_audio_ring_available(const GameAudioRing *ring);

#endif /* IAMFISH_GAME_AUDIO_RING_H */

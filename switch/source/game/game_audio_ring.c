/* SPSC ring buffer for stereo PCM. Acquire/release ordering keeps the two indices consistent across threads. */
#include "game_audio_ring.h"
#include <string.h>

int game_audio_format_supported(uint32_t sample_rate, uint32_t channels, uint32_t bits) {
    if (sample_rate == GAME_AUDIO_SAMPLE_RATE && channels == GAME_AUDIO_CHANNELS && bits == GAME_AUDIO_BITS) {
        return 0;
    }
    return -1;
}

int game_audio_ring_init(GameAudioRing *ring, int16_t *storage, size_t capacity_frames) {
    if (ring == NULL || storage == NULL || capacity_frames == 0) {
        return -1;
    }
    ring->storage = storage;
    ring->capacity_frames = capacity_frames;
    ring->head = 0;
    ring->tail = 0;
    ring->dropped_frames = 0;
    ring->underrun_frames = 0;
    return 0;
}

size_t game_audio_ring_available(const GameAudioRing *ring) {
    size_t tail = __atomic_load_n(&ring->tail, __ATOMIC_ACQUIRE);
    size_t head = __atomic_load_n(&ring->head, __ATOMIC_ACQUIRE);
    return (tail + ring->capacity_frames - head) % ring->capacity_frames;
}

/* One slot stays empty so that full and empty are distinguishable without a counter. */
static size_t free_frames(const GameAudioRing *ring) {
    return ring->capacity_frames - 1 - game_audio_ring_available(ring);
}

size_t game_audio_ring_write(GameAudioRing *ring, const int16_t *frames, size_t count) {
    size_t room = free_frames(ring);
    size_t accepted = count < room ? count : room;
    size_t tail = __atomic_load_n(&ring->tail, __ATOMIC_RELAXED);
    size_t first = ring->capacity_frames - tail;
    if (accepted > first) {
        memcpy(&ring->storage[tail * GAME_AUDIO_CHANNELS], frames, first * GAME_AUDIO_CHANNELS * sizeof(int16_t));
        memcpy(ring->storage, &frames[first * GAME_AUDIO_CHANNELS],
               (accepted - first) * GAME_AUDIO_CHANNELS * sizeof(int16_t));
    } else {
        memcpy(&ring->storage[tail * GAME_AUDIO_CHANNELS], frames, accepted * GAME_AUDIO_CHANNELS * sizeof(int16_t));
    }
    ring->dropped_frames += count - accepted;
    __atomic_store_n(&ring->tail, (tail + accepted) % ring->capacity_frames, __ATOMIC_RELEASE);
    return accepted;
}

size_t game_audio_ring_read(GameAudioRing *ring, int16_t *out, size_t count) {
    size_t ready = game_audio_ring_available(ring);
    size_t taken = count < ready ? count : ready;
    size_t head = __atomic_load_n(&ring->head, __ATOMIC_RELAXED);
    size_t first = ring->capacity_frames - head;
    if (taken > first) {
        memcpy(out, &ring->storage[head * GAME_AUDIO_CHANNELS], first * GAME_AUDIO_CHANNELS * sizeof(int16_t));
        memcpy(&out[first * GAME_AUDIO_CHANNELS], ring->storage,
               (taken - first) * GAME_AUDIO_CHANNELS * sizeof(int16_t));
    } else {
        memcpy(out, &ring->storage[head * GAME_AUDIO_CHANNELS], taken * GAME_AUDIO_CHANNELS * sizeof(int16_t));
    }
    memset(&out[taken * GAME_AUDIO_CHANNELS], 0, (count - taken) * GAME_AUDIO_CHANNELS * sizeof(int16_t));
    ring->underrun_frames += count - taken;
    __atomic_store_n(&ring->head, (head + taken) % ring->capacity_frames, __ATOMIC_RELEASE);
    return taken;
}

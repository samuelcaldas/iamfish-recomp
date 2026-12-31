#include "android_read_heads.h"

#include <pthread.h>
#include <string.h>

typedef struct {
    uint64_t archive; /* 0: empty */
    int64_t position;
    char bytes[ANDROID_READ_HEAD_SIZE];
} Head;

static pthread_mutex_t g_lock = PTHREAD_MUTEX_INITIALIZER;
static Head g_heads[ANDROID_READ_HEADS];

static Head *place_of(uint64_t archive, int64_t position)
{
    uint64_t mixed = (archive ^ (uint64_t)position) * 11400714819323198485u;
    return &g_heads[(mixed >> 40) & (ANDROID_READ_HEADS - 1)];
}

int android_read_head_get(uint64_t archive, int64_t position, char *out)
{
    const Head *head = place_of(archive, position);
    int held = 0;
    pthread_mutex_lock(&g_lock);
    held = archive != 0 && head->archive == archive && head->position == position;
    if (held) {
        memcpy(out, head->bytes, sizeof head->bytes);
    }
    pthread_mutex_unlock(&g_lock);
    return held;
}

void android_read_head_put(uint64_t archive, int64_t position, const char *bytes)
{
    Head *head = place_of(archive, position);
    pthread_mutex_lock(&g_lock);
    head->archive = archive;
    head->position = position;
    memcpy(head->bytes, bytes, sizeof head->bytes);
    pthread_mutex_unlock(&g_lock);
}

/* Threads, attributes, thread-specific keys and pthread_once. Threads run on the three game
 * cores (0 to 2), round-robin. Detached threads keep their record and stack (documented). */
#include <stdlib.h>
#include <malloc.h>
#include <string.h>

#include "android_config.h"
#include "android_hooks.h"
#include "iamfish_exports.h"
#include "android_pthread.h"

static android_thread thread_pool[ANDROID_MAX_PTHREADS];
static android_thread main_record = {.in_use = 1};
static unsigned next_core = 0;
static Mutex once_lock;

typedef struct {
    int used;
    void (*destructor)(void *);
} key_entry;

static key_entry key_table[ANDROID_MAX_KEYS];

android_thread *android_pthread_self(void)
{
    Thread *current = threadGetSelf();
    size_t index = 0;
    for (index = 0; index < ANDROID_MAX_PTHREADS; index++) {
        if (thread_pool[index].in_use && &thread_pool[index].handle == current) {
            return &thread_pool[index];
        }
    }
    return &main_record;
}

int *android_errno_slot(void)
{
    return &android_pthread_self()->errno_value;
}

uint64_t android_thread_token(void)
{
    return (uint64_t)(uintptr_t)android_pthread_self();
}

static void attach_thread(void)
{
    if (iamfish_thread_attach != NULL && iamfish_thread_attach() != 0) {
        iamfish_log("pthread: thread block could not be attached");
    }
}

static void detach_thread(void)
{
    if (iamfish_thread_detach != NULL) {
        iamfish_thread_detach();
    }
}

static void thread_entry(void *argument)
{
    android_thread *record = argument;
    attach_thread();
    record->result = record->start(record->arg);
    record->finished = 1;
    detach_thread();
}

static android_thread *take_record(void)
{
    size_t index = 0;
    for (index = 0; index < ANDROID_MAX_PTHREADS; index++) {
        if (!thread_pool[index].in_use) {
            memset(&thread_pool[index], 0, sizeof thread_pool[index]);
            thread_pool[index].in_use = 1;
            return &thread_pool[index];
        }
    }
    return NULL;
}

static size_t requested_stack(const bionic_pthread_attr *attr)
{
    if (attr == NULL || attr->stack_size == 0) {
        return ANDROID_DEFAULT_STACK_SIZE;
    }
    return attr->stack_size;
}

static int start_native_thread(android_thread *record, int core)
{
    Result created = threadCreate(&record->handle, thread_entry, record, record->stack,
                                  record->stack_size, ANDROID_THREAD_PRIORITY, core);
    if (R_FAILED(created)) {
        return ANDROID_ERR_AGAIN;
    }
    created = threadStart(&record->handle);
    return R_FAILED(created) ? ANDROID_ERR_AGAIN : 0;
}

int android_pthread_create(android_thread **out, const bionic_pthread_attr *attr,
                           void *(*start)(void *), void *arg)
{
    android_thread *record = NULL;
    size_t size = requested_stack(attr);
    int status = 0;
    if (out == NULL || start == NULL || size < ANDROID_MIN_STACK_SIZE) {
        return ANDROID_ERR_INVAL;
    }
    record = take_record();
    if (record == NULL) {
        iamfish_log("pthread: no free thread record (%d)", ANDROID_MAX_PTHREADS);
        return ANDROID_ERR_AGAIN;
    }
    record->stack = memalign(ANDROID_PAGE_SIZE, size);
    record->stack_size = size;
    record->start = start;
    record->arg = arg;
    record->attributes = attr != NULL ? attr->flags : 0u;
    status = record->stack != NULL
        ? start_native_thread(record, (int)(next_core++ % ANDROID_GAME_CORES))
        : ANDROID_ERR_AGAIN;
    if (status != 0) {
        free(record->stack);
        record->in_use = 0;
        return status;
    }
    *out = record;
    return 0;
}

int android_pthread_join(android_thread *record, void **result)
{
    if (record == NULL || record == &main_record || record->attributes & ANDROID_ATTR_DETACHED) {
        return ANDROID_ERR_INVAL;
    }
    threadWaitForExit(&record->handle);
    threadClose(&record->handle);
    if (result != NULL) {
        *result = record->result;
    }
    free(record->stack);
    record->in_use = 0;
    return 0;
}

int android_pthread_detach(android_thread *record)
{
    if (record == NULL || record == &main_record) {
        return ANDROID_ERR_INVAL;
    }
    record->attributes |= ANDROID_ATTR_DETACHED;
    return 0;
}

void android_pthread_exit(void *value)
{
    android_thread *self = android_pthread_self();
    self->result = value;
    self->finished = 1;
    detach_thread();
    threadExit();
}

int android_pthread_equal(android_thread *left, android_thread *right)
{
    return left == right;
}

int android_pthread_attr_init(bionic_pthread_attr *attr)
{
    if (attr == NULL) {
        return ANDROID_ERR_INVAL;
    }
    memset(attr, 0, sizeof *attr);
    attr->stack_size = ANDROID_DEFAULT_STACK_SIZE;
    return 0;
}

int android_pthread_attr_destroy(bionic_pthread_attr *attr)
{
    (void)attr;
    return 0;
}

int android_pthread_attr_setdetachstate(bionic_pthread_attr *attr, int state)
{
    if (attr == NULL || (state != 0 && state != 1)) {
        return ANDROID_ERR_INVAL;
    }
    attr->flags = state == 1 ? (attr->flags | ANDROID_ATTR_DETACHED) : (attr->flags & ~ANDROID_ATTR_DETACHED);
    return 0;
}

int android_pthread_attr_setstacksize(bionic_pthread_attr *attr, size_t size)
{
    if (attr == NULL || size < ANDROID_MIN_STACK_SIZE) {
        return ANDROID_ERR_INVAL;
    }
    attr->stack_size = size;
    return 0;
}

int android_pthread_key_create(int *key, void (*destructor)(void *))
{
    int index = 0;
    if (key == NULL) {
        return ANDROID_ERR_INVAL;
    }
    for (index = 0; index < ANDROID_MAX_KEYS; index++) {
        if (!key_table[index].used) {
            key_table[index].used = 1;
            key_table[index].destructor = destructor;
            *key = index;
            return 0;
        }
    }
    return ANDROID_ERR_AGAIN;
}

int android_pthread_key_delete(int key)
{
    if (key < 0 || key >= ANDROID_MAX_KEYS || !key_table[key].used) {
        return ANDROID_ERR_INVAL;
    }
    key_table[key].used = 0;
    return 0;
}

void *android_pthread_getspecific(int key)
{
    if (key < 0 || key >= ANDROID_MAX_KEYS) {
        return NULL;
    }
    return android_pthread_self()->specific[key];
}

int android_pthread_setspecific(int key, const void *value)
{
    if (key < 0 || key >= ANDROID_MAX_KEYS || !key_table[key].used) {
        return ANDROID_ERR_INVAL;
    }
    android_pthread_self()->specific[key] = (void *)value;
    return 0;
}

int android_pthread_once(int *control, void (*init)(void))
{
    if (control == NULL || init == NULL) {
        return ANDROID_ERR_INVAL;
    }
    if (*control != 0) {
        return 0;
    }
    mutexLock(&once_lock);
    if (*control == 0) {
        init();
        *control = 1;
    }
    mutexUnlock(&once_lock);
    return 0;
}

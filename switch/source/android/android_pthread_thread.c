/* Threads, attributes, thread-specific keys and pthread_once. The name that a
 * thread gets decides its cores (android_thread_cores.h). A finished detached thread is reclaimed when the next one starts. */
#include <stdio.h>
#include <stdlib.h>
#include <malloc.h>
#include <string.h>

#include "android_config.h"
#include "android_hooks.h"
#include "iamfish_exports.h"
#include "android_pthread.h"
#include "android_thread_cores.h"

#define ONCE_RUNNING 1
#define ONCE_DONE 2
#define ONCE_POLL_NS 100000

static android_thread thread_pool[ANDROID_MAX_PTHREADS];
static __thread android_thread *current_record;
static __thread android_thread foreign_record; /* main thread and threads made outside this layer */
static __thread android_thread *impersonated; /* whose signal handler runs on this thread */
static Mutex table_lock;

typedef struct {
    int used;
    void (*destructor)(void *);
} key_entry;

static key_entry key_table[ANDROID_MAX_KEYS];

android_thread *android_pthread_self(void)
{
    if (impersonated != NULL) {
        return impersonated;
    }
    if (current_record != NULL) {
        return current_record;
    }
    foreign_record.native = threadGetSelf();
    return &foreign_record;
}

void android_pthread_act_as(android_thread *record)
{
    impersonated = record;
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

static void run_key_destructors(android_thread *record)
{
    int index = 0;
    for (index = 0; index < ANDROID_MAX_KEYS; index++) {
        void *value = record->specific[index];
        void (*destructor)(void *) = key_table[index].used ? key_table[index].destructor : NULL;
        record->specific[index] = NULL;
        if (value != NULL && destructor != NULL) {
            destructor(value);
        }
    }
}

static void finish_thread(android_thread *record, void *result)
{
    run_key_destructors(record);
    record->result = result;
    detach_thread();
    __atomic_store_n(&record->finished, 1, __ATOMIC_RELEASE);
}

static void thread_entry(void *argument)
{
    android_thread *record = argument;
    current_record = record;
    attach_thread();
    finish_thread(record, record->start(record->arg));
}

static void release_record(android_thread *record)
{
    threadWaitForExit(&record->handle);
    threadClose(&record->handle);
    free(record->stack);
    record->stack = NULL;
    __atomic_store_n(&record->in_use, 0, __ATOMIC_RELEASE);
}

static void reclaim_detached(void)
{
    size_t index = 0;
    for (index = 0; index < ANDROID_MAX_PTHREADS; index++) {
        android_thread *record = &thread_pool[index];
        if (record->in_use && record->attributes & ANDROID_ATTR_DETACHED &&
            __atomic_load_n(&record->finished, __ATOMIC_ACQUIRE)) {
            release_record(record);
        }
    }
}

static android_thread *take_record(void)
{
    android_thread *found = NULL;
    size_t index = 0;
    mutexLock(&table_lock);
    reclaim_detached();
    for (index = 0; index < ANDROID_MAX_PTHREADS && found == NULL; index++) {
        if (!thread_pool[index].in_use) {
            found = &thread_pool[index];
            memset(found, 0, sizeof *found);
            found->in_use = 1;
        }
    }
    mutexUnlock(&table_lock);
    return found;
}

void android_pthread_visit(void (*visit)(void *context, size_t place, const android_thread *record), void *context)
{
    mutexLock(&table_lock);
    for (size_t index = 0; index < ANDROID_MAX_PTHREADS; index++) {
        const android_thread *record = &thread_pool[index];
        if (record->in_use && record->handle.handle != 0 && !__atomic_load_n(&record->finished, __ATOMIC_ACQUIRE)) {
            visit(context, index, record);
        }
    }
    mutexUnlock(&table_lock);
}

static size_t requested_stack(const bionic_pthread_attr *attr)
{
    if (attr == NULL || attr->stack_size == 0) {
        return ANDROID_DEFAULT_STACK_SIZE;
    }
    return attr->stack_size;
}

static void choose_cores(Thread *thread, const char *name)
{
    android_core_choice choice = android_cores_for_thread(name);
    Result result = svcSetThreadCoreMask(thread->handle, choice.preferred, choice.mask);
    if (R_FAILED(result) || name != NULL) {
        iamfish_log("pthread: %s prefers core %d of mask 0x%x, result 0x%x", name != NULL ? name : "unnamed",
                    choice.preferred, (unsigned)choice.mask, result);
    }
}

int android_pthread_setname(android_thread *record, const char *name)
{
    if (record == NULL || name == NULL) {
        return ANDROID_ERR_INVAL;
    }
    if (record != &foreign_record) {
        snprintf(record->name, sizeof record->name, "%s", name);
        choose_cores(&record->handle, name);
    }
    return 0;
}

static int start_native_thread(android_thread *record)
{
    Result created = threadCreate(&record->handle, thread_entry, record, record->stack,
                                  record->stack_size, ANDROID_THREAD_PRIORITY, ANDROID_CORE_REST);
    if (R_FAILED(created)) {
        return ANDROID_ERR_AGAIN;
    }
    choose_cores(&record->handle, NULL);
    if (R_FAILED(threadStart(&record->handle))) {
        threadClose(&record->handle);
        return ANDROID_ERR_AGAIN;
    }
    return 0;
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
    record->native = &record->handle;
    record->arg = arg;
    record->attributes = attr != NULL ? attr->flags : 0u;
    *out = record; /* the new thread may read its own id at once */
    status = record->stack != NULL
        ? start_native_thread(record)
        : ANDROID_ERR_AGAIN;
    if (status != 0) {
        free(record->stack);
        record->in_use = 0;
        return status;
    }
    return 0;
}

int android_pthread_join(android_thread *record, void **result)
{
    if (record == NULL || record == &foreign_record || record->attributes & ANDROID_ATTR_DETACHED) {
        return ANDROID_ERR_INVAL;
    }
    threadWaitForExit(&record->handle);
    if (result != NULL) {
        *result = record->result;
    }
    release_record(record);
    return 0;
}

int android_pthread_detach(android_thread *record)
{
    if (record == NULL || record == &foreign_record) {
        return ANDROID_ERR_INVAL;
    }
    record->attributes |= ANDROID_ATTR_DETACHED;
    return 0;
}

void android_pthread_exit(void *value)
{
    finish_thread(android_pthread_self(), value);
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
    int status = ANDROID_ERR_AGAIN;
    int index = 0;
    if (key == NULL) {
        return ANDROID_ERR_INVAL;
    }
    mutexLock(&table_lock);
    for (index = 0; index < ANDROID_MAX_KEYS && status != 0; index++) {
        if (!key_table[index].used) {
            key_table[index].destructor = destructor;
            key_table[index].used = 1;
            *key = index;
            status = 0;
        }
    }
    mutexUnlock(&table_lock);
    return status;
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

/* The control word goes 0, running, done. No lock is held during init, so init may use another once. */
int android_pthread_once(int *control, void (*init)(void))
{
    int expected = 0;
    if (control == NULL || init == NULL) {
        return ANDROID_ERR_INVAL;
    }
    if (__atomic_compare_exchange_n(control, &expected, ONCE_RUNNING, false, __ATOMIC_ACQUIRE, __ATOMIC_ACQUIRE)) {
        init();
        __atomic_store_n(control, ONCE_DONE, __ATOMIC_RELEASE);
        return 0;
    }
    while (__atomic_load_n(control, __ATOMIC_ACQUIRE) != ONCE_DONE) {
        svcSleepThread(ONCE_POLL_NS);
    }
    return 0;
}

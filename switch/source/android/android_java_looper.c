/* Handler, Looper, HandlerThread, Message and Choreographer: queues of messages, each with its thread.
 * Handler: list {looper, callback}. Message: list {handler}, text "what arg1". HandlerThread: list {looper}.
 * Looper and Choreographer: the payload is the address of a message_queue. */
#include <stdio.h>
#include <stdlib.h>
#include <time.h>

#include "android_java.h"
#include "android_java_proxy.h"
#include "android_lock.h"
#include "android_vsync.h"

#define IDLE_WAIT_NS 1000000000ull
#define NS_PER_MS 1000000ull

typedef enum { TASK_MESSAGE, TASK_RUNNABLE, TASK_FRAME } task_kind;

typedef struct queue_task {
    struct queue_task *next;
    uint64_t due;
    task_kind kind;
    jobject object;
} queue_task;

typedef struct {
    android_lock lock;
    android_condition changed;
    queue_task *tasks; /* by due time */
    android_worker worker;
    int running;
    int quitting;
} message_queue;

static const android_callback HANDLE_MESSAGE = {"android/os/Handler$Callback", "handleMessage", "(Landroid/os/Message;)Z"};
static const android_callback RUN = {"java/lang/Runnable", "run", "()V"};
static const android_callback DO_FRAME = {"android/view/Choreographer$FrameCallback", "doFrame", "(J)V"};

static __thread message_queue *current_queue;

static uint64_t now_ns(void)
{
    struct timespec now;
    clock_gettime(CLOCK_MONOTONIC, &now);
    return (uint64_t)now.tv_sec * 1000000000ull + (uint64_t)now.tv_nsec;
}

/* ---- the queue ---------------------------------------------------------------------- */

static message_queue *new_queue(void)
{
    message_queue *queue = calloc(1, sizeof *queue);
    if (queue != NULL) {
        android_lock_init(&queue->lock);
        android_condition_init(&queue->changed);
    }
    return queue;
}

static jvalue add_task(message_queue *queue, task_kind kind, jobject object, uint64_t due)
{
    queue_task *task = calloc(1, sizeof *task);
    queue_task **place = NULL;
    if (queue == NULL || task == NULL) {
        free(task);
        return java_bool(0);
    }
    android_jni_retain(object);
    *task = (queue_task){NULL, due, kind, object};
    android_lock_take(&queue->lock);
    place = &queue->tasks;
    while (*place != NULL && (*place)->due <= due) {
        place = &(*place)->next;
    }
    task->next = *place;
    *place = task;
    android_condition_wake(&queue->changed);
    android_lock_give(&queue->lock);
    return java_bool(1);
}

static void free_task(queue_task *task)
{
    android_jni_release(task->object);
    free(task);
}

static queue_task *unlink_task(queue_task **place)
{
    queue_task *task = *place;
    *place = task->next;
    return task;
}

/* The next task that is due, or NULL when the queue ends. Waits as long as needed. */
static queue_task *next_task(message_queue *queue)
{
    queue_task *task = NULL;
    android_lock_take(&queue->lock);
    while (!queue->quitting && task == NULL) {
        uint64_t now = now_ns();
        if (queue->tasks != NULL && queue->tasks->due <= now) {
            task = unlink_task(&queue->tasks);
            continue;
        }
        android_condition_wait(&queue->changed, &queue->lock, queue->tasks != NULL ? queue->tasks->due - now : IDLE_WAIT_NS);
    }
    android_lock_give(&queue->lock);
    return task;
}

/* ---- running the tasks -------------------------------------------------------------- */

static void run_message(jobject message)
{
    jobject handler = android_jni_list_get(message, 0);
    jobject callback = android_jni_list_get(handler, 1);
    android_java_call_back(callback, &HANDLE_MESSAGE, message);
    android_jni_release(callback);
    android_jni_release(handler);
}

static void run_frame(jobject callback)
{
    jobject time = NULL;
    android_vsync_wait();
    time = java_boxed_long((jlong)now_ns());
    android_java_call_back(callback, &DO_FRAME, time);
    android_jni_release(time);
}

static void run_task(const queue_task *task)
{
    switch (task->kind) {
    case TASK_MESSAGE: run_message(task->object); return;
    case TASK_RUNNABLE: android_java_call_back(task->object, &RUN, NULL); return;
    case TASK_FRAME: run_frame(task->object); return;
    }
}

static void *run_queue(void *argument)
{
    message_queue *queue = argument;
    queue_task *task = NULL;
    current_queue = queue;
    while ((task = next_task(queue)) != NULL) {
        run_task(task);
        free_task(task);
    }
    return NULL;
}

static void start_queue(message_queue *queue)
{
    if (queue != NULL && !queue->running) {
        queue->running = android_worker_start(&queue->worker, run_queue, queue) == 0;
    }
}

/* ---- Looper and HandlerThread ------------------------------------------------------- */

static jobject object_for(const char *class_name, message_queue *queue)
{
    jobject object = android_jni_new_object(class_name, NULL);
    android_jni_set_data(object, &queue, sizeof queue);
    return object;
}

static message_queue *queue_of(jobject object)
{
    size_t size = 0;
    message_queue *const *queue = android_jni_object_data(object, &size);
    return queue != NULL && size == sizeof *queue ? *queue : NULL;
}

/* Android's main thread shows windows and is not the one that runs the game, so it is a queue of its own. */
static message_queue *main_queue(void)
{
    static android_recursive_lock lock = ANDROID_RECURSIVE_LOCK_INIT;
    static message_queue *queue = NULL;
    android_recursive_lock_take(&lock);
    if (queue == NULL) {
        queue = new_queue();
        start_queue(queue);
    }
    android_recursive_lock_give(&lock);
    return queue;
}

JAVA_METHOD(get_main_looper) { JAVA_UNUSED(); return java_object(object_for("android/os/Looper", main_queue())); }

JAVA_METHOD(construct_thread)
{
    jobject looper = object_for("android/os/Looper", new_queue());
    (void)args;
    android_jni_list_add(self, looper);
    android_jni_release(looper);
    return java_nothing();
}

static message_queue *queue_of_first(jobject holder)
{
    jobject looper = android_jni_list_get(holder, 0);
    message_queue *queue = queue_of(looper);
    android_jni_release(looper);
    return queue;
}

JAVA_METHOD(start_thread) { (void)args; start_queue(queue_of_first(self)); return java_nothing(); }
JAVA_METHOD(get_looper) { (void)args; return java_object(android_jni_list_get(self, 0)); }

JAVA_METHOD(is_alive)
{
    message_queue *queue = queue_of_first(self);
    (void)args;
    return java_bool(queue != NULL && queue->running && !queue->quitting);
}

/* The queue itself is kept: handlers and loopers may still point at it. */
JAVA_METHOD(join_thread)
{
    message_queue *queue = queue_of_first(self);
    (void)args;
    if (queue != NULL && queue->running) {
        android_worker_join(queue->worker);
        queue->running = 0;
    }
    return java_nothing();
}

JAVA_METHOD(quit)
{
    message_queue *queue = queue_of(self);
    (void)args;
    if (queue != NULL) {
        android_lock_take(&queue->lock);
        queue->quitting = 1;
        android_condition_wake(&queue->changed);
        android_lock_give(&queue->lock);
    }
    return java_nothing();
}

/* ---- Handler and Message ------------------------------------------------------------ */

JAVA_METHOD(construct_handler)
{
    android_jni_list_add(self, args[0].l);
    return java_nothing();
}

JAVA_METHOD(construct_handler_with_callback)
{
    android_jni_list_add(self, args[0].l);
    android_jni_list_add(self, args[1].l);
    return java_nothing();
}

static message_queue *queue_of_handler(jobject handler)
{
    message_queue *queue = queue_of_first(handler);
    return queue != NULL ? queue : main_queue();
}

JAVA_METHOD(post) { return add_task(queue_of_handler(self), TASK_RUNNABLE, args[0].l, now_ns()); }

JAVA_METHOD(post_delayed)
{
    uint64_t delay = args[1].j > 0 ? (uint64_t)args[1].j * NS_PER_MS : 0;
    return add_task(queue_of_handler(self), TASK_RUNNABLE, args[0].l, now_ns() + delay);
}

JAVA_METHOD(run_on_ui_thread)
{
    (void)self;
    add_task(main_queue(), TASK_RUNNABLE, args[0].l, now_ns());
    return java_nothing();
}

static jvalue message_for(jobject handler, jint what, jint argument)
{
    char text[32];
    jobject message = android_jni_new_object_list("android/os/Message", 1);
    snprintf(text, sizeof text, "%d %d", (int)what, (int)argument);
    android_jni_set_text(message, text);
    android_jni_list_set(message, 0, handler);
    return java_object(message);
}

JAVA_METHOD(obtain_message) { return message_for(self, args[0].i, 0); }
JAVA_METHOD(obtain_message_with_arguments) { return message_for(self, args[0].i, args[1].i); }
JAVA_METHOD(get_target) { (void)args; return java_object(android_jni_list_get(self, 0)); }

JAVA_METHOD(send_to_target)
{
    jobject handler = android_jni_list_get(self, 0);
    (void)args;
    add_task(queue_of_handler(handler), TASK_MESSAGE, self, now_ns());
    android_jni_release(handler);
    return java_nothing();
}

static jint message_part(jobject message, int part)
{
    const char *text = android_jni_object_text(message);
    int values[2] = {0, 0};
    if (text != NULL) {
        sscanf(text, "%d %d", &values[0], &values[1]);
    }
    return values[part];
}

static jvalue field_what(jobject self) { return java_int(message_part(self, 0)); }
static jvalue field_arg1(jobject self) { return java_int(message_part(self, 1)); }

/* ---- Choreographer ------------------------------------------------------------------ */

JAVA_METHOD(get_choreographer)
{
    JAVA_UNUSED();
    return java_object(object_for("android/view/Choreographer", current_queue != NULL ? current_queue : main_queue()));
}

JAVA_METHOD(post_frame_callback)
{
    add_task(queue_of(self), TASK_FRAME, args[0].l, now_ns());
    return java_nothing();
}

JAVA_METHOD(remove_frame_callback)
{
    message_queue *queue = queue_of(self);
    queue_task **place = NULL;
    if (queue == NULL) {
        return java_nothing();
    }
    android_lock_take(&queue->lock);
    place = &queue->tasks;
    while (*place != NULL) {
        if ((*place)->kind == TASK_FRAME && (*place)->object == args[0].l) {
            free_task(unlink_task(place));
            continue;
        }
        place = &(*place)->next;
    }
    android_lock_give(&queue->lock);
    return java_nothing();
}

static const android_served_method METHODS[] = {
    {"getMainLooper", "()Landroid/os/Looper;", 1, get_main_looper},
    {"<init>", "(Ljava/lang/String;)V", 0, construct_thread},
    {"start", "()V", 0, start_thread},
    {"join", "()V", 0, join_thread},
    {"isAlive", "()Z", 0, is_alive},
    {"getLooper", "()Landroid/os/Looper;", 0, get_looper},
    {"quit", "()V", 0, quit},
    {"<init>", "(Landroid/os/Looper;)V", 0, construct_handler},
    {"<init>", "(Landroid/os/Looper;Landroid/os/Handler$Callback;)V", 0, construct_handler_with_callback},
    {"post", "(Ljava/lang/Runnable;)Z", 0, post},
    {"postDelayed", "(Ljava/lang/Runnable;J)Z", 0, post_delayed},
    {"runOnUiThread", "(Ljava/lang/Runnable;)V", 0, run_on_ui_thread},
    {"obtainMessage", "(I)Landroid/os/Message;", 0, obtain_message},
    {"obtainMessage", "(III)Landroid/os/Message;", 0, obtain_message_with_arguments},
    {"getTarget", "()Landroid/os/Handler;", 0, get_target},
    {"sendToTarget", "()V", 0, send_to_target},
    {"getInstance", "()Landroid/view/Choreographer;", 1, get_choreographer},
    {"postFrameCallback", "(Landroid/view/Choreographer$FrameCallback;)V", 0, post_frame_callback},
    {"removeFrameCallback", "(Landroid/view/Choreographer$FrameCallback;)V", 0, remove_frame_callback},
};

static const android_served_field FIELDS[] = {
    {"what", "I", 0, field_what},
    {"arg1", "I", 0, field_arg1},
};

const android_java_domain ANDROID_JAVA_LOOPER = {METHODS, ANDROID_COUNT(METHODS), FIELDS, ANDROID_COUNT(FIELDS), NULL};

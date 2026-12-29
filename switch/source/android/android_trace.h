/* Records who asked for something that failed, for scripts/switch/symbolize.py. */
#ifndef IAMFISH_ANDROID_TRACE_H
#define IAMFISH_ANDROID_TRACE_H

/* Logs the code addresses of the game libraries found on the calling stack, nearest first. Unity is built
 * without frame pointers, so old values may appear among the real callers. */
void android_trace_callers(const char *reason);

#endif /* IAMFISH_ANDROID_TRACE_H */

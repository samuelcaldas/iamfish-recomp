/* Log sink of the loader: one line per call, appended to a file, safe from any thread. */
#ifndef IAMFISH_LOADER_LOG_H
#define IAMFISH_LOADER_LOG_H

#include <stdio.h>

/* Opens the log file in append mode. Without an open file, lines go to stderr. */
int loader_log_open(const char *path);
void loader_log_close(void);

#endif /* IAMFISH_LOADER_LOG_H */

/* A real handle to our own process, which the code mapping calls require. */
#ifndef IAMFISH_PROCESS_HANDLE_H
#define IAMFISH_PROCESS_HANDLE_H

#include <switch.h>

/* The handle given by the homebrew launcher, or our own when started without one. INVALID_HANDLE on failure. */
Handle process_handle_own(void);

#endif /* IAMFISH_PROCESS_HANDLE_H */

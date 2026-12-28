/* Platform set-up that the portable loader needs: the stub table for unresolved functions. */
#ifndef IAMFISH_LOADER_PLATFORM_H
#define IAMFISH_LOADER_PLATFORM_H

/* Registers the stub table of this build (assembly on the Switch, nothing on the host). */
void loader_platform_init(void);

#endif /* IAMFISH_LOADER_PLATFORM_H */

/* Symbols no library or table provides. Each name gets one stub (functions) or one zeroed block (data). */
#ifndef IAMFISH_LOADER_UNRESOLVED_H
#define IAMFISH_LOADER_UNRESOLVED_H

#include <stddef.h>
#include <stdint.h>

#include "loader_status.h"

#define LOADER_MAX_UNRESOLVED 2048u

/* Where the assembly stub table lives: entry i is at base + i * slot_bytes. NULL base means no stubs (host). */
void loader_unresolved_set_stub_table(uintptr_t base, size_t slot_bytes, size_t count);

/* Returns the address to bind a missing symbol to, recording it once by name. */
LoaderStatus loader_unresolved_bind(const char *name, int is_data, uint64_t *address);

/* Called from the stub trampoline: logs the first call of the stub with this index. */
void loader_unresolved_hit(uint64_t index);

/* Number of distinct unresolved names so far, and the name at index (or "" when out of range). */
size_t loader_unresolved_count(void);
const char *loader_unresolved_name(size_t index);

/* Writes every unresolved name to the log, one line each. */
void loader_unresolved_log_all(void);

#endif /* IAMFISH_LOADER_UNRESOLVED_H */

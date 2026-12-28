/* Loads one ARM64 shared object: parse, map, copy, relocate, and record what init needs. */
#ifndef IAMFISH_LOADER_MODULE_LOAD_H
#define IAMFISH_LOADER_MODULE_LOAD_H

#include <stdio.h>

#include "loader_mem_backend.h"
#include "loader_module.h"

/* Loads the library from stream (size bytes) into module, which is filled on success.
 * Failures are logged with the library name, the status and the offending relocation or tag. */
LoaderStatus loader_module_load(FILE *stream, uint64_t size, const char *name, const LoaderMemBackend *mem,
                                LoaderModule *module);

#endif /* IAMFISH_LOADER_MODULE_LOAD_H */

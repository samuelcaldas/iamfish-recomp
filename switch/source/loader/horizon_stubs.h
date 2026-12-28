/* Assembly stub table for unresolved functions (Switch only). Entry i logs its first call and returns 0. */
#ifndef IAMFISH_HORIZON_STUBS_H
#define IAMFISH_HORIZON_STUBS_H

#include <stddef.h>

#define IAMFISH_STUB_COUNT 2048u
#define IAMFISH_STUB_BYTES 8u /* movz + b, see horizon_stubs.c */

extern const char iamfish_stub_table[];

#endif /* IAMFISH_HORIZON_STUBS_H */

/* Result codes of the loader. Every failure is named, so the screen and the log say what broke. */
#ifndef IAMFISH_LOADER_STATUS_H
#define IAMFISH_LOADER_STATUS_H

typedef enum {
    LOADER_OK = 0,
    LOADER_ERR_IO,               /* read or open failed, or the file is truncated */
    LOADER_ERR_BAD_MAGIC,        /* not an ELF file */
    LOADER_ERR_BAD_CLASS,        /* not ELF64 little endian version 1 */
    LOADER_ERR_BAD_MACHINE,      /* not AArch64 */
    LOADER_ERR_BAD_TYPE,         /* not a shared object */
    LOADER_ERR_BAD_LAYOUT,       /* program headers out of file, misordered or overlapping */
    LOADER_ERR_NO_DYNAMIC,       /* no PT_DYNAMIC */
    LOADER_ERR_BAD_DYNAMIC,      /* dynamic table points outside the image */
    LOADER_ERR_UNSUPPORTED_RELOC,/* relocation type the loader does not implement */
    LOADER_ERR_UNSUPPORTED_TAG,  /* packed or unsupported dynamic tag (named in the log) */
    LOADER_ERR_UNSUPPORTED_TLS,  /* the library has PT_TLS; thread-local storage is not implemented */
    LOADER_ERR_NO_MEMORY,
    LOADER_ERR_MEMORY_MAP,       /* the kernel refused a mapping or permission change */
    LOADER_ERR_TOO_MANY_MODULES,
    LOADER_ERR_STUBS_EXHAUSTED,  /* more unresolved functions than stub slots */
    LOADER_ERR_INIT_FAILED,      /* an initializer or JNI_OnLoad reported failure */
} LoaderStatus;

const char *loader_status_name(LoaderStatus status);

#endif /* IAMFISH_LOADER_STATUS_H */

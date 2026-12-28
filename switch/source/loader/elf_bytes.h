/* Little-endian field decoding from a byte buffer. Avoids alignment and host endianness issues. */
#ifndef IAMFISH_ELF_BYTES_H
#define IAMFISH_ELF_BYTES_H

#include <stdint.h>

static inline uint16_t elf_le16(const uint8_t *p) {
    return (uint16_t)(p[0] | (p[1] << 8));
}

static inline uint32_t elf_le32(const uint8_t *p) {
    return (uint32_t)p[0] | ((uint32_t)p[1] << 8) | ((uint32_t)p[2] << 16) | ((uint32_t)p[3] << 24);
}

static inline uint64_t elf_le64(const uint8_t *p) {
    return (uint64_t)elf_le32(p) | ((uint64_t)elf_le32(p + 4) << 32);
}

static inline void elf_put_le64(uint8_t *p, uint64_t value) {
    for (int i = 0; i < 8; i++) {
        p[i] = (uint8_t)(value >> (8 * i));
    }
}

#endif /* IAMFISH_ELF_BYTES_H */

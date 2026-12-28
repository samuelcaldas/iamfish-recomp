/* Translation of error numbers and open flags between newlib (devkitA64) and Linux/bionic. */
#ifndef IAMFISH_ANDROID_ERRNO_H
#define IAMFISH_ANDROID_ERRNO_H

/* Returns the Linux/bionic value for a newlib errno; unknown values are returned unchanged. */
int android_errno_from_newlib(int newlib_errno);

/* Returns the newlib open flags for Linux/bionic O_* flags. O_CLOEXEC maps to newlib's
 * no-inherit flag; bits newlib lacks are dropped. */
int android_open_flags_to_newlib(int bionic_flags);

/* Inverse of android_open_flags_to_newlib, for F_GETFL results. */
int android_open_flags_from_newlib(int newlib_flags);

#endif /* IAMFISH_ANDROID_ERRNO_H */

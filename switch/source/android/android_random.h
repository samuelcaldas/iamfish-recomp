#ifndef IAMFISH_ANDROID_RANDOM_H
#define IAMFISH_ANDROID_RANDOM_H

/* android_map_path sends /dev/urandom and /dev/random to this device. */
#define ANDROID_RANDOM_DEVICE "random"

void android_random_install(void);

#endif /* IAMFISH_ANDROID_RANDOM_H */

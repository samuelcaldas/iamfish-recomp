#ifndef IAMFISH_ANDROID_VSYNC_H
#define IAMFISH_ANDROID_VSYNC_H

#define ANDROID_FRAME_NS 16666667ull

/* Returns when the display starts its next frame, or after one frame time if it cannot say. */
void android_vsync_wait(void);

#endif /* IAMFISH_ANDROID_VSYNC_H */

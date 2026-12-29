/* The console's touch screen presented to Unity as Android touch events. */
#ifndef IAMFISH_ANDROID_TOUCH_H
#define IAMFISH_ANDROID_TOUCH_H

#include "android_input.h"

/* Sends the events that lead from one set of fingers to the next: one for each finger that leaves or lands, as
 * Android does, and one move for the others. */
void android_touch_send_changes(const IamFishTouchState *previous, const IamFishTouchState *current, jlong time_ms,
                                android_input_sink sink);

#endif /* IAMFISH_ANDROID_TOUCH_H */

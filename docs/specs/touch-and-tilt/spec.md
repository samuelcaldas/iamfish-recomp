# Touch, Tilt and Threads

Status: approved. Asked by the user on 2026-12-29: "multithread otimizado", touch and accelerometer on Android and Switch, "alem obviamente dos controles normais". See the [plan](plan.md). Sensitivity and the tilt switch are also in the [settings screen](../settings-screen/spec.md).

## What must be true

### Touch
1. From a cold start, a player with no controller can reach the first level, swim, turn the camera, swim up and down, use the ability, respawn, pause and go back in every menu.
2. The left half of the screen is a stick that appears under the thumb. Dragging on the right half turns the camera. Both work at the same time as a button.
3. The buttons appear with the first touch and go away when a controller is used. Nothing changes for a player who never touches the screen.
4. A finger on the screen is never read as a mouse: steering does not turn the camera, and the Bossa mode keeps working.
   The level map has only the pause button, at the top left, because the score is at the top right.
5. The buttons stay inside the safe area of the screen.

### Tilt
6. Tilting steers like the left stick. It works only while touch is in use, so a console lying on a table does not steer a player who holds a controller.
7. The position in which the player holds the device when play starts is the neutral one. A button on the screen turns tilt off and on, takes the neutral position again and is remembered.
8. The stronger of stick and tilt wins; they are not added. Small movements do nothing.
9. The picture does not rotate to portrait while the player tilts.

### Controllers
10. Every button and stick of a controller works as before on both editions.

### Threads
11. Unity draws on a thread of its own on Android and Switch.
12. On Switch the main thread and the drawing thread have different cores, and the job threads do not take the core of the drawing thread.

## Edge cases
- Third and later fingers, a finger that leaves the screen, a call or the HOME menu during a touch: everything held is released.
- No accelerometer: the tilt button is not shown.
- Docked Switch: the screen gives no touches, so the buttons do not appear.

## Out of scope
Gyroscope aiming, rebinding or moving the buttons, vibration.

## Limits of the checks
The emulators do not measure the speed of a real console, and the Switch emulator may give no motion. What only a real device can prove is reported as not proven.

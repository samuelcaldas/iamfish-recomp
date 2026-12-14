# Linux UI flow driver repair

The UI smoke must find only the window belonging to its own player process and
must not stop other instances. X11 commands must have bounded waits: GNOME did
not complete `windowactivate --sync` during the 2026-12-11 run, causing a long
stall before the Play input. If window activation fails, attempt direct window
focus and report failures rather than reporting success without a transition.
`PlayerInputService` starts with controller type `Null` and locks the cursor;
the first recognized mouse/keyboard input changes it to `MouseKeyboard` and
restores the cursor mode selected by the menu. Prime the input separately and
wait for that controller transition before clicking Play, so the first click is
not consumed while the pointer is locked. This is a hypothesis to validate
against the player; report failure when the expected input state does not appear.
The driver records save-button construction separately from save-panel
visibility. After the buttons are built, it captures the frame and uses
Tesseract OCR to require the `SELECT SAVE DATA` panel title before it attempts
save selection. This prevents a background panel build from counting as a
visible UI transition. It then requires the map scene and a gameplay scene,
captures each observed state, and treats an incomplete flow as a gate failure.

On 2026-12-13 the default-environment player built slot buttons for the
existing save, but OCR still found the main-menu options and did not find the
save-panel title. The UI flow stops at that evidence with `slots_open=false`,
`save_buttons_built=true`, and no map or gameplay scene. The run had zero
crashes, `NullReferenceException`, and `DllNotFoundException`; see
[visual evidence](visual-evidence.md) and
`generated/linux-ui-flow-2026-12-13-default-environment-visual-check-report.json`.

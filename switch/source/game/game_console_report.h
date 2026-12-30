/* What the console itself says, for judging speed on real hardware. See docs/specs/switch-performance/spec.md. */
#ifndef IAMFISH_GAME_CONSOLE_REPORT_H
#define IAMFISH_GAME_CONSOLE_REPORT_H

#include <stdbool.h>

/* Always: one block in the log with build, system version, program mode, memory, cores and clocks. */
void game_console_report_header(void);

/* False when the program has too little memory for the game, as when the homebrew menu came from the album. */
bool game_console_memory_enough(void);

/* With "-iamfish-console-report" in the arguments: every 5 s clocks, temperature, load of the graphics chip, of each
 * core and of each busy thread, and frame times. */
void game_console_report_start(const char *arguments);
void game_console_report_stop(void);

/* Call once per frame on the main thread. */
void game_console_report_frame(void);

#endif /* IAMFISH_GAME_CONSOLE_REPORT_H */

/* Asks the system for one of its faster graphics settings for handheld games. */
#ifndef IAMFISH_GAME_PERFORMANCE_H
#define IAMFISH_GAME_PERFORMANCE_H

/* 384 MHz, unless "-iamfish-graphics-mhz=307" or "=460" is in the arguments. All three are settings that the system
 * offers to games (https://switchbrew.org/wiki/PTM_services), and it goes back to its own when the game ends. */
void game_performance_start(const char *arguments);

#endif /* IAMFISH_GAME_PERFORMANCE_H */

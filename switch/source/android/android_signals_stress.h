/* Hunts for threads that never run again after a garbage collection. See android_signals_stress_nx.c. */
#ifndef IAMFISH_ANDROID_SIGNALS_STRESS_H
#define IAMFISH_ANDROID_SIGNALS_STRESS_H

/* True when arguments.txt asks for the test. */
int android_signals_stress_asked(void);

/* Runs for about a minute and logs the outcome. Returns 0 when every thread kept working. */
int android_signals_stress(void);

#endif /* IAMFISH_ANDROID_SIGNALS_STRESS_H */

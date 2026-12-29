/* The full chip number for switch-mesa. libdrm_nouveau takes only the family (0x120) as the chip, but Mesa enables the
 * compressed texture formats of the Tegra X1 (ASTC, ETC2) for 0x12b alone. Without this Mesa expands every compressed
 * texture to RGBA in memory, 4 to 8 times its size. The linker sends the calls here (--wrap in switch/Makefile). */
#include <switch.h>

const nvioctl_gpu_characteristics *__real_nvGpuGetCharacteristics(void);
const nvioctl_gpu_characteristics *__wrap_nvGpuGetCharacteristics(void);

const nvioctl_gpu_characteristics *__wrap_nvGpuGetCharacteristics(void) {
    static nvioctl_gpu_characteristics full;
    full = *__real_nvGpuGetCharacteristics();
    full.arch |= full.impl;
    return &full;
}

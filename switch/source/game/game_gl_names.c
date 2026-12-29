/* Unity asks for BC6H and BC7 textures by the desktop name of the extension. The driver has them under the GLES
 * name, with the same numbers. Without this, Unity expands every lightmap to four or eight times its size. */
#include <string.h>
#include "game_gl_names.h"

static const struct {
    const char *driver;
    const char *unity;
} RENAMED[] = {
    { "GL_EXT_texture_compression_bptc", "GL_ARB_texture_compression_bptc" },
};

const char *game_gl_name_for_unity(const char *name) {
    for (size_t i = 0; name != NULL && i < sizeof(RENAMED) / sizeof(RENAMED[0]); i++) {
        if (strcmp(RENAMED[i].driver, name) == 0) {
            return RENAMED[i].unity;
        }
    }
    return name;
}

#---------------------------------------------------------------------------------
# Nintendo Switch .nro for iamfish. Normally run inside the iamfish-switch image
# by tools/build_switch.py, which sets DEVKITPRO for you.
# Source folders are mirrored into switch/build/, so same-named files in different
# folders do not collide. Missing or empty folders are fine.
#---------------------------------------------------------------------------------
.SUFFIXES:

ifeq ($(strip $(DEVKITPRO)),)
$(error "Please set DEVKITPRO in your environment. export DEVKITPRO=/opt/devkitpro")
endif

TOPDIR ?= $(CURDIR)
include $(DEVKITPRO)/libnx/switch_rules

TARGET      := iamfish
APP_TITLE   := I Am Fish
APP_AUTHOR  := iamfish port
APP_VERSION := 0.1.0
BUILD       := build
OUTPUT      := ../build/switch/$(TARGET)
SOURCE_DIRS := source source/loader source/android source/game ../runtime/src
INCLUDE_DIRS := include ../runtime/include source/loader
EXCLUDED_SOURCES := desktop_main.c

ARCH      := -march=armv8-a+crc+crypto -mtune=cortex-a57 -mtp=soft -fPIE
WARNINGS  := -Wall -Wextra
INCLUDE   := $(foreach dir,$(INCLUDE_DIRS),-I$(dir)) -I$(LIBNX)/include -I$(PORTLIBS)/include
CFLAGS    := -g $(WARNINGS) -O2 -ffunction-sections $(ARCH) -D__SWITCH__ $(INCLUDE)
CXXFLAGS  := $(CFLAGS) -fno-rtti -fno-exceptions
ASFLAGS   := -g $(ARCH)
# game_gpu_identity_nx.c explains the wrapped function.
LDFLAGS   := -specs=$(DEVKITPRO)/libnx/switch.specs -g $(ARCH) -Wl,--wrap=nvGpuGetCharacteristics
LD        := $(CC)
LIBS      := -lEGL -lglapi -lGLESv2 -ldrm_nouveau -lz -lnx -lm -lstdc++ -lsupc++
LIBDIRS   := $(PORTLIBS) $(LIBNX)
LIBPATHS  := $(foreach dir,$(LIBDIRS),-L$(dir)/lib)

SOURCES   := $(filter-out $(foreach f,$(EXCLUDED_SOURCES),%/$(f)),$(foreach dir,$(SOURCE_DIRS),$(wildcard $(dir)/*.c)))
OBJECTS   := $(patsubst ../%.c,$(BUILD)/_up/%.o,$(filter ../%,$(SOURCES))) \
             $(patsubst %.c,$(BUILD)/%.o,$(filter-out ../%,$(SOURCES)))
DEPENDS   := $(OBJECTS:.o=.d)

.PHONY: all clean

all: $(OUTPUT).nro

# Name and version shown by the homebrew menu. Emulators refuse a .nro without this section.
NROFLAGS := --nacp=$(OUTPUT).nacp

# The game's own icon, made by scripts/extract_game_icon.py. tools/build_switch.py runs it first.
ICON := $(wildcard ../generated/icon/icon.jpg)
ifneq ($(ICON),)
NROFLAGS += --icon=$(ICON)
endif
$(OUTPUT).nro: $(OUTPUT).elf $(OUTPUT).nacp $(ICON)

$(OUTPUT).nacp: Makefile
	@mkdir -p $(dir $@)
	@nacptool --create "$(APP_TITLE)" "$(APP_AUTHOR)" "$(APP_VERSION)" $@

$(BUILD)/_up/%.o: ../%.c
	@mkdir -p $(dir $@)
	@echo $(notdir $<)
	@$(CC) -MMD -MP -MF $(@:.o=.d) $(CFLAGS) -c $< -o $@

$(BUILD)/%.o: %.c
	@mkdir -p $(dir $@)
	@echo $(notdir $<)
	@$(CC) -MMD -MP -MF $(@:.o=.d) $(CFLAGS) -c $< -o $@

$(OUTPUT).elf: $(OBJECTS) Makefile
	@mkdir -p $(dir $@)
	@echo linking $(notdir $@)
	@$(LD) $(LDFLAGS) $(OBJECTS) $(LIBPATHS) $(LIBS) -o $@

clean:
	@echo clean ...
	@rm -fr $(BUILD) $(dir $(OUTPUT))

-include $(DEPENDS)

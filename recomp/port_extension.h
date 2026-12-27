#pragma once
/*
 * Optional lifecycle callbacks for external build extensions (-DPORT_EXTENSIONS).
 * Mirrors the upstream ps3recomp v0.20.0 project template contract so diagnostic
 * overlays, input bridges, or experimental renderers can plug into the build
 * without modifying main.cpp.
 */
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

typedef struct PortExtensionCallbacks {
    void (*prepare)(const char* elf);
    void (*start)(const char* elf);
    void (*frame_poll)(void);
    void (*stop)(void);
} PortExtensionCallbacks;

int port_extension_register(const PortExtensionCallbacks* callbacks);
const PortExtensionCallbacks* port_extension(void);

#ifdef __cplusplus
}
#endif

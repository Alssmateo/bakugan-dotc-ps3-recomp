#pragma once

#include <cstdlib>
#include <cstdio>
#include <string>

#ifdef _WIN32
#include <stdlib.h>
#endif

namespace dotc {

/* Set an environment variable only if the user has not already supplied one. */
inline void set_env_default(const char* name, const char* value)
{
    const char* existing = std::getenv(name);
    if (existing && *existing) return;
#ifdef _WIN32
    _putenv_s(name, value);
#else
    setenv(name, value, 0);
#endif
}

/*
 * Apply baseline runtime defaults learned from Now Production's PS3 engine
 * (Bakugan: Battle Brawlers -> Bakugan: Defenders of the Core).
 *
 * Explicit environment variables set by the user or Run-DotC.cmd always win.
 */
inline void apply_default_env()
{
    set_env_default("PS3_TITLE", "Bakugan: Defenders of the Core");

    /* Allow dynamic/unlisted SPU overlays (such as MultiStream audio codecs
     * loaded into Local Store at runtime) to fall back to the SPU interpreter
     * until dedicated overlay lifts are generated. */
    set_env_default("SPU_INTERP_UNLIFTED", "1");
}

/* Build the candidate PARAM.SFO path inside a VFS root containing PS3_GAME/. */
inline std::string find_param_sfo(const char* vfs_root)
{
    if (!vfs_root || !*vfs_root) return {};
    std::string base(vfs_root);
    while (!base.empty() && (base.back() == '/' || base.back() == '\\')) {
        base.pop_back();
    }
    if (base.empty()) return {};

    const std::string direct = base + "/PS3_GAME/PARAM.SFO";
    if (FILE* f = std::fopen(direct.c_str(), "rb")) {
        std::fclose(f);
        return direct;
    }

    const std::string flat = base + "/PARAM.SFO";
    if (FILE* f = std::fopen(flat.c_str(), "rb")) {
        std::fclose(f);
        return flat;
    }

    return {};
}

} // namespace dotc

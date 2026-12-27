/*
 * Bakugan: Defenders of the Core (PS3) -- Game-specific hooks, PRX loader,
 * and HLE NID overrides.
 *
 * Keep main.cpp game-agnostic and put all DotC-specific NID overrides,
 * diagnostic wrappers, and lifted-function patches in this file.
 */

#include <cstdio>
#include <cstdint>
#include <cstdlib>

#include "ppu_recomp.h"
#include "port_region.h"
#include "ps3emu/ps3types.h"
#include "ps3emu/error_codes.h"
#include "ps3emu/nid.h"
#include "cellSysmodule.h"

extern "C" {
void ps3_hle_register_ctx(uint32_t nid, const char* name, void (*fn)(ppu_context*));
void ppu_register_function(uint64_t addr, void (*fn)(ppu_context*));
}

namespace {

bool env_flag_enabled(const char* name)
{
    const char* v = std::getenv(name);
    return v && v[0] && v[0] != '0';
}

/* Optional bring-up trace: set DOTC_TRACE_MODULES=1 to print every PS3 system
 * module ID requested via cellSysmoduleLoadModule alongside its HLE result. */
void trace_cellSysmoduleLoadModule(ppu_context* ctx)
{
    const u16 mod_id = static_cast<u16>(ctx->gpr[3]);
    const s32 rc = cellSysmoduleLoadModule(mod_id);
    fprintf(stderr, "[dotc][sysmodule] cellSysmoduleLoadModule(0x%04X) -> 0x%08X\n",
            static_cast<unsigned>(mod_id), static_cast<unsigned>(rc));
    ctx->gpr[3] = static_cast<int64_t>(rc);
}

} // namespace

/* ---------------------------------------------------------------------------
 * PRX loading hook (called after ppu_recomp_register, before ppu_hle_init)
 *
 * If tools/analyze_and_lift.py reports any game-shipped .sprx modules under
 * PS3_GAME/USRDIR/, lift and load them here.
 * -----------------------------------------------------------------------*/
extern "C" void ps3_load_prx_modules(void)
{
}

/* ---------------------------------------------------------------------------
 * DotC-specific HLE overrides & address patches (called after ppu_hle_init)
 * -----------------------------------------------------------------------*/
extern "C" void dotc_register_hooks(void)
{
    if (env_flag_enabled("DOTC_TRACE_MODULES")) {
        ps3_hle_register_ctx(ps3_compute_nid("cellSysmoduleLoadModule"),
                             "cellSysmoduleLoadModule",
                             trace_cellSysmoduleLoadModule);
        fprintf(stderr, "[dotc] DOTC_TRACE_MODULES enabled\n");
    }

    /*
     * Once you have lifted your decrypted EBOOT.elf (BLUS30577 or BLES01036)
     * and observed first-boot logs, register any title-specific NID overrides
     * here with ps3_hle_register_ctx(...) or lifted function hooks with
     * ppu_register_function(...).
     */
}

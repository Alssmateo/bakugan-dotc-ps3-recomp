#pragma once

#include <cstring>

/*
 * Region & disc identity helpers for Bakugan: Defenders of the Core (PS3).
 *
 * Retail Blu-ray editions:
 *   - NTSC-U (USA / Americas): BLUS30577
 *   - PAL    (Europe / AU):    BLES01036
 *
 * Build modes selected via -DDOTC_REGION=<AUTO|US|EU|SMOKE>:
 *   - AUTO  (default): accepts either retail Title ID (BLUS30577 or BLES01036)
 *                      or missing PARAM.SFO during early bring-up.
 *   - US:              pinned to BLUS30577 (rejects mismatched discs unless
 *                      DOTC_ALLOW_ANY_REGION=1).
 *   - EU:              pinned to BLES01036 (rejects mismatched discs unless
 *                      DOTC_ALLOW_ANY_REGION=1).
 *   - SMOKE:           synthetic ps3recomp smoke ELF verification build.
 */

#define DOTC_TITLE_ID_US "BLUS30577"
#define DOTC_TITLE_ID_EU "BLES01036"

#if defined(DOTC_REGION_US)
#  define DOTC_BUILD_REGION_NAME "US"
#  define DOTC_EXPECTED_TITLE_ID DOTC_TITLE_ID_US
#  define DOTC_IS_PINNED_REGION  1
#  define DOTC_IS_SMOKE_BUILD    0
#elif defined(DOTC_REGION_EU)
#  define DOTC_BUILD_REGION_NAME "EU"
#  define DOTC_EXPECTED_TITLE_ID DOTC_TITLE_ID_EU
#  define DOTC_IS_PINNED_REGION  1
#  define DOTC_IS_SMOKE_BUILD    0
#elif defined(DOTC_REGION_SMOKE)
#  define DOTC_BUILD_REGION_NAME "SMOKE"
#  define DOTC_EXPECTED_TITLE_ID "SMOKE0000"
#  define DOTC_IS_PINNED_REGION  0
#  define DOTC_IS_SMOKE_BUILD    1
#else
#  define DOTC_BUILD_REGION_NAME "AUTO"
#  define DOTC_EXPECTED_TITLE_ID ""
#  define DOTC_IS_PINNED_REGION  0
#  define DOTC_IS_SMOKE_BUILD    0
#endif

namespace dotc {

inline bool is_known_retail_title_id(const char* title_id)
{
    if (!title_id || !*title_id) return false;
    return std::strcmp(title_id, DOTC_TITLE_ID_US) == 0 ||
           std::strcmp(title_id, DOTC_TITLE_ID_EU) == 0;
}

inline bool title_id_matches_build(const char* detected_title_id)
{
#if DOTC_IS_PINNED_REGION
    if (!detected_title_id || !*detected_title_id) return false;
    return std::strcmp(detected_title_id, DOTC_EXPECTED_TITLE_ID) == 0;
#else
    (void)detected_title_id;
    return true;
#endif
}

} // namespace dotc

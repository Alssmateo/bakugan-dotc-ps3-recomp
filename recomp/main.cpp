/*
 * Bakugan: Defenders of the Core (PS3) -- Native PC Runner (ps3recomp)
 *
 * Boots a statically recompiled PS3 executable (BLUS30577 NTSC-U or BLES01036
 * PAL, or the synthetic smoke title in SMOKE mode) on top of ps3recomp v0.20+:
 *   1. Applies safe Nowpro/DotC default environment knobs.
 *   2. Reserves the 4 GB flat guest VM (Windows VEH / POSIX 4 GB-aligned arena).
 *   3. Loads the decrypted PPU ELF and derives the PS3_GAME VFS root.
 *   4. Reads PARAM.SFO into cellGame and validates regional build matching.
 *   5. Registers lifted functions, PRX modules, HLE NIDs, CRT, VFS, lv2, and
 *      DotC-specific hooks (stubs.cpp).
 *   6. Starts the RSX frame clock (D3D12 on Windows, Metal on macOS, Vulkan or
 *      null headless backend on Linux) and dispatches the guest entry OPD.
 *   7. Ensures clean audio teardown (cellAudioQuit) on process exit.
 */

#include "ppu_recomp.h"
#include "win32_compat.h"
#include "port_region.h"
#include "port_config.h"
#include "port_extension.h"

#include <atomic>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <string>

#ifndef _WIN32
#include "guest_arena.h"
#endif

#if defined(__APPLE__)
#include <CoreFoundation/CoreFoundation.h>
#include <pthread.h>
#endif

#ifdef _WIN32
#include <timeapi.h>
#endif

/* ---------------------------------------------------------------------------
 * Symbols provided by the ps3recomp PPU scaffold & runtime libraries
 * -----------------------------------------------------------------------*/
extern "C" {
uint32_t    ppu_load_elf(const char* path);
void        ppu_recomp_register(void);
void        ppu_hle_init(void);
void        ppu_sysprx_register(void);
void        ppu_fs_register(void);
void        lv2_init_syscalls(void);
int         ppu_run(uint32_t entry_opd, uint32_t stack_top);

/* Title-specific hooks implemented in stubs.cpp */
void        ps3_load_prx_modules(void);
void        dotc_register_hooks(void);

/* cellGame / cellAudio / cellOskDialog helpers from ps3recomp_runtime */
void        cellGame_init_from_paramsfo(const char* sfo_path);
const char* cellGame_get_title_id(void);
int32_t     cellAudioQuit(void);
void        cellOskDialogSetDefaultResponse(const char* text);

extern const char* ppu_vfs_root;
void        ps3_host_quit(const char* why);

extern uint32_t g_ppu_main_stack_addr;
extern uint32_t g_ppu_main_stack_size;

extern int     g_sys_process_exit_called;
extern int32_t g_sys_process_exit_code;

uint8_t* vm_base = nullptr;
extern uint32_t ppu_vm_size;

typedef void (*ps3_guest_caller_fn)(uint32_t, uint64_t, uint64_t, uint64_t, uint64_t,
                                    uint64_t, uint64_t, uint64_t, uint64_t);
extern ps3_guest_caller_fn g_ps3_guest_caller;
uint64_t ppu_guest_call(uint32_t, uint64_t, uint64_t, uint64_t, uint64_t,
                        uint64_t, uint64_t, uint64_t, uint64_t);

/* GCM / RSX frame-clock hooks */
void     cellGcmTickVBlank(void);
void     cellGcmTickFlip(void);
int      cellGcm_take_flip_pending(void);
void     cellGcm_rsx_process_fifo(void);
void     cellGcm_fifo_kick_wait(unsigned ms);
unsigned cellGcm_flip_request_count(void);
}

/* ---------------------------------------------------------------------------
 * RSX present backend selection
 * -----------------------------------------------------------------------*/
#if defined(_WIN32)
extern "C" int  rsx_d3d12_backend_init(uint32_t w, uint32_t h, const char* title);
extern "C" void rsx_d3d12_backend_present(void);
extern "C" int  rsx_d3d12_backend_pump_messages(void);
#  define rsx_backend_init    rsx_d3d12_backend_init
#  define rsx_backend_present rsx_d3d12_backend_present
#  define rsx_backend_pump    rsx_d3d12_backend_pump_messages
#  define RSX_BACKEND_NAME    "D3D12"
#elif defined(__APPLE__)
extern "C" int  rsx_metal_backend_init(uint32_t w, uint32_t h, const char* title);
extern "C" void rsx_metal_backend_present(void);
extern "C" int  rsx_metal_backend_pump_messages(void);
#  define rsx_backend_init    rsx_metal_backend_init
#  define rsx_backend_present rsx_metal_backend_present
#  define rsx_backend_pump    rsx_metal_backend_pump_messages
#  define RSX_BACKEND_NAME    "Metal"
#elif defined(PS3RECOMP_RSX_VULKAN)
extern "C" int  rsx_vulkan_backend_init(uint32_t w, uint32_t h, const char* title);
extern "C" void rsx_vulkan_backend_present(void);
extern "C" int  rsx_vulkan_backend_pump_messages(void);
#  define rsx_backend_init    rsx_vulkan_backend_init
#  define rsx_backend_present rsx_vulkan_backend_present
#  define rsx_backend_pump    rsx_vulkan_backend_pump_messages
#  define RSX_BACKEND_NAME    "Vulkan"
#else
extern "C" int  rsx_null_backend_init(uint32_t w, uint32_t h, const char* title);
extern "C" void rsx_null_backend_present(void);
extern "C" int  rsx_null_backend_pump_messages(void);
#  define rsx_backend_init    rsx_null_backend_init
#  define rsx_backend_present rsx_null_backend_present
#  define rsx_backend_pump    rsx_null_backend_pump_messages
#  define RSX_BACKEND_NAME    "null (headless software)"
#endif

/* ---------------------------------------------------------------------------
 * Guest memory & window geometry
 * -----------------------------------------------------------------------*/
#define VM_SIZE       0x100010000ull
#define STACK_TOP     0x0FF00000u
#define STACK_SIZE    0x00100000u
#define WINDOW_WIDTH  1280
#define WINDOW_HEIGHT 720

/* ---------------------------------------------------------------------------
 * Frame clock
 * -----------------------------------------------------------------------*/
static volatile LONG g_frames_presented = 0;

extern "C" unsigned ppu_boot_frames_presented(void)
{
    return (unsigned)g_frames_presented;
}

static void present_guest_frame(void)
{
    rsx_backend_present();
    InterlockedIncrement(&g_frames_presented);
}

static DWORD WINAPI frame_clock(LPVOID)
{
    const char* title = getenv("PS3_TITLE");
    if (!title || !*title) title = "Bakugan: Defenders of the Core";

    int rsx_ok = (rsx_backend_init(WINDOW_WIDTH, WINDOW_HEIGHT, title) == 0);
    fprintf(stderr, "[rsx] %s backend init %s\n", RSX_BACKEND_NAME,
            rsx_ok ? "OK -- window open" : "FAILED");

    unsigned  last_flip = 0;
    ULONGLONG next_tick = GetTickCount64();

    for (;;) {
        cellGcm_fifo_kick_wait(4);
        ULONGLONG now = GetTickCount64();

        int fired = 0;
        while ((long long)(now - next_tick) >= 0 && fired < 240) {
            cellGcmTickVBlank();
            cellGcmTickFlip();
            if (rsx_ok && cellGcm_take_flip_pending()) {
                present_guest_frame();
                last_flip = cellGcm_flip_request_count();
            }
            if (rsx_ok) cellGcm_rsx_process_fifo();
            next_tick += 16; /* ~60 Hz vblank */
            fired++;
        }
        if (fired >= 240) next_tick = now;
        if (auto poll = port_extension()->frame_poll) poll();

        if (rsx_ok) {
            if (cellGcm_take_flip_pending()) {
                present_guest_frame();
                last_flip = cellGcm_flip_request_count();
            }
            cellGcm_rsx_process_fifo();

            if (rsx_backend_pump() != 0) {
                rsx_ok = 0;
                /* Clean host shutdown: ps3_host_quit sends REQUEST_EXITGAME,
                 * waits for any in-flight save, and exits via exit(0) which
                 * invokes dotc_shutdown_once() to stop audio cleanly. */
                ps3_host_quit("window closed");
                continue;
            }

            unsigned fc = cellGcm_flip_request_count();
            if (fc != last_flip) {
                present_guest_frame();
                last_flip = fc;
            } else if (fc == 0) {
                rsx_backend_present();
            }
        }
    }
    return 0;
}

/* ---------------------------------------------------------------------------
 * VFS root resolution
 * -----------------------------------------------------------------------*/
static char s_vfs_root[1024];

static void derive_vfs_root(const char* eboot, const char* explicit_root)
{
    if (explicit_root && *explicit_root) {
        strncpy(s_vfs_root, explicit_root, sizeof(s_vfs_root) - 1);
        s_vfs_root[sizeof(s_vfs_root) - 1] = '\0';
        ppu_vfs_root = s_vfs_root;
        return;
    }

    const char* env = getenv("PS3_VFS_ROOT");
    if (env && *env) {
        ppu_vfs_root = env;
        return;
    }

    strncpy(s_vfs_root, eboot, sizeof(s_vfs_root) - 1);
    s_vfs_root[sizeof(s_vfs_root) - 1] = '\0';
    for (char* p = s_vfs_root; *p; p++) {
        if (*p == '\\') *p = '/';
    }
    /* Strip <root>/PS3_GAME/USRDIR/EBOOT.elf -> <root> */
    for (int i = 0; i < 3; i++) {
        char* s = strrchr(s_vfs_root, '/');
        if (s) *s = '\0';
    }
    if (!s_vfs_root[0]) strcpy(s_vfs_root, ".");
    ppu_vfs_root = s_vfs_root;
}

/* ---------------------------------------------------------------------------
 * Guest VM allocation
 * -----------------------------------------------------------------------*/
#ifdef _WIN32
static LONG WINAPI vm_commit_veh(EXCEPTION_POINTERS* ep)
{
    if (ep->ExceptionRecord->ExceptionCode == EXCEPTION_ACCESS_VIOLATION) {
        ULONG_PTR fault = ep->ExceptionRecord->ExceptionInformation[1];
        uintptr_t base  = (uintptr_t)vm_base;
        if (vm_base && fault >= base && fault < base + VM_SIZE) {
            void* page = (void*)(fault & ~(uintptr_t)0xFFFF);
            if (VirtualAlloc(page, 0x10000, MEM_COMMIT, PAGE_READWRITE))
                return EXCEPTION_CONTINUE_EXECUTION;
        }
    }
    return EXCEPTION_CONTINUE_SEARCH;
}
#endif

static bool alloc_guest_vm(void)
{
#ifdef _WIN32
    AddVectoredExceptionHandler(1, vm_commit_veh);
    vm_base = (uint8_t*)VirtualAlloc(NULL, VM_SIZE, MEM_RESERVE, PAGE_READWRITE);
    ppu_vm_size = 0;
#else
    vm_base = guest_arena_map(VM_SIZE);
    ppu_vm_size = 0;
    if (vm_base && ((uintptr_t)vm_base & 0xFFFFFFFFu)) {
        fprintf(stderr, "ERROR: guest arena at %p is not 4 GB aligned\n", (void*)vm_base);
        guest_arena_unmap(vm_base, VM_SIZE);
        vm_base = nullptr;
    }
#endif
    return vm_base != nullptr;
}

/* ---------------------------------------------------------------------------
 * Guest callback bridge & clean process teardown
 * -----------------------------------------------------------------------*/
static void harness_guest_caller(uint32_t opd, uint64_t a0, uint64_t a1,
                                 uint64_t a2, uint64_t a3, uint64_t a4,
                                 uint64_t a5, uint64_t a6, uint64_t a7)
{
    ppu_guest_call(opd, a0, a1, a2, a3, a4, a5, a6, a7);
}

static void dotc_shutdown_once(void)
{
    static std::atomic<bool> stopped{false};
    if (stopped.exchange(true)) return;
    if (auto stop = port_extension()->stop) stop();
    /* Always stop the host audio mixer cleanly so no background audio thread
     * outlives window close or blocks subsequent Windows rebuilds. */
    (void)cellAudioQuit();
}

#if defined(__APPLE__)
struct guest_run { uint32_t entry, stack_top; int rc; volatile int done; };

static void* guest_thread(void* arg)
{
    guest_run* g = (guest_run*)arg;
    g->rc = ppu_run(g->entry, g->stack_top);
    __atomic_store_n(&g->done, 1, __ATOMIC_RELEASE);
    CFRunLoopStop(CFRunLoopGetMain());
    return nullptr;
}

static int run_guest(uint32_t entry, uint32_t stack_top)
{
    static guest_run g;
    g.entry = entry; g.stack_top = stack_top; g.rc = 0; g.done = 0;
    pthread_attr_t attr;
    pthread_attr_init(&attr);
    pthread_attr_setstacksize(&attr, 256u * 1024u * 1024u);
    pthread_t th;
    int err = pthread_create(&th, &attr, guest_thread, &g);
    pthread_attr_destroy(&attr);
    if (err != 0) {
        fprintf(stderr, "[boot] could not start guest thread (%d)\n", err);
        return -1;
    }
    while (!__atomic_load_n(&g.done, __ATOMIC_ACQUIRE))
        CFRunLoopRunInMode(kCFRunLoopDefaultMode, 0.05, false);
    pthread_join(th, nullptr);
    return g.rc;
}
#else
static int run_guest(uint32_t entry, uint32_t stack_top)
{
    return ppu_run(entry, stack_top);
}
#endif

/* ---------------------------------------------------------------------------
 * Entry point
 * -----------------------------------------------------------------------*/
int main(int argc, char** argv)
{
    if (argc < 2) {
        printf("Bakugan: Defenders of the Core (PS3 Recomp -- region %s)\n",
               DOTC_BUILD_REGION_NAME);
        printf("usage: %s <path/to/EBOOT.elf> [vfs_root]\n", argv[0]);
        return 2;
    }

#ifdef _WIN32
#pragma comment(lib, "winmm.lib")
    timeBeginPeriod(1);
    setvbuf(stdout, NULL, _IONBF, 0);
#endif

    dotc::apply_default_env();

    printf("=== Bakugan: Defenders of the Core -- ps3recomp runner (region: %s) ===\n",
           DOTC_BUILD_REGION_NAME);

    if (auto prepare = port_extension()->prepare) prepare(argv[1]);

    if (!alloc_guest_vm()) {
        fprintf(stderr, "ERROR: could not allocate 4 GB guest address space\n");
        return 1;
    }

    uint32_t entry = ppu_load_elf(argv[1]);
    if (!entry) {
        fprintf(stderr, "ERROR: could not load decrypted PPU ELF: %s\n", argv[1]);
        return 1;
    }

    derive_vfs_root(argv[1], (argc >= 3) ? argv[2] : nullptr);
    printf("[boot] VFS root: %s\n", ppu_vfs_root);

    const std::string sfo_path = dotc::find_param_sfo(ppu_vfs_root);
    if (!sfo_path.empty()) {
        cellGame_init_from_paramsfo(sfo_path.c_str());
        const char* tid = cellGame_get_title_id();
        printf("[boot] Detected TITLE_ID: %s\n", (tid && *tid) ? tid : "(unknown)");

        const char* allow_any = getenv("DOTC_ALLOW_ANY_REGION");
        if (!dotc::title_id_matches_build(tid) && !(allow_any && *allow_any == '1')) {
            fprintf(stderr,
                    "ERROR: Region mismatch! This binary was built for %s (%s), "
                    "but PARAM.SFO reports '%s'.\n"
                    "Rebuild with -DDOTC_REGION=%s (or set DOTC_ALLOW_ANY_REGION=1).\n",
                    DOTC_BUILD_REGION_NAME, DOTC_EXPECTED_TITLE_ID,
                    (tid && *tid) ? tid : "(none)",
                    (tid && strcmp(tid, DOTC_TITLE_ID_US) == 0) ? "US" : "EU");
            return 3;
        }
    } else if (!DOTC_IS_SMOKE_BUILD) {
        printf("[boot] PARAM.SFO not found under '%s' (continuing with default cellGame metadata)\n",
               ppu_vfs_root);
    }

    ppu_recomp_register();
    ps3_load_prx_modules();
    ppu_hle_init();
    ppu_sysprx_register();
    ppu_fs_register();
    lv2_init_syscalls();
    dotc_register_hooks();

    /* Default player hero name when the game invokes cellOskDialog. */
    cellOskDialogSetDefaultResponse("Brawler");

    g_ps3_guest_caller = harness_guest_caller;
    if (auto start = port_extension()->start) start(argv[1]);
    std::atexit(dotc_shutdown_once);

    CreateThread(NULL, 4u * 1024 * 1024, frame_clock, NULL, 0, NULL);

    printf("\n[boot] dispatching entry OPD 0x%08X (stack top 0x%08X)\n\n",
           entry, STACK_TOP);

    g_ppu_main_stack_addr = STACK_TOP - STACK_SIZE;
    g_ppu_main_stack_size = STACK_SIZE;

    int rc = run_guest(entry, STACK_TOP);
    printf("\n[boot] ppu_run returned %d (entry function unwound)\n", rc);

    return g_sys_process_exit_called ? (int)g_sys_process_exit_code : 0;
}

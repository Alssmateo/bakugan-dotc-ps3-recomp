# AGENTS.md — Instrucciones para agentes trabajando en este port

Este repositorio es la base limpia para portear **Bakugan: Defenders of the Core (PS3)** (`BLES01036` PAL / `BLUS30577` NTSC-U) a Windows 10/11 x64 mediante recompilación estática PPU + SPU con [sp00nznet/ps3recomp](https://github.com/sp00nznet/ps3recomp).

## Reglas obligatorias

1. **Nunca subir a Git archivos del juego, claves ni código levantado.**
   - `game/`, `iso/`, `analysis/`, `recomp/recompiled*`, `recomp/spu*`, `third_party/ps3recomp/`, `diagnostics/` y `recomp/build-*` están en `.gitignore` y nunca deben versionarse.
   - Nunca guardar rutas absolutas personales (`C:\Users\...`, `/home/...`) en archivos rastreados por Git.
   - Ejecutar `python tools/test_repository_contract.py` antes de cada commit (incluye `check_public_tree.py` de `ps3recomp`).

2. **Compilador obligatorio en Windows: `clang-cl.exe` (VS 2022 LLVM), nunca `cl.exe`.**
   - El código levantado de `ps3recomp` requiere `__int128`, atómicos GNU y `__attribute__((musttail))`.
   - Usar `scripts/build-windows.ps1` (o `Build-Windows.cmd`) para cargar `vcvars64.bat`, detectar `clang-cl.exe` y compilar con Ninja en **Release**.

3. **No editar archivos generados.**
   - Todo cambio específico del juego (overrides de NID, carga de PRX, parches de dirección, trazas) va en `recomp/stubs.cpp` o en extensiones `-DPORT_EXTENSIONS=...`, nunca en `recomp/recompiled*` ni en `recomp/spu*`.

4. **Respetar el cierre limpio del proceso.**
   - Mantener `cellAudioQuit()` en `dotc_shutdown_once()` dentro de `recomp/main.cpp`.
   - Al probar el ejecutable en Windows, cerrar la ventana normalmente (`Alt+F4` / botón cerrar) y verificar que el proceso terminó antes de recompilar.

5. **Medir antes de parchear.**
   - Capturar evidencia primero (`analysis/<region>/readiness_report.md`, `prx_coverage.txt`, `diagnostics/run.log`, comparación con log de RPCS3) antes de asumir qué NID, SPU o llamada RSX falla.

## Flujo de trabajo recomendado (Windows 10/11 x64)

1. **Setup del entorno y SDK fijado (`sdk-pins.json`):**
   ```powershell
   powershell -ExecutionPolicy Bypass -File scripts/setup-windows.ps1
   ```
2. **Verificar toolchain sin disco (*smoke test*):**
   ```powershell
   .\.venv\Scripts\python.exe tools/verify_smoke.py
   ```
   *(En Windows ejecutarlo desde un Developer PowerShell for VS 2022 o tras cargar `vcvars64.bat`.)*
3. **Preparar el dump legal del usuario (`game/PS3_GAME/`):**
   - Extraer `PS3_GAME/` desde la ISO propia del usuario a `game/PS3_GAME/`.
   - Descifrar `game/PS3_GAME/USRDIR/EBOOT.BIN` → `game/PS3_GAME/USRDIR/EBOOT.elf` usando la copia legal del usuario (p. ej. RPCS3 *Utilities → Decrypt PS3 Binaries*).
   - Verificar con `.\.venv\Scripts\python.exe tools/doctor.py`.
4. **Análisis inicial (sin lift todavía):**
   ```powershell
   powershell -ExecutionPolicy Bypass -File scripts/lift-windows.ps1 -AnalyzeOnly
   ```
   - Leer `analysis/<region>/readiness_report.md`, `triage.txt` y `prx_coverage.txt`.
   - Comprobar cobertura de NIDs, módulos `.sprx` externos en `USRDIR/`, imágenes SPU embebidas y dirección sugerida para `--code-end`.
5. **Lift PPU + SPU:**
   ```powershell
   powershell -ExecutionPolicy Bypass -File scripts/lift-windows.ps1 -Region eu   # o us
   ```
   *(Si el lifter reporta datos promovidos a código, relanzar con `-CodeEnd 0x...`.)*
6. **Compilación Release y primer arranque:**
   ```powershell
   .\Build-Windows.cmd -Region EU   # o US
   .\Run-DotC.cmd -Region EU -TraceModules
   ```
7. **Iteración de bring-up:**
   - Inspeccionar `diagnostics/run.log`: resolver NIDs faltantes en `recomp/stubs.cpp`, cargar cualquier `.sprx` necesario en `ps3_load_prx_modules()`, verificar SPU (`SPU_INTERP_UNLIFTED=1` está activo por defecto en `recomp/port_config.h`) y validar gráficos D3D12/RSX.

## Referencias útiles del repositorio

- `recomp/CMakeLists.txt` — configuración de build por región (`AUTO`, `US`, `EU`, `SMOKE`).
- `recomp/main.cpp` — runner nativo, VM 4 GB, lectura de `PARAM.SFO`, `frame_clock`.
- `recomp/stubs.cpp` — hooks y overrides específicos de *Defenders of the Core*.
- `docs/GUIA_WINDOWS.md` — guía detallada de requisitos y pasos en Windows.
- `docs/HOJA_DE_RUTA_TECNICA.md` — fases de bring-up y lecciones de *Bakugan: Battle Brawlers* (`BLES00758`).

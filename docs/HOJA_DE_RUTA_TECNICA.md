# Hoja de ruta técnica — *Bakugan: Defenders of the Core* (PS3)

Este documento resume qué esperar técnicamente al portear *Bakugan: Defenders of the Core* (`BLUS30577` / `BLES01036`, 2010) y cómo aprovechar lo aprendido del port completado de su juego hermano *Bakugan: Battle Brawlers* (`BLES00758` / `BLUS30356`, 2009), desarrollado también por **Now Production (NOWPRO)**.

---

## 1. Comparativa base: *Battle Brawlers* vs *Defenders of the Core*

| Aspecto | *Battle Brawlers* (2009) | *Defenders of the Core* (2010) |
|---|---|---|
| Estudio / Publisher | Now Production / Activision | Now Production / Activision |
| Seriales PS3 | `BLES00758` (PAL) / `BLUS30356` (NTSC-U) | `BLES01036` (PAL) / `BLUS30577` (NTSC-U) |
| Jugabilidad / Escenas | Tablero + minijuegos + 6 arenas | Exploración/sigilo + combates en tiempo real + pantalla dividida 2P |
| Motor / SDK PS3 | Motor propio Nowpro + Cell SDK (`cellGcmSys`, `cellSpurs`, `cellAudio`, `cellSail`, `cellSaveData`, `sceNpTrophy`) | Evolución directa del mismo stack Nowpro (a confirmar tras `analyze_and_lift.py`) |
| Toolkit base | `ps3recomp` v0.17.0 + parches locales | `ps3recomp` v0.20.0 (ya incorpora mejoras de D3D12, SPU, `cellSaveData`, teclado en `cellPad`, `cellGame_init_from_paramsfo`) |

---

## 2. Fases recomendadas de desarrollo

### Fase A — Validación sin disco (completada en esta base)
- [x] Pin del SDK `ps3recomp` en `sdk-pins.json`.
- [x] Estructura CMake, runner (`recomp/main.cpp`), hooks (`recomp/stubs.cpp`) y guard de región (`BLUS30577` / `BLES01036`).
- [x] Verificación *smoke* end-to-end (`tools/verify_smoke.py`) probando VM de 4 GB, carga ELF64, HLE NIDs, hilos PPU, FIFO GCM y VBlank.

### Fase B — Análisis del binario real (`EBOOT.elf`)
Una vez tengas tu copia legal descifrada en `game/PS3_GAME/USRDIR/EBOOT.elf`:
1. Ejecutar `scripts/lift-windows.ps1 -AnalyzeOnly`.
2. Revisar `analysis/<region>/readiness_report.md` y `prx_coverage.txt`:
   - Confirmar cobertura de NIDs (objetivo > 95 %).
   - Anotar cualquier módulo `.sprx` propio dentro de `PS3_GAME/USRDIR/`.
   - Verificar la frontera `--code-end` entre `.text` y `.lib.stub`/`.rodata` para evitar falsas funciones levantadas.
   - Listar cuántos ELF SPU embebidos trae `EBOOT.elf`.

### Fase C — Primer arranque (*boot* hasta logos / menú principal)
1. Ejecutar el lift completo (`scripts/lift-windows.ps1`) y compilar en Release (`Build-Windows.cmd`).
2. Lanzar con `Run-DotC.cmd -TraceModules`.
3. Iterar sobre `diagnostics/run.log` comparando con un log de referencia de **RPCS3**:
   - **NIDs sin implementar** (`Unimplemented NID 0x...`): añadir *stubs* o puentes HLE en `recomp/stubs.cpp`.
   - **Llamadas indirectas sin resolver** (`unresolved indirect call`): comprobar si faltó una función en `functions.json` (usar `find_functions.py` o ajustar `--code-end`).
   - **Módulos PRX faltantes**: registrar la carga en `ps3_load_prx_modules()` dentro de `recomp/stubs.cpp`.

### Fase D — Vídeo, audio SPU y guardado
Puntos críticos conocidos del stack Nowpro en PS3:
- **SPU / MultiStream audio:** dejamos `SPU_INTERP_UNLIFTED=1` activado por defecto en `recomp/port_config.h` para que cualquier overlay SPU cargado dinámicamente (como los mezcladores/códecs MultiStream) funcione mediante intérprete al principio. Una vez el juego entre en menú/partida, perfilar qué overlays SPU consumen más CPU y levantarlos a C nativo.
- **Vídeos (`cellSail` / FMV):** revisar en el log qué formato de vídeo usa *Defenders of the Core* (MP4/PAMF vía `cellSail` o Bink) y verificar reproducción y sincronización de audio.
- **Guardado (`cellSaveData`):** gracias a `cellGame_init_from_paramsfo`, las rutas de guardado se vinculan automáticamente a `BLUS30577` o `BLES01036`.

### Fase E — Gráficos RSX/D3D12, controles y pulido
- Validar geometría 3D, sombras, HUD y pantalla dividida en D3D12 (usando los diagnósticos nativos de `ps3recomp`: `D3D12_DBG=1`, volcados de shaders y capturas de RenderDoc).
- Configurar controles nativos (mando Xbox/PlayStation vía XInput/SDL y mapeo teclado/ratón para exploración + combate en tiempo real).
- Estabilizar 30 FPS nativos sin pérdida de draws antes de intentar 60 FPS o escalado 1080p/4K.

---

## 3. Reglas de oro del proyecto (heredadas de *Battle Brawlers*)

1. **Nunca subir a Git datos con copyright ni código levantado** (`game/`, `analysis/`, `recomp/recompiled*`, `recomp/spu*`). Ejecuta siempre `python tools/test_repository_contract.py` antes de hacer commit.
2. **Medir antes de adivinar:** conserva logs (`diagnostics/run.log`) y compara secuencias de llamadas con RPCS3 antes de parchear código levantado.
3. **No editar a mano `recomp/recompiled*` ni `recomp/spu*`:** cualquier cambio ahí se perderá al volver a levantar; pon todos los parches y hooks en `recomp/stubs.cpp`.
4. **Cierre limpio obligatorio:** respeta el cierre normal por ventana (`Alt+F4`) para que `dotc_shutdown_once()` ejecute `cellAudioQuit()`.

# Prompt listo para copiar en una sesión local de Antigravity (Windows 10/11)

Cuando abras **Google Antigravity en modo local en tu PC con Windows** (en la carpeta donde clonaste este repositorio, por ejemplo `C:\src\bakugan-dotc-ps3-recomp`), copia y pega el siguiente prompt reemplazando `<RUTA_A_TU_CARPETA_DE_LA_ISO>` por la ruta real de tu ISO en tu PC:

```text
Lee primero AGENTS.md, README.md, docs/GUIA_WINDOWS.md y docs/HOJA_DE_RUTA_TECNICA.md.

Estoy en mi PC con Windows 10/11 (x64) y quiero continuar el port nativo de PS3 a PC de "Bakugan: Defenders of the Core" (edición Europa PAL, BLES01036) usando este repositorio basado en ps3recomp.

Mi ISO legal del juego está en:
<RUTA_A_TU_CARPETA_DE_LA_ISO>

Por favor, ejecuta paso a paso en mi PC (pidiéndome confirmación solo si hace falta instalar algo grande o descifrar con RPCS3):

1. Revisa qué herramientas tengo instaladas (Visual Studio 2022 con C++ y clang-cl, Git, CMake, Ninja, Python 3.10+, 7-Zip, RPCS3) corriendo `scripts/setup-windows.ps1` y `tools/doctor.py`, e instala lo que falte si es posible con winget.
2. Verifica que la cadena de compilación funciona ejecutando la prueba smoke (`tools/verify_smoke.py` dentro del entorno x64 de VS 2022 con `clang-cl`).
3. Extrae `PS3_GAME/` de mi ISO dentro de `game/PS3_GAME/` (sin subir nunca nada de `game/` a Git).
4. Ayúdame a descifrar `game/PS3_GAME/USRDIR/EBOOT.BIN` -> `game/PS3_GAME/USRDIR/EBOOT.elf` usando mi copia (por ejemplo con RPCS3) y valida `PARAM.SFO` y `EBOOT.elf` con `tools/doctor.py`.
5. Ejecuta primero `scripts/lift-windows.ps1 -Region eu -AnalyzeOnly`, lee `analysis/eu/readiness_report.md`, `triage.txt` y `prx_coverage.txt`, y muéstrame un resumen claro (cobertura de NIDs, módulos `.sprx`, imágenes SPU embebidas y si necesitamos `--code-end`).
6. Ejecuta el lift completo (`scripts/lift-windows.ps1 -Region eu`), compila en Release con `Build-Windows.cmd -Region EU`, lanza el primer arranque con `Run-DotC.cmd -Region EU -TraceModules`, y analiza `diagnostics/run.log` para empezar a resolver los primeros NIDs/stubs/PRX en `recomp/stubs.cpp` hasta llegar al menú principal.

Reglas: nunca edites código generado en `recomp/recompiled*` o `recomp/spu*`, nunca hagas commit de archivos del juego ni rutas locales mías, y valida con `python tools/test_repository_contract.py` antes de cualquier commit.
```

# Bakugan: Defenders of the Core — Port nativo PS3 → PC (`ps3recomp`)

Base limpia y reproducible para portear **Bakugan: Defenders of the Core** (PlayStation 3, 2010 — Now Production / Activision) a **Windows 10/11 x64** mediante recompilación estática PPU + SPU con [sp00nznet/ps3recomp](https://github.com/sp00nznet/ps3recomp).

Este proyecto toma como referencia técnica el ecosistema moderno de `ps3recomp` v0.20.0 y las lecciones del port de su juego hermano del mismo estudio, [Bakugan: Battle Brawlers (PS3-recomp)](https://github.com/Mauryln/Bakugan-Battle-Brawlers-PS3-recomp).

> **Aviso legal:** Este repositorio **no incluye archivos del juego**, imágenes de disco, claves de descifrado ni código C/C++ levantado desde el binario original. Debes usar tu propia copia legal del disco de PS3 (**NTSC-U `BLUS30577`** o **PAL `BLES01036`**).

---

## Discos de PS3 soportados

| Región | Serial (`TITLE_ID`) | Versión | Flag CMake |
|---|---|---|---|
| **NTSC-U** (América) | `BLUS30577` | `01.00` | `-DDOTC_REGION=US` |
| **PAL** (Europa / Australia) | `BLES01036` | `01.00` | `-DDOTC_REGION=EU` |
| Automático / desarrollo | Ambos | — | `-DDOTC_REGION=AUTO` |

---

## Estructura del repositorio

```text
bakugan-dotc-ps3-recomp/
├── recomp/                      # Código C++20/C17 del port (runner, CMake, stubs)
│   ├── CMakeLists.txt           # Enlaza ps3recomp_runtime + PPU lift + SPU + HLE NIDs
│   ├── main.cpp                 # Runner nativo (VM 4 GB, PARAM.SFO, D3D12, cierre limpio de audio)
│   ├── stubs.cpp                # Hooks del juego, PRX y trazas opcionales (DOTC_TRACE_MODULES)
│   ├── port_region.h            # Guard de región BLUS30577 / BLES01036 / SMOKE
│   ├── port_config.h            # Valores por defecto seguros (SPU_INTERP_UNLIFTED, PARAM.SFO)
│   └── config.toml              # Documentación de módulos esperados
├── scripts/                     # Scripts PowerShell para Windows 10/11 x64
│   ├── setup-windows.ps1        # Crea .venv, clona ps3recomp fijado e instala dependencias Python
│   ├── lift-windows.ps1         # Analiza EBOOT.elf y genera el lift PPU/SPU
│   ├── build-windows.ps1        # Detecta VS 2022 + clang-cl + Ninja y compila en Release
│   └── run-windows.ps1          # Ejecuta el port guardando logs en diagnostics/run.log
├── tools/                       # Herramientas multiplataforma en Python 3
│   ├── setup_sdk.py             # Descarga y fija third_party/ps3recomp según sdk-pins.json
│   ├── doctor.py                # Verifica herramientas, SDK y archivos del disco
│   ├── sfo.py                   # Lector binario de PARAM.SFO
│   ├── analyze_and_lift.py      # Pipeline completo de análisis + informe + lift PPU/SPU
│   ├── verify_smoke.py          # Compila y ejecuta un ELF sintético de PS3 para validar todo el entorno
│   └── test_repository_contract.py
├── docs/
│   ├── GUIA_WINDOWS.md          # Guía paso a paso para Windows 10/11
│   └── HOJA_DE_RUTA_TECNICA.md  # Plan técnico desde el primer arranque hasta jugable
├── sdk-pins.json                # Revisión exacta verificada de sp00nznet/ps3recomp
├── Build-Windows.cmd            # Atajo directo para compilar en Windows
└── Run-DotC.cmd                 # Atajo directo para ejecutar en Windows
```

---

## Inicio rápido en Windows 10/11 (x64)

1. **Prepara el entorno y descarga el SDK fijado (`ps3recomp`):**
   ```powershell
   powershell -ExecutionPolicy Bypass -File scripts/setup-windows.ps1
   ```
2. **Valida el toolchain sin necesitar todavía el disco** (compila y corre un ELF sintético de PS3):
   ```powershell
   .\.venv\Scripts\python.exe tools/verify_smoke.py
   ```
3. **Cuando tengas tu copia legal del disco de PS3 (`BLUS30577` o `BLES01036`):**
   - Coloca `PS3_GAME/` en `game/PS3_GAME/`.
   - Descifra `PS3_GAME/USRDIR/EBOOT.BIN` a `game/PS3_GAME/USRDIR/EBOOT.elf` (ver [docs/GUIA_WINDOWS.md](docs/GUIA_WINDOWS.md)).
4. **Analiza y levanta el código PPU + SPU:**
   ```powershell
   powershell -ExecutionPolicy Bypass -File scripts/lift-windows.ps1
   ```
   Esto genera el informe `analysis/<region>/readiness_report.md` y el código C/C++ en `recomp/recompiled-<region>/` y `recomp/spu-<region>/`.
5. **Compila y ejecuta en Release:**
   ```powershell
   .\Build-Windows.cmd -Region US   # o -Region EU
   .\Run-DotC.cmd -Region US -TraceModules
   ```

Consulta la guía detallada en [docs/GUIA_WINDOWS.md](docs/GUIA_WINDOWS.md) y la hoja de ruta técnica en [docs/HOJA_DE_RUTA_TECNICA.md](docs/HOJA_DE_RUTA_TECNICA.md).

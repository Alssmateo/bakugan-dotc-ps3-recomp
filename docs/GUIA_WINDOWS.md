# Guía de instalación, lift y compilación en Windows 10/11 (x64)

Esta guía explica paso a paso cómo preparar tu PC con Windows para trabajar en el port nativo de **Bakugan: Defenders of the Core (PS3)** usando `ps3recomp`.

---

## 1. Requisitos previos en Windows

Instala estas herramientas antes de empezar:

1. **Visual Studio 2022** (Community o *Build Tools for Visual Studio 2022*) marcando estos componentes en Visual Studio Installer:
   - **Desarrollo para el escritorio con C++** (incluye el SDK de Windows 10/11 para Direct3D 12, DXGI, WASAPI y `link.exe`).
   - **Compilador C++ Clang para Windows** (`Microsoft.VisualStudio.Component.VC.Llvm.Clang`, que instala `clang-cl.exe`).
   - *Importante:* el compilador tradicional `cl.exe` **no** sirve para `ps3recomp` porque el código levantado usa `__int128`, atómicos GNU y `__attribute__((musttail))`.
2. **Git para Windows**, **CMake >= 3.20**, **Ninja** y **Python 3.10+**.
   - Si usas `winget`, puedes instalarlos en una sola pasada:
     ```powershell
     winget install Git.Git Kitware.CMake Ninja-build.Ninja Python.Python.3.12
     ```
3. **Ruta corta:** copia o clona este proyecto en una ruta corta como `C:\src\bakugan-dotc-ps3-recomp` para evitar límites de longitud de ruta en Windows (`MAX_PATH`).

---

## 2. Configurar el SDK `ps3recomp` y comprobar el entorno

Abre **PowerShell** en la raíz del proyecto y ejecuta:

```powershell
powershell -ExecutionPolicy Bypass -File scripts/setup-windows.ps1
```

Este script hace cuatro cosas automáticamente:
1. Crea un entorno virtual en `.venv/`.
2. Clona `sp00nznet/ps3recomp` en `third_party/ps3recomp/` en la revisión exacta fijada en `sdk-pins.json`.
3. Instala las dependencias Python (`pycryptodome`, `capstone`, `construct`, `tabulate`, `tqdm`).
4. Ejecuta `tools/doctor.py` para indicarte si falta alguna herramienta.

### Probar todo antes de tener el disco (*smoke test*)

Puedes verificar hoy mismo que `clang-cl`, Ninja, CMake, `ps3recomp_runtime` y nuestro `recomp/main.cpp` compilan y arrancan correctamente sin tener el disco todavía:

```powershell
.\.venv\Scripts\python.exe tools/verify_smoke.py
```

Si todo está bien, verás los 11 hitos `[smoke]` completados y `PASSED!`.

---

## 3. Preparar tu copia legal del disco de PS3

Necesitas una copia legal de tu propio disco de **Bakugan: Defenders of the Core (PS3)**:
- **NTSC-U (América):** `BLUS30577`
- **PAL (Europa / Australia):** `BLES01036`

### Estructura esperada

Copia la carpeta `PS3_GAME/` extraída de tu disco dentro de `game/`:

```text
game/
└── PS3_GAME/
    ├── PARAM.SFO
    ├── TROPDIR/
    └── USRDIR/
        ├── EBOOT.BIN       # Ejecutable cifrado original del disco
        ├── EBOOT.elf       # Ejecutable descifrado (paso siguiente)
        └── ...             # Archivos de datos del juego
```

### Descifrar `EBOOT.BIN` → `EBOOT.elf`

Los ejecutables comerciales de PS3 están en formato SELF cifrado (`SCE\0`). Para obtener el `EBOOT.elf` descifrado con tu propia copia:
- En **RPCS3**: usa **Utilities → Decrypt PS3 Binaries** y selecciona `game\PS3_GAME\USRDIR\EBOOT.BIN` (o activa *Dump Executable* en ajustes de depuración al arrancar tu copia en RPCS3).
- Guarda el archivo resultante como `game\PS3_GAME\USRDIR\EBOOT.elf`.

Verifica que el proyecto lo reconoce ejecutando:

```powershell
.\.venv\Scripts\python.exe tools/doctor.py
```

---

## 4. Analizar y levantar (*lift*) el ejecutable

Ejecuta:

```powershell
powershell -ExecutionPolicy Bypass -File scripts/lift-windows.ps1
```

Qué genera automáticamente:
- `analysis/<region>/readiness_report.md`: resumen con tu `TITLE_ID`, SHA-256 del `EBOOT.elf`, número de funciones OPD, importaciones de firmware, cobertura HLE, dirección candidata para `--code-end` e imágenes SPU embebidas.
- `analysis/<region>/prx_coverage.txt`: lista de librerías PS3 y si algún NID no está resuelto todavía.
- `recomp/recompiled-<region>/`: código C++ levantado en 16 unidades de compilación (`ppu_recomp_000.cpp` .. `ppu_recomp_015.cpp`), `ppu_recomp.h` y `ppu_hle_nids.cpp`.
- `recomp/spu-<region>/`: programas SPU embebidos levantados y `spu_workloads.c` (si los hay).

> **Consejo:** Si quieres primero solo ver el informe sin esperar el *lift* completo, corre:
> ```powershell
> powershell -ExecutionPolicy Bypass -File scripts/lift-windows.ps1 -AnalyzeOnly
> ```
> Si el *lifter* avisa de que alguna zona de `.rodata` fue interpretada como código, vuelve a ejecutarlo pasando `-CodeEnd 0x...` con el valor sugerido en `readiness_report.md`.

---

## 5. Compilar en Release (`/O2`)

```powershell
.\Build-Windows.cmd -Region US
```
*(Cambia `-Region US` por `-Region EU` si tu disco es `BLES01036`, o `-Region AUTO` si levantaste en `recomp/recompiled/`).*

- La primera compilación compila todo `ps3recomp_runtime` y las 16 unidades levantadas de PPU (puede tardar varios minutos).
- Las compilaciones incrementales posteriores tras editar `main.cpp` o `stubs.cpp` tardan pocos segundos con Ninja.

---

## 6. Ejecutar y capturar logs de depuración

```powershell
.\Run-DotC.cmd -Region US -TraceModules
```

- La salida completa se guarda en `diagnostics/run.log`.
- **Cierre correcto:** cierra siempre el juego con la X de la ventana o `Alt+F4` (no con Administrador de tareas salvo bloqueo real) para que `cellAudioQuit()` libere el audio y no bloquee la siguiente recompilación.
- Cuando tengas tu primer `analysis/<region>/readiness_report.md` y tu primer `diagnostics/run.log`, compártelos conmigo para ir resolviendo juntos los *stubs* de NID, módulos PRX, SPU y gráficos RSX/D3D12 en `recomp/stubs.cpp`.

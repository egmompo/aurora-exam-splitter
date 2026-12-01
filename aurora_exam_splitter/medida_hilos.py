"""Diagnostic: how fast is OCR per page with different onnxruntime thread
settings? Not part of the app's normal use.

Why: detection ran ~2x slower on a Windows i7-12700 (8 fast P-cores + 4
slow E-cores, CPU at ~95%) than on a MacBook Air M4. The app never sets
onnxruntime's thread count or spinning (rapidocr's defaults). Suspected:
on a hybrid CPU each operation waits for its piece on an E-core, and idle
threads spin (busy-wait), which Task Manager counts as CPU use. Result
(2026-11-17): spinning was it -- the app now turns it off
(boundary_detector.SPINNING); this stays to re-measure.

What it does: OCRs the same pages exactly as the app's detection does
(top 30% at 200 dpi, red/blue swapped), once per setting (default
threads and each count in --hilos, spinning on and off), and reports
ms/page for each. Pages are rendered once, so only OCR is timed.

Two ways to run it:
  - packaged app (no Python needed): `AuroraExamSplitter --medir-hilos
    <pdf> [--salida <txt>]` -- launcher.py hands over before starting
    anything; on Windows run it from a command prompt in the unzipped
    folder;
  - from source: `python -m aurora_exam_splitter.medida_hilos <pdf>`.

Windows power throttling: the app opts out of it (launcher.py) and so
does this, unless --con-limitacion (like the test suite, which doesn't go
through the launcher). It's per process: one run each way.
"""

from __future__ import annotations

import argparse
import os
import platform
import statistics
import sys
import time
import traceback
from pathlib import Path

from .core.boundary_detector import build_ocr_engine, candidate_boundary_pages
from .core.pdf_source import PdfSource
from .version import app_version


class _Salida:
    """Prints (when there's a console: a windowed Windows build has none)
    and appends to the results file, flushing every line: a crash still
    leaves everything measured until then."""

    def __init__(self, ruta: Path | None):
        self._fichero = open(ruta, "a", encoding="utf-8") if ruta else None  # noqa: SIM115

    def __call__(self, texto: str = "") -> None:
        if sys.stdout is not None:
            print(texto, flush=True)
        if self._fichero is not None:
            self._fichero.write(texto + "\n")
            self._fichero.flush()


def _imagenes(pdf_path: Path, paginas: int):
    with PdfSource(str(pdf_path)) as pdf:
        # raw RGB on purpose (red/blue swapped), as the app's detection
        return [pdf.header_pixels(p, height_fraction=0.30, dpi=200)
                for p in candidate_boundary_pages(pdf.page_count)[:paginas]]


def _medir(motor, paginas) -> list[float]:
    motor(paginas[0])  # warm-up
    tiempos = []
    for img in paginas:
        t0 = time.perf_counter()
        motor(img)
        tiempos.append((time.perf_counter() - t0) * 1000)
    return tiempos


def _argumentos(argv: list[str], pdf_por_defecto: Path | None):
    ap = argparse.ArgumentParser(prog="medir-hilos", description="Mide el OCR con distintos ajustes de hilos.")
    ap.add_argument("pdf", type=Path, nargs="?" if pdf_por_defecto else None, default=pdf_por_defecto)
    ap.add_argument("--salida", type=Path, help="fichero de resultados (se añade al final)")
    ap.add_argument("--paginas", type=int, default=20)
    ap.add_argument("--hilos", default="1,2,4,6,8,12")
    ap.add_argument("--con-limitacion", action="store_true", help="don't opt out of Windows power throttling")
    return ap.parse_args(argv)


def main(argv: list[str], pdf_por_defecto: Path | None = None) -> int:
    args = _argumentos(argv, pdf_por_defecto)
    escribir = _Salida(args.salida)
    try:
        _ejecutar(args, escribir)
        return 0
    except Exception:  # noqa: BLE001 - written to the results file: there may be no console
        escribir("ERROR:\n" + traceback.format_exc())
        return 1


def _ejecutar(args, escribir) -> None:
    import onnxruntime

    if not args.con_limitacion:
        from . import launcher

        launcher._disable_windows_power_throttling()
        launcher._raise_windows_process_priority()

    escribir("=" * 60)
    escribir(f"Aurora {app_version()} | {platform.platform()} | {platform.processor() or platform.machine()} | "
             f"{os.cpu_count()} CPUs lógicas | onnxruntime {onnxruntime.__version__}")
    escribir(f"PDF: {args.pdf.name} | {args.paginas} páginas"
             f" | limitación de energía: {'sí (como los tests)' if args.con_limitacion else 'no (como la app)'}")

    paginas = _imagenes(args.pdf, args.paginas)
    ajustes = [(-1, True), (-1, False)]
    for h in (int(x) for x in args.hilos.split(",") if x.strip()):
        if h <= (os.cpu_count() or h):
            ajustes += [(h, True), (h, False)]

    escribir(f"\n{'hilos':>8} {'giro':>6} {'mediana ms':>11} {'media ms':>9} {'total s':>8}")
    resultados = []
    for hilos, girar in ajustes:
        motor = build_ocr_engine(spinning=girar, intra_op_threads=hilos)
        tiempos = _medir(motor, paginas)
        del motor
        mediana = statistics.median(tiempos)
        resultados.append((mediana, hilos, girar))
        nombre = "defecto" if hilos == -1 else str(hilos)
        escribir(f"{nombre:>8} {'sí' if girar else 'no':>6} {mediana:>11.0f} {statistics.mean(tiempos):>9.0f} "
                 f"{sum(tiempos) / 1000:>8.1f}")

    mejor = min(resultados)
    defecto = next(m for m, h, g in resultados if h == -1 and g)
    escribir(f"\nMejor: {'defecto' if mejor[1] == -1 else mejor[1]} hilos, giro {'sí' if mejor[2] else 'no'}: "
             f"{mejor[0]:.0f} ms/página frente a {defecto:.0f} con los valores por defecto "
             f"({defecto / mejor[0]:.2f}x).\n")

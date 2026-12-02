"""Entry point: picks a free local port, starts the Flask app in a thread,
opens the user's default browser, and runs the idle-timeout watchdog.
"""

import os
import socket
import sys
import threading
import time
import traceback
import webbrowser

from werkzeug.serving import make_server

from .web.app import create_app
from .web.state import limpiar_directorios_huerfanos

IDLE_TIMEOUT_SECONDS = 90 * 60  # an hour and a half (30 minutes, then an hour, were too short)
WATCHDOG_INTERVAL_SECONDS = 30


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _disable_windows_power_throttling() -> None:
    """Opts this process out of Windows' power throttling. Measured on a
    real machine: OCR detection (sustained multi-threaded CPU inference,
    exactly what the "Balanced" power plan throttles hardest) ran ~10x
    slower on Windows than on macOS for the same PDF -- switching that one
    machine's power plan to "High performance" by hand closed nearly all of
    the gap, confirming throttling (not OCR/onnxruntime itself) as the
    cause. This uses the documented SetProcessInformation /
    PROCESS_POWER_THROTTLING_STATE API, which is Microsoft's own recommended
    mechanism for latency-sensitive foreground apps -- so users don't have
    to know to change their power plan just to use this app. No-op on
    non-Windows platforms; best-effort and silently ignored on any failure,
    since this is a performance nicety, never something that should block
    startup.
    """
    if sys.platform != "win32":
        return
    try:
        import ctypes
        from ctypes import wintypes

        class PROCESS_POWER_THROTTLING_STATE(ctypes.Structure):
            _fields_ = [
                ("Version", wintypes.ULONG),
                ("ControlMask", wintypes.ULONG),
                ("StateMask", wintypes.ULONG),
            ]

        PROCESS_POWER_THROTTLING_CURRENT_VERSION = 1
        PROCESS_POWER_THROTTLING_EXECUTION_SPEED = 0x1
        PROCESS_POWER_THROTTLING = 4  # PROCESS_INFORMATION_CLASS enum value

        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.GetCurrentProcess.restype = wintypes.HANDLE
        kernel32.SetProcessInformation.argtypes = [
            wintypes.HANDLE,
            ctypes.c_int,
            ctypes.c_void_p,
            ctypes.c_ulong,
        ]
        kernel32.SetProcessInformation.restype = wintypes.BOOL

        state = PROCESS_POWER_THROTTLING_STATE(
            Version=PROCESS_POWER_THROTTLING_CURRENT_VERSION,
            ControlMask=PROCESS_POWER_THROTTLING_EXECUTION_SPEED,
            StateMask=0,  # 0 = exempt from execution-speed throttling
        )
        kernel32.SetProcessInformation(
            kernel32.GetCurrentProcess(),
            PROCESS_POWER_THROTTLING,
            ctypes.byref(state),
            ctypes.sizeof(state),
        )
    except Exception:  # noqa: BLE001 - performance nicety, must never block startup
        pass


def _raise_windows_process_priority() -> None:
    """Raises this process to HIGH_PRIORITY_CLASS on Windows, so OCR's
    sustained CPU-bound inference gets scheduled ahead of normal-priority
    background processes competing for the same cores. Deliberately
    HIGH_PRIORITY_CLASS, not REALTIME_PRIORITY_CLASS -- the latter can
    starve the OS itself and cause system-wide instability, which is not
    an acceptable tradeoff for a small speed gain. Complements (doesn't
    replace) _disable_windows_power_throttling() above: that one is about
    clock speed, this one is about scheduling priority. No-op on
    non-Windows platforms; best-effort and silently ignored on any
    failure, for the same reason as above.
    """
    if sys.platform != "win32":
        return
    try:
        import ctypes

        HIGH_PRIORITY_CLASS = 0x00000080

        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.SetPriorityClass(kernel32.GetCurrentProcess(), HIGH_PRIORITY_CLASS)
    except Exception:  # noqa: BLE001 - performance nicety, must never block startup
        pass


def _run_watchdog(server, state) -> None:
    while not state.shutdown_requested:
        time.sleep(WATCHDOG_INTERVAL_SECONDS)
        if time.time() - state.last_activity > IDLE_TIMEOUT_SECONDS:
            state.shutdown_requested = True
            server.shutdown()
            return


def run() -> None:
    # Diagnostic mode (medida_hilos.py): measures OCR thread settings on a
    # machine with only the packaged app, then exits -- no server, no browser.
    if "--medir-hilos" in sys.argv:
        from .medida_hilos import main

        _exit_now(main([a for a in sys.argv[1:] if a != "--medir-hilos"]))

    _disable_windows_power_throttling()
    _raise_windows_process_priority()

    app, state = create_app()
    # AURORA_PORT / AURORA_NO_BROWSER exist only for build.yml's smoke test
    # of the frozen executable (needs a known port, and no browser on a CI
    # runner). Unset in normal use: random free port, browser opens.
    port = int(os.environ.get("AURORA_PORT") or 0) or _free_port()
    server = make_server("127.0.0.1", port, app)
    app.config["SERVER"] = server

    threading.Thread(target=_run_watchdog, args=(server, state), daemon=True).start()

    # Sweeps leftover temp directories from previous runs that never got
    # cleaned up (crash, force-kill, power loss -- see
    # limpiar_directorios_huerfanos' docstring for the heuristic/tradeoff).
    # Backstops state.cleanup() below, which only runs on a graceful exit.
    threading.Thread(target=limpiar_directorios_huerfanos, args=(state.work_dir,), daemon=True).start()

    # Warm up the OCR engine (loads 3 ONNX models, noticeably slow) now,
    # in the background, so it's likely already done by the time the user
    # finishes dragging in files and clicking "subir y detectar" -- instead
    # of that cost appearing as a blocking wait right when they ask to split.
    threading.Thread(target=state.get_ocr_engine, daemon=True).start()

    url = f"http://127.0.0.1:{port}/"
    if not os.environ.get("AURORA_NO_BROWSER"):
        threading.Timer(0.5, webbrowser.open, args=(url,)).start()

    print(f"Separador de Exámenes escuchando en {url}")
    exit_code = 0
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    except Exception:  # noqa: BLE001 - reported + nonzero exit; cleanup must still run
        traceback.print_exc()
        exit_code = 1
    finally:
        # Removes the per-run temp dir (uploads, exported folders, zip --
        # all of it, including real student data) rather than relying
        # solely on the OS to eventually clean it up. Runs on both shutdown
        # paths: the Salir button and the idle-timeout watchdog, since both
        # cause serve_forever() to return.
        state.cleanup()
        _exit_now(exit_code)


def _exit_now(code: int) -> None:
    """Ends the process immediately, skipping interpreter teardown.

    Quitting while an OCR job (or the startup OCR warmup) is still running
    in a daemon thread made a normal interpreter exit abort natively
    ("terminate called without an active exception", exit 134 -- on macOS a
    "quit unexpectedly" report), reproduced with onnxruntime 1.31: its
    native threads get torn down mid-inference. Everything that matters
    has already run by the time this is called (state.cleanup() above), so
    there's nothing left for a graceful teardown to do -- os._exit skips it
    entirely instead of crashing in it.
    """
    # A windowed build (Windows, console=False) has no stdout/stderr: they're
    # None there, and flushing them raised instead of exiting.
    for flujo in (sys.stdout, sys.stderr):
        if flujo is not None:
            flujo.flush()
    os._exit(code)


if __name__ == "__main__":
    run()

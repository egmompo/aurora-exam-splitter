"""What the app does, without Flask: one function per user action, on the
session's state (web/state.py's AppState), returning plain data (dicts,
image bytes, file paths) or raising `Rechazo` with the message the user
sees. The routes (web/rutas/) only translate HTTP to these calls and back,
so another front end -- a desktop window, the browser itself -- can call
them directly. Nothing in this package imports Flask
(tests/test_aplicacion.py checks it).
"""

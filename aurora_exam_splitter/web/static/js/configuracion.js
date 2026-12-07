// The settings (review mode, cleaning options, download options, the
// cleaning cards' order, which help folds were opened): the factory ones,
// static/configuracion-de-fabrica.json, at every launch of the app and
// after «Restablecer la configuración»; the user's changes last until
// then. They're kept in the browser (localStorage, "aurora-..." keys) so
// a reload (F5) keeps them; the browser keeps them per address, and the
// address is a new port at every launch -- but the same port can come
// back by chance, so each launch's id (/api/configuracion) tells this
// run's settings from another's. The name zone and header height
// ("aurora." keys) belong to the exam: dropped at launch too, kept by the
// reset (they go with «Quitar los archivos cargados»).

import { estado, llamarApi } from "./estado.js";

const CLAVE_LANZAMIENTO = "aurora-lanzamiento";

function quitarClaves(prefijos) {
  try {
    Object.keys(localStorage)
      .filter((clave) => clave !== CLAVE_LANZAMIENTO && prefijos.some((p) => clave.startsWith(p)))
      .forEach((clave) => localStorage.removeItem(clave));
  } catch {
    // Storage unavailable: nothing kept anyway.
  }
}

// At start-up, before anything reads a setting.
export async function cargarConfiguracion() {
  let respuesta;
  try {
    respuesta = await llamarApi("/api/configuracion");
  } catch {
    return; // estado.js's own copy of the factory settings, and whatever is kept
  }
  estado.fabrica = { ...estado.fabrica, ...respuesta.fabrica };
  try {
    if (localStorage.getItem(CLAVE_LANZAMIENTO) === respuesta.lanzamiento) return; // a reload: keep this run's
    quitarClaves(["aurora-", "aurora."]);
    localStorage.setItem(CLAVE_LANZAMIENTO, respuesta.lanzamiento);
  } catch {
    // Storage unavailable: nothing kept, every setting at its factory value.
  }
}

// «Restablecer la configuración»: the settings back to the factory ones
// (the caller shows them again); files and the name zone untouched.
export function restablecerConfiguracion() {
  quitarClaves(["aurora-"]);
}

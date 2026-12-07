// What the browser keeps, in one place: the only module that touches
// localStorage. Its keys are listed once (CLAVES), and reading or writing
// never throws -- storage can be unavailable (private mode, blocked site
// data): then nothing is kept and everything starts from the factory.
//
// The settings (review mode, cleaning options, download options, the
// cleaning cards' order): the factory ones, static/configuracion-de-fabrica.json
// (estado.fabrica, read here at start-up), at every launch of the app and
// after «Restablecer la configuración»; the user's changes last until
// then, a reload (F5) included. The browser keeps them per address, and
// the address is a new port at every launch -- but the same port can come
// back by chance, so each launch's id (/api/configuracion) tells this
// run's settings from another's. The folds left open («Más opciones», the
// help's) only show more or less: not settings, but dropped at launch
// too. The name zone and header height ("aurora." keys) belong to the
// exam: dropped at launch, kept by the reset (they go with «Quitar los
// archivos cargados»).

import { estado, llamarApi } from "./estado.js";

export const CLAVES = {
  // settings
  modoRevision: "aurora-modo-revision",
  opcionesPaginas: "aurora-opciones-paginas",
  opcionesDescarga: "aurora-opciones-descarga",
  ordenCaras: "aurora-orden-caras",
  // folds
  masOpciones: "aurora-mas-opciones",
  comoFunciona: "aurora-como-funciona",
  // the exam's
  zonaNombre: "aurora.zonaNombrePagina",
  zonaAntigua: "aurora.zonaNombre", // until 2026-11: fractions of a fixed 25% header crop
  altoCabecera: "aurora.altoCabecera",
};

const CLAVE_LANZAMIENTO = "aurora-lanzamiento";

// What «Restablecer la configuración» puts back.
const CLAVES_AJUSTES = [CLAVES.modoRevision, CLAVES.opcionesPaginas, CLAVES.opcionesDescarga, CLAVES.ordenCaras];

// A kept value, or null (nothing kept, or storage unavailable).
export function leer(clave) {
  try {
    return localStorage.getItem(clave);
  } catch {
    return null;
  }
}

// A kept object, or {} (nothing kept, unreadable, or storage unavailable).
export function leerObjeto(clave) {
  try {
    return JSON.parse(localStorage.getItem(clave) || "{}") || {};
  } catch {
    return {};
  }
}

// Keeps a value (a string; an object as JSON), or forgets it (null).
// Storage unavailable: not kept -- it still applies for as long as the page stays open.
export function guardar(clave, valor) {
  try {
    if (valor === null || valor === undefined) localStorage.removeItem(clave);
    else localStorage.setItem(clave, typeof valor === "string" ? valor : JSON.stringify(valor));
  } catch {
    // not kept
  }
}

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
    return; // no server: nothing else will work either
  }
  estado.fabrica = respuesta.fabrica;
  if (leer(CLAVE_LANZAMIENTO) === respuesta.lanzamiento) return; // a reload: keep this run's
  quitarClaves(["aurora-", "aurora."]);
  guardar(CLAVE_LANZAMIENTO, respuesta.lanzamiento);
}

// «Restablecer la configuración»: the settings back to the factory ones
// (the caller shows them again); files, folds and the name zone untouched.
export function restablecerConfiguracion() {
  CLAVES_AJUSTES.forEach((clave) => guardar(clave, null));
}

// Whether any setting differs from the factory one now (the reset link is
// greyed out otherwise): the upload screen's as shown, the cleaning sort,
// and the download options as kept.
export function configuracionCambiada() {
  const { fabrica } = estado;
  const descarga = leerObjeto(CLAVES.opcionesDescarga);
  const distinta = (valor, deFabrica) => valor !== undefined && valor !== deFabrica;
  return (
    estado.modoRevision !== fabrica.modo_revision ||
    document.getElementById("check-quitar-enunciado").checked !== fabrica.limpiar_enunciado ||
    document.getElementById("check-quitar-hojas").checked !== fabrica.quitar_caras_en_blanco ||
    document.getElementById("orden-caras").value !== fabrica.orden_caras ||
    distinta(descarga.porModelo, fabrica.separar_por_modelo) ||
    distinta(descarga.porGrupo, fabrica.separar_por_grupo) ||
    distinta(descarga.unZip, fabrica.un_solo_zip)
  );
}

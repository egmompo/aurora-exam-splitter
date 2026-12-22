// Shared state, the JSON API helper and small utilities.

// Whether names were read: no Moodle table means the exams are only split
// (and numbered), with no assign screen (plan.salida, AppState.salida).
export function conNombres() {
  return estado.plan?.salida !== "numerados";
}

// Whether the models step shows: two exam models or more, from the
// originals or the covers' words (GET /api/modelos, modelos.js).
export function hayModelos() {
  return (estado.modelos?.modelos || []).length >= 2;
}

// A Mac (or iPad): its own key names, ⌘ instead of Ctrl.
export const ES_MAC = /Mac|iPhone|iPad/.test(navigator.platform || navigator.userAgent);

export const EXTENSIONES_HOJA_CALCULO = [".ods", ".xlsx", ".xls", ".csv"];

// The words that tell the exam's models apart (core/model_words.py):
// optional, none by default ("Modelo/Tipo/Versión/Variante + letter or
// number" is read on its own), and the suggestions offered under the
// input. Matching ignores case and accents.
export const PALABRAS_SUGERIDAS = ["FINAL", "PARCIAL", "ORDINARIA", "EXTRAORDINARIA"];

export const estado = {
  // Moodle's two tables, both optional: "moodle" the assignment's,
  // "grupos" the course's (names and groups).
  archivos: { moodle: null, grupos: null },
  // The course table's group count, from its check (the upload screen
  // says whether there'll be a folder per group).
  gruposEnCurso: 0,
  // The scanned exam PDFs, in the order they're joined: [{archivo,
  // resumen, paginas}] checked on drop.
  escaneos: [],
  // The exam's original PDFs (one per model) and other printed sheets
  // (formulas...), both optional: [{archivo, resumen}] checked on drop;
  // kept on "Volver a la pantalla principal", like the model words.
  originales: [],
  extras: [],
  palabrasModelo: [],
  // Clickable suggestions under the words' input; a known word removed
  // from the list goes back to the end of this one.
  sugerencias: [...PALABRAS_SUGERIDAS],
  paginasCandidatas: [],
  plan: null,
  // The models step's data for the current splits: {modelos, examenes}
  // (GET /api/modelos), loaded when leaving the splits screen.
  modelos: null,
  generacion: 0,
  // Leaving blank pages out (an upload option): adds the blank-pages step;
  // its review as the server last sent it.
  quitarPaginas: false,
  enunciadoAparte: false, // ...as «Enunciado aparte»: no list, every answer sheet to «Respuestas»
  separarProblemas: false, // splitting by problem asked for on the analysed upload: the problems step
  problemas: null, // GET /api/problemas: the problems step's data
  problemasDefinidos: null, // the problems editor's {nombres, archivos} on upload (null: Aurora finds the numbers)
  paginasBlanco: null,
  // The upload screen's "Modo de revisión" (a slider): "completa" |
  // "moderada" (each screen shows only what's flagged, amber or red) |
  // "minima" (the old YOLO: screens with nothing flagged skipped, the
  // cleaning proposal applied unseen) | "ninguna" (no review screen at
  // all, straight to confirm) -- solo-dudoso.js, main.js.
  modoRevision: "moderada",
  // The factory settings (static/configuracion-de-fabrica.json, the only
  // copy), read at start-up by configuracion.js: what each setting is
  // until the user changes it, at every launch and after «Restablecer la
  // configuración».
  fabrica: {},

  // The files and options of the last analysis (subir.js firmaEntrada):
  // the same again on the upload screen offers «Seguir con la revisión».
  firmaAnalizada: null,
  // What "Salir"/"Volver a la pantalla principal" would throw away (see trabajoEnRiesgo).
  zipGenerado: false,
  hayCasosEspeciales: false,
  descargado: { principales: [], especiales: false }, // one flag per main ZIP
  zips: [], // the main ZIPs generated: [{nombre, num_pdf}]
  // How the download is arranged (descarga.js): {orden, sin_usar, corte}
  // as the server last made it valid, or null for the default; it lasts for
  // the run (kept for the next group). Its preview as the server laid it out
  // (POST /api/vista-descarga), and the level being dragged.
  estructura: null,
  vistaDescarga: null,
  nivelArrastrado: null,
  // Name zone on the assign screen ("x0,y0,x1,y1" as fractions of the
  // page, or null = show the full header). Kept in the browser while the
  // app runs (configuracion.js) -- see leerZonaGuardada().
  zonaNombre: null,
  // How much of the page's top the assign screen's cards show at least
  // (page fraction; the user's «Cabecera: Más / Menos», kept while the app runs).
  altoCabeceraPedido: 0.25,
  zonaSugerida: false, // the zone is the one learned from the names read, not the user's
  dibujandoZona: false,
  modoTarjeta: new Map(), // page -> "zoom" | "completa", when the user overrode the default
  zonasVacias: new Set(), // exam start pages with nothing written in the zone
  extensionesTinta: {}, // page -> [x0, x1] ink extent of its header (shared side trim)
  // Splits screen's second opinion: page -> "portada" | "dudosa" | "no" by
  // its look (core/cover_look.py).
  aspectoPortada: {},
  paginasGiradas: [], // 0-indexed pages found scanned upside down and turned
  hojasIntercambiadas: [], // sheets scanned back first, swapped: each pair's first page (0-indexed)
  iniciosEscaneos: [], // each scanned PDF: [{nombre, pagina}] where it starts in the joined stack
  numPaginas: 0, // the (joined) stack's page count
  // The assign screen: which page each card shows when the user stepped
  // away from its default (exam start page -> page shown).
  paginaVista: new Map(),
  tamanoPagina: null, // [width, height] in PDF points
};

export async function llamarApi(ruta, opciones) {
  const respuesta = await fetch(ruta, opciones);
  // Every route answers JSON; anything else (a crash's error page) gets the
  // app's own message, not the parser's.
  const datos = await respuesta.json().catch(() => ({ ok: false }));
  if (!respuesta.ok || datos.ok === false) {
    const error = new Error(datos.error || "Ha ocurrido un error inesperado.");
    error.campo = datos.campo;
    throw error;
  }
  return datos;
}

// "1 examen" / "3 exámenes" -- the plural gains an accent, so it can't be
// built by appending "es".
export function contarExamenes(n) {
  return `${n} ${n === 1 ? "examen" : "exámenes"}`;
}

// Lowercase, without accents: "García" matches "garcia" and vice versa
// (the student searches).
export function normalizar(texto) {
  return texto.normalize("NFD").replace(/\p{Diacritic}/gu, "").toLocaleLowerCase("es");
}

// A page of the (joined) scanned stack as the user can find it outside the
// app: "página 52 de examenes102.pdf" -- counted within its own file
// (with several PDFs the stack's page number
// was useless). `estado.iniciosEscaneos`: each file and where it starts.
export function referenciaPagina(p) {
  const escaneos = estado.iniciosEscaneos;
  // One PDF: its name on every card was noise (and wrapped some cards).
  if (escaneos.length <= 1) return `página ${p + 1}`;
  let suyo = escaneos[0];
  for (const e of escaneos) if (e.pagina <= p) suyo = e;
  return `página ${p - suyo.pagina + 1} de ${suyo.nombre}`;
}

export function mayusculaInicial(texto) {
  return texto.charAt(0).toLocaleUpperCase("es") + texto.slice(1);
}

// Keeps a container's cards in step with `claves` without recreating the
// ones that stay (with 400 exams every click
// rebuilt every card and image, seconds per click): new keys are
// `crear(clave)`d, gone ones removed, every remaining one passed to
// `actualizar(el, clave)`, in the list's order. A new analysis
// (`estado.generacion`) starts the container afresh: its images changed.
export function reconciliar(contenedor, claves, crear, actualizar) {
  const generacion = String(estado.generacion);
  if (contenedor.dataset.generacion !== generacion) {
    contenedor.replaceChildren();
    contenedor.dataset.generacion = generacion;
  }
  const actuales = new Map([...contenedor.children].map((el) => [el.dataset.clave, el]));
  let anterior = null;
  for (const clave of claves) {
    const k = String(clave);
    let el = actuales.get(k);
    if (el) actuales.delete(k);
    else {
      el = crear(clave);
      el.dataset.clave = k;
    }
    actualizar(el, clave);
    const siguiente = anterior ? anterior.nextSibling : contenedor.firstChild;
    if (siguiente !== el) contenedor.insertBefore(el, siguiente);
    anterior = el;
  }
  actuales.forEach((el) => el.remove());
}

// A card's classes, keeping the passing ones (a flash, the jump's pulse,
// the review modes' "oculto", which their filter sets again right after;
// the help's "Señálamelo" ring, ayuda.js).
const CLASES_PASAJERAS = ["destello", "destello-error", "resaltado", "oculto", "senalada", "senalada-elevada"];

export function fijarClases(el, clases) {
  const pasajeras = CLASES_PASAJERAS.filter((c) => el.classList.contains(c));
  const nuevas = [clases, ...pasajeras].join(" ").trim();
  if (el.className !== nuevas) el.className = nuevas;
}

// Rebuilds a part of a card only when what it shows changed (`firma`).
export function fijarContenido(el, firma, construir) {
  if (el._firma === firma) return;
  el._firma = firma;
  el.replaceChildren(...construir());
}

// «Confirmar» on an amber card, every review screen's: it's fine as it is
// (`titulo` says what that means here). Its click isn't the card's.
export function botonConfirmar(titulo, accion, clase = "") {
  const boton = document.createElement("button");
  boton.type = "button";
  boton.className = `btn-secundario btn-pequeno ${clase}`.trim();
  boton.textContent = "Confirmar";
  boton.title = titulo;
  boton.addEventListener("click", (ev) => {
    ev.stopPropagation();
    accion();
  });
  return boton;
}

// A warning's row: its line (if any), then its «Confirmar».
export function filaConConfirmar(...elementos) {
  const fila = document.createElement("div");
  fila.className = "fila-dudoso";
  fila.append(...elementos);
  return fila;
}

// A clickable card (the splits and cleaning screens'): its click, and
// Tab reaches it, Intro or Space act like the click (keys on the buttons
// inside it are theirs).
export function hacerPulsable(el, accion) {
  el.tabIndex = 0;
  el.addEventListener("click", accion);
  el.addEventListener("keydown", (ev) => {
    if (ev.target !== el || (ev.key !== "Enter" && ev.key !== " ")) return;
    ev.preventDefault();
    accion();
  });
}

// Scrolls glide, unless the system asks for less motion ("Reducir
// movimiento" on a Mac).
export function comportamientoDesplazamiento() {
  return window.matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth";
}

export function limitar(valor, minimo, maximo) {
  return Math.min(maximo, Math.max(minimo, valor));
}

// Surname particles kept lowercase unless they start the name: "Pedro Díaz de León".
const PARTICULAS = new Set(["de", "del", "la", "las", "los", "y", "e", "i", "da", "das", "do", "dos", "di", "du", "van", "von", "der", "den"]);

// "PEDRO DÍAZ DE LEÓN" -> "Pedro Díaz de León", for display (exported
// folders keep Moodle's own text). Every part after a hyphen or apostrophe
// too ("Gay-Lussac", "D'Alembert"). Words already in mixed case are
// left alone ("McDonald"), except particles.
export function capitalizarNombre(texto) {
  return texto
    .split(/(\s+)/)
    .map((palabra, i) => {
      const minusculas = palabra.toLocaleLowerCase("es");
      if (i > 0 && PARTICULAS.has(minusculas)) return minusculas;
      if (palabra !== minusculas && palabra !== palabra.toLocaleUpperCase("es")) return palabra;
      return minusculas
        .split(/([-'’])/)
        .map((parte) => parte.charAt(0).toLocaleUpperCase("es") + parte.slice(1))
        .join("");
    })
    .join("");
}

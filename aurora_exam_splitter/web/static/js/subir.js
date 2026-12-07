// Step 1 -- dropzones (with an immediate server-side check of each file), model words, options.

import { preguntar } from "./dialogo.js";
import { ES_MAC, PALABRAS_SUGERIDAS, estado, llamarApi } from "./estado.js";
import { icono } from "./iconos.js";
import { mostrarPaso, rellenarListaPasos } from "./pasos.js";
import { iniciarSondeoProgreso, prepararEtapas } from "./procesando.js";

// ---------------------------------------------------------------------------
// Paso 1: subir archivos
// ---------------------------------------------------------------------------

function extensionValida(nombreArchivo, permitidas) {
  const minuscula = nombreArchivo.toLowerCase();
  return permitidas.some((ext) => minuscula.endsWith(ext));
}

// What each one-file box says while empty.
const TEXTO_VACIO = {
  moodle: "Ningún archivo",
  grupos: "Ningún archivo",
};

// Per one-file box: "vacio" | "comprobando" | "valido" | "invalido".
const estadoCampo = { moodle: "vacio", grupos: "vacio" };

// The one-file boxes -- Moodle's two tables, both optional -- each only
// blocks while it's being checked or
// if it's wrong (empty is fine). A checked file shows as a chip with its
// cross, like the PDFs' (one way to remove).
const OPCIONALES = ["grupos", "moodle"];

// What the tables given will make (AppState.salida on the server), said
// under their boxes so the choice is informed before analysing. How it's
// split up (by group, by model, one ZIP or several) is chosen on the
// confirm step, so it's only said to be possible here, not promised.
function actualizarResumenSalida() {
  const curso = estadoCampo.grupos === "valido";
  const tarea = estadoCampo.moodle === "valido";
  const porGrupo = curso && estado.gruposEnCurso > 1;
  const texto = !curso && !tarea
    ? "Sin tablas de Moodle, Aurora solo separa los exámenes: un ZIP con 0001.pdf, 0002.pdf…, en el orden del escaneo."
    : !tarea
    ? `Con la tabla de grupos, Aurora lee los nombres: un ZIP con un PDF por estudiante («Nombre Apellidos_ID.pdf»)${porGrupo ? "; al final podrás separarlos en una carpeta por grupo" : ""}.`
    : `Aurora lee los nombres: carpetas listas para subir a la tarea de Moodle${porGrupo ? "; al final eliges si separarlas por grupo, en un ZIP cada uno o en uno solo" : ""}.`;
  document.getElementById("resumen-salida").textContent = texto;
}

function marcarCampo(tipo, esValido, mensaje) {
  estadoCampo[tipo] = esValido ? "valido" : "invalido";
  const dropzone = document.getElementById(`drop-${tipo}`);
  const error = document.getElementById(`error-${tipo}`);
  dropzone.classList.remove("valido", "invalido");
  dropzone.classList.add(esValido ? "valido" : "invalido");
  error.textContent = mensaje || "";
  actualizarBotonSubir();
}

// Only the scanned PDF(s) are required; the one-file boxes only block
// while being checked or if wrong.
export function actualizarBotonSubir() {
  const opcionalesListos = OPCIONALES.every((t) => estadoCampo[t] === "vacio" || estadoCampo[t] === "valido");
  const hayEscaneos = estado.escaneos.length > 0;
  document.getElementById("btn-subir").disabled = !(hayEscaneos && opcionalesListos) || pdfsComprobando > 0;
  // Why it's greyed out, beside it.
  document.getElementById("nota-subir").textContent = !hayEscaneos
    ? "Carga el PDF escaneado para empezar."
    : pdfsComprobando > 0 || !opcionalesListos
      ? (OPCIONALES.some((t) => estadoCampo[t] === "invalido")
        ? "Quita o cambia el archivo marcado en rojo para seguir."
        : "Comprobando los archivos…")
      : "";
  actualizarResumenSalida();
  actualizarAccionesSubir();
  rellenarListaPasos(); // a table added or removed: the student step comes or goes
}

// A checked table: its name and summary as a chip, removable; the plain
// line ("Ningún archivo", "comprobando…", a wrong file's name) otherwise.
function mostrarChipCampo(tipo, texto) {
  const lista = document.getElementById(`chip-${tipo}`);
  const nombre = document.getElementById(`nombre-${tipo}`);
  lista.replaceChildren();
  nombre.classList.toggle("oculto", Boolean(texto));
  if (!texto) return;
  const chip = document.createElement("li");
  chip.className = "chip";
  chip.textContent = texto;
  chip.appendChild(botonChip("cerrar", "Quitar el archivo", () => vaciarCampo(tipo)));
  lista.appendChild(chip);
}

// Back to the box's empty state (also its chip's cross, and starting over).
export function vaciarCampo(tipo) {
  estado.archivos[tipo] = null;
  estadoCampo[tipo] = "vacio";
  document.getElementById(`nombre-${tipo}`).textContent = TEXTO_VACIO[tipo];
  mostrarChipCampo(tipo, "");
  document.getElementById(`input-${tipo}`).value = "";
  document.getElementById(`drop-${tipo}`).classList.remove("valido", "invalido");
  document.getElementById(`error-${tipo}`).textContent = "";
  actualizarBotonSubir();
}

export function configurarDropzone(tipo, extensionesPermitidas, nombreLegible) {
  const dropzone = document.getElementById(`drop-${tipo}`);
  const input = document.getElementById(`input-${tipo}`);
  const nombre = document.getElementById(`nombre-${tipo}`);

  let peticionActual = 0;
  const asignarArchivo = async (archivo) => {
    if (!archivo) return;
    nombre.textContent = archivo.name;
    mostrarChipCampo(tipo, "");
    estado.archivos[tipo] = null;

    if (!extensionValida(archivo.name, extensionesPermitidas)) {
      marcarCampo(tipo, false, `Formato no soportado: debe ser ${nombreLegible}.`);
      return;
    }
    // Read it right away on the server ("28 páginas", "6 estudiantes"), so a
    // wrong or unreadable file shows up now, not after the OCR run. The
    // file only counts as selected once that check passes.
    const peticion = ++peticionActual;
    estadoCampo[tipo] = "comprobando";
    nombre.textContent = `${archivo.name} · comprobando…`;
    dropzone.classList.remove("valido", "invalido");
    actualizarBotonSubir();
    const formulario = new FormData();
    formulario.append("tipo", tipo);
    formulario.append("archivo", archivo);
    try {
      const respuesta = await llamarApi("/api/inspeccionar", { method: "POST", body: formulario });
      if (peticion !== peticionActual) return; // another file was dropped meanwhile
      mostrarChipCampo(tipo, `${archivo.name} · ${respuesta.resumen}`);
      estado.archivos[tipo] = archivo;
      if (tipo === "grupos") estado.gruposEnCurso = respuesta.grupos ?? 0;
      marcarCampo(tipo, true, "");
    } catch (error) {
      if (peticion !== peticionActual) return;
      nombre.textContent = archivo.name;
      marcarCampo(tipo, false, error.message);
    }
  };

  dropzone.addEventListener("click", () => input.click());
  hacerElegible(dropzone, input);
  input.addEventListener("change", () => asignarArchivo(input.files[0]));

  // Both dragenter and dragover must be cancelled for the box to count as a
  // drop target in every browser (Safari is the strict one), and the
  // dropEffect makes the cursor show a copy, not a "can't drop" sign.
  const aceptarArrastre = (ev) => {
    ev.preventDefault();
    if (ev.dataTransfer) ev.dataTransfer.dropEffect = "copy";
    dropzone.classList.add("arrastrando");
  };
  dropzone.addEventListener("dragenter", aceptarArrastre);
  dropzone.addEventListener("dragover", aceptarArrastre);
  dropzone.addEventListener("dragleave", (ev) => {
    // moving over the box's own text fires dragleave too: ignore those
    if (!dropzone.contains(ev.relatedTarget)) dropzone.classList.remove("arrastrando");
  });
  dropzone.addEventListener("drop", (ev) => {
    ev.preventDefault();
    ev.stopPropagation();
    dropzone.classList.remove("arrastrando");
    asignarArchivo(ev.dataTransfer?.files?.[0]);
  });
}

// ---------------------------------------------------------------------------
// The boxes taking several PDFs, each file checked on drop and removable:
// - "pdf": the scanned exams -- one PDF, or a stack scanned in several
//   parts, joined on the server in this list's order;
// - "originales" / "extras": the exam's original PDFs (one per model) and
//   other printed sheets (formulas...), kept on "Empezar de nuevo". Names
//   must differ across both: each is named after its file.
// ---------------------------------------------------------------------------

let pdfsComprobando = 0;

// The scans are sorted by file name, numbers by value ("parte 2" before
// "parte 10"), until the user moves one with the arrows: from then on,
// new files go at the end.
let ordenManual = false;

function ordenNatural(a, b) {
  return a.archivo.name.localeCompare(b.archivo.name, "es", { numeric: true, sensitivity: "base" });
}

function botonChip(nombreIcono, titulo, alPulsar, desactivado = false) {
  const boton = document.createElement("button");
  boton.type = "button";
  boton.innerHTML = icono(nombreIcono);
  boton.title = titulo;
  boton.setAttribute("aria-label", titulo);
  boton.disabled = desactivado;
  boton.addEventListener("click", (ev) => {
    ev.stopPropagation(); // the box itself opens the file chooser on click
    alPulsar();
  });
  return boton;
}

function moverEscaneo(indice, desplazamiento) {
  const lista = estado.escaneos;
  [lista[indice], lista[indice + desplazamiento]] = [lista[indice + desplazamiento], lista[indice]];
  ordenManual = true;
  renderizarEscaneos();
}

function renderizarEscaneos() {
  const lista = document.getElementById("lista-escaneos");
  const n = estado.escaneos.length;
  lista.replaceChildren();
  lista.classList.toggle("varios", n > 1); // numbered only when the order matters
  estado.escaneos.forEach(({ archivo, resumen, paginas }, indice) => {
    const fila = document.createElement("li");
    const chip = document.createElement("span");
    chip.className = "chip";
    chip.textContent = `${archivo.name} · ${resumen}`;
    if (n > 1) {
      chip.appendChild(botonChip("arriba", "Subir en la lista", () => moverEscaneo(indice, -1), indice === 0));
      chip.appendChild(botonChip("bajar", "Bajar en la lista", () => moverEscaneo(indice, 1), indice === n - 1));
    }
    chip.appendChild(
      botonChip("cerrar", `Quitar «${archivo.name}»`, () => {
        estado.escaneos.splice(indice, 1);
        renderizarEscaneos();
      }),
    );
    fila.appendChild(chip);
    // Every later page would shift by one: covers on even pages, every
    // split after it wrong. Usually a blank side the scanner dropped.
    if (indice < n - 1 && paginas % 2 === 1) {
      const aviso = document.createElement("p");
      aviso.className = "mensaje-aviso";
      aviso.textContent =
        "Número impar de páginas: los PDF siguientes quedarían desplazados una cara. ¿Falta una cara en blanco?";
      fila.appendChild(aviso);
    }
    lista.appendChild(fila);
  });
  const resumen = document.getElementById("nombre-pdf");
  const totalPaginas = estado.escaneos.reduce((suma, e) => suma + e.paginas, 0);
  resumen.textContent = n === 0 ? "Ningún archivo seleccionado" : `${n} PDF · ${totalPaginas} páginas en total`;
  resumen.classList.toggle("oculto", n === 1);
  const dropzone = document.getElementById("drop-pdf");
  dropzone.classList.toggle("valido", n > 0);
  if (n > 0) dropzone.classList.remove("invalido");
  actualizarBotonSubir();
}

// Back to an empty scans box ("Empezar de nuevo": new exams, new scans).
export function vaciarEscaneos() {
  estado.escaneos = [];
  ordenManual = false;
  document.getElementById("error-pdf").textContent = "";
  document.getElementById("drop-pdf").classList.remove("invalido");
  renderizarEscaneos();
}

function renderizarPdfs(tipo) {
  if (tipo === "pdf") {
    renderizarEscaneos();
    return;
  }
  const lista = document.getElementById(`lista-${tipo}`);
  lista.replaceChildren();
  estado[tipo].forEach(({ archivo, resumen }, indice) => {
    const chip = document.createElement("li");
    chip.className = "chip";
    chip.textContent = `${archivo.name} · ${resumen}`;
    chip.appendChild(
      botonChip("cerrar", `Quitar «${archivo.name}»`, () => {
        estado[tipo].splice(indice, 1);
        renderizarPdfs(tipo);
      }),
    );
    lista.appendChild(chip);
  });
  document.getElementById(`drop-${tipo}`).classList.toggle("valido", estado[tipo].length > 0);
  document.getElementById(`vacio-${tipo}`).classList.toggle("oculto", estado[tipo].length > 0);
  // With the originals the reference cover comes from them.
  document.getElementById("nota-sin-original").classList.toggle("oculto", estado.originales.length > 0);
  actualizarMasOpciones();
}

async function anadirPdfs(tipo, archivos) {
  const error = document.getElementById(`error-${tipo}`);
  error.textContent = "";
  const lista = tipo === "pdf" ? estado.escaneos : estado[tipo];
  for (const archivo of archivos) {
    const mismoNombre = tipo === "pdf" ? estado.escaneos : [...estado.originales, ...estado.extras];
    if (mismoNombre.some((o) => o.archivo.name === archivo.name)) {
      error.textContent = `Ya hay un archivo llamado ${archivo.name}: renombra uno de los dos.`;
      continue;
    }
    if (!extensionValida(archivo.name, [".pdf"])) {
      error.textContent = `${archivo.name}: debe ser un PDF.`;
      continue;
    }
    const formulario = new FormData();
    formulario.append("tipo", tipo);
    formulario.append("archivo", archivo);
    pdfsComprobando += 1;
    actualizarBotonSubir();
    try {
      const respuesta = await llamarApi("/api/inspeccionar", { method: "POST", body: formulario });
      lista.push({ archivo, resumen: respuesta.resumen, paginas: respuesta.paginas });
      if (tipo === "pdf" && !ordenManual) lista.sort(ordenNatural);
    } catch (e) {
      error.textContent = `${archivo.name}: ${e.message}`;
    } finally {
      pdfsComprobando -= 1;
      actualizarBotonSubir();
    }
    renderizarPdfs(tipo);
  }
}

// A drop box reachable with the keyboard: Tab gets to it, Intro or Space
// opens the file picker, as a click does; named after what it takes (its
// own title, bold at its top). Keys on its own buttons (a file's ×) are theirs.
function hacerElegible(dropzone, input) {
  dropzone.tabIndex = 0;
  const que = dropzone.querySelector("strong")?.closest("p")?.textContent.trim() || "un archivo";
  dropzone.setAttribute("aria-label", `Elegir: ${que}`);
  dropzone.addEventListener("keydown", (ev) => {
    if (ev.target !== dropzone || (ev.key !== "Enter" && ev.key !== " ")) return;
    ev.preventDefault();
    input.click();
  });
}

export function configurarZonasPdf() {
  for (const tipo of ["pdf", "originales", "extras"]) {
    const dropzone = document.getElementById(`drop-${tipo}`);
    const input = document.getElementById(`input-${tipo}`);
    dropzone.addEventListener("click", () => input.click());
    hacerElegible(dropzone, input);
    input.addEventListener("change", () => {
      anadirPdfs(tipo, [...input.files]);
      input.value = "";
    });
    const aceptarArrastre = (ev) => {
      ev.preventDefault();
      if (ev.dataTransfer) ev.dataTransfer.dropEffect = "copy";
      dropzone.classList.add("arrastrando");
    };
    dropzone.addEventListener("dragenter", aceptarArrastre);
    dropzone.addEventListener("dragover", aceptarArrastre);
    dropzone.addEventListener("dragleave", (ev) => {
      if (!dropzone.contains(ev.relatedTarget)) dropzone.classList.remove("arrastrando");
    });
    dropzone.addEventListener("drop", (ev) => {
      ev.preventDefault();
      ev.stopPropagation();
      dropzone.classList.remove("arrastrando");
      anadirPdfs(tipo, [...(ev.dataTransfer?.files ?? [])]);
    });
    renderizarPdfs(tipo);
  }
}

// A file dropped just outside a box would otherwise be handled by the
// browser itself -- an .xlsx silently downloaded, a PDF opened in the tab
// -- so it looks like the drop "didn't catch". Swallow drops anywhere else
// on the page; the boxes handle their own (and stop propagation).
export function evitarSoltarFueraDeLasZonas() {
  for (const tipo of ["dragover", "drop"]) {
    window.addEventListener(tipo, (ev) => {
      if (!ev.target.closest?.(".dropzone")) {
        ev.preventDefault();
        if (ev.dataTransfer) ev.dataTransfer.dropEffect = "none";
      }
    });
  }
}

// ---------------------------------------------------------------------------
// The words that tell the models apart, and their suggestions
// ---------------------------------------------------------------------------

const igual = (a, b) => a.toLowerCase() === b.toLowerCase();

// The suggested words: removing one of these from the list puts it back at the end of the suggestions (a word typed by
// the user just goes).
function formaConocida(palabra) {
  return PALABRAS_SUGERIDAS.find((p) => igual(p, palabra));
}

function anadirPalabra(palabra) {
  if (!palabra || estado.palabrasModelo.some((p) => igual(p, palabra))) return;
  estado.palabrasModelo.push(palabra);
  estado.sugerencias = estado.sugerencias.filter((p) => !igual(p, palabra));
  renderizarPalabrasModelo();
}

function quitarPalabra(indice) {
  const [palabra] = estado.palabrasModelo.splice(indice, 1);
  const conocida = formaConocida(palabra); // as listed, whatever case it was typed in
  if (conocida && !estado.sugerencias.some((p) => igual(p, conocida))) {
    estado.sugerencias.push(conocida);
  }
  renderizarPalabrasModelo();
}

function renderizarPalabrasModelo() {
  // Folded while there are none ("Modelo A/B..." is read on its own);
  // open whenever there are some, so they're never hidden.
  if (estado.palabrasModelo.length > 0) document.getElementById("plegable-palabras").open = true;
  actualizarMasOpciones();
  const contenedor = document.getElementById("lista-palabras-modelo");
  contenedor.innerHTML = "";
  estado.palabrasModelo.forEach((palabra, indice) => {
    const chip = document.createElement("span");
    chip.className = "chip";
    chip.textContent = palabra;
    const botonQuitar = document.createElement("button");
    botonQuitar.type = "button";
    botonQuitar.innerHTML = icono("cerrar");
    botonQuitar.title = "Quitar esta palabra";
    botonQuitar.setAttribute("aria-label", `Quitar «${palabra}»`);
    botonQuitar.addEventListener("click", () => quitarPalabra(indice));
    chip.appendChild(botonQuitar);
    contenedor.appendChild(chip);
  });

  const sugerencias = document.getElementById("sugerencias-palabras");
  sugerencias.replaceChildren();
  estado.sugerencias.forEach((palabra) => {
    const boton = document.createElement("button");
    boton.type = "button";
    boton.className = "chip-sugerencia";
    boton.textContent = `+ ${palabra}`;
    boton.title = `Añadir «${palabra}»`;
    boton.addEventListener("click", () => anadirPalabra(palabra));
    sugerencias.appendChild(boton);
  });
  document.getElementById("fila-sugerencias").classList.toggle("oculto", estado.sugerencias.length === 0);
}

export function configurarPalabrasModelo() {
  renderizarPalabrasModelo();
  const input = document.getElementById("input-nueva-palabra");
  if (ES_MAC) input.placeholder = "Añadir una palabra y pulsar Retorno"; // Apple's name for the key
  input.addEventListener("keydown", (ev) => {
    if (ev.key !== "Enter") return;
    ev.preventDefault();
    anadirPalabra(input.value.trim());
    input.value = "";
  });
}

// The blank-pages options stay as the user left them: across "Volver a
// la pantalla principal" (the page isn't reloaded) and, through
// localStorage, a reload (configuracion.js: until the app closes).
// Storage may be unavailable (private mode, blocked): then they just
// start unticked.
const CLAVE_OPCIONES_PAGINAS = "aurora-opciones-paginas";
const CASILLAS_PAGINAS = ["check-quitar-enunciado", "check-quitar-hojas"];

// Each checkbox's factory setting.
const FABRICA_PAGINAS = { "check-quitar-enunciado": "limpiar_enunciado", "check-quitar-hojas": "quitar_caras_en_blanco" };

function aplicarOpcionesPaginas() {
  let guardadas = {};
  try {
    guardadas = JSON.parse(localStorage.getItem(CLAVE_OPCIONES_PAGINAS) || "{}");
  } catch {
    guardadas = {};
  }
  CASILLAS_PAGINAS.forEach((id) => {
    document.getElementById(id).checked = guardadas[id] ?? estado.fabrica[FABRICA_PAGINAS[id]];
  });
  actualizarMasOpciones();
}

export function configurarOpcionesPaginas() {
  aplicarOpcionesPaginas();
  CASILLAS_PAGINAS.forEach((id) => {
    const casilla = document.getElementById(id);
    casilla.addEventListener("change", () => {
      actualizarMasOpciones();
      const valores = Object.fromEntries(CASILLAS_PAGINAS.map((c) => [c, document.getElementById(c).checked]));
      try {
        localStorage.setItem(CLAVE_OPCIONES_PAGINAS, JSON.stringify(valores));
      } catch {
        // Not remembered across a reload; still kept on "Volver a la pantalla principal".
      }
    });
  });
}

// "Más opciones" (Apple's progressive
// disclosure): the originals, other sheets, model words and cleaning,
// folded under the tables. Its title says what's set inside, and it opens
// by itself whenever something is (kept across "Volver a la pantalla principal" and,
// for the cleaning, a reload), so nothing set is ever hidden; the user
// opening it is remembered in this browser.
const CLAVE_MAS_OPCIONES = "aurora-mas-opciones";

function actualizarMasOpciones() {
  const partes = [];
  const n = estado.originales.length;
  if (n) partes.push(n === 1 ? "1 original" : `${n} originales`);
  if (estado.extras.length) partes.push(`${estado.extras.length} ${estado.extras.length === 1 ? "hoja" : "hojas"}`);
  if (estado.palabrasModelo.length) partes.push(estado.palabrasModelo.join(", "));
  if (document.getElementById("check-quitar-enunciado").checked) partes.push("limpiar el enunciado");
  if (document.getElementById("check-quitar-hojas").checked) partes.push("quitar caras en blanco");
  document.getElementById("resumen-mas-opciones").textContent = partes.length ? `· ${partes.join(" · ")}` : "";
  if (partes.length) document.getElementById("mas-opciones").open = true;
  actualizarAccionesSubir();
}

function aplicarMasOpciones() {
  const plegable = document.getElementById("mas-opciones");
  let guardado = null;
  try {
    guardado = localStorage.getItem(CLAVE_MAS_OPCIONES);
  } catch {
    // Storage unavailable: the factory setting.
  }
  plegable.open = guardado === null ? estado.fabrica.mas_opciones_abierto : guardado === "1";
  actualizarMasOpciones(); // open anyway when something inside is set
}

export function configurarMasOpciones() {
  const plegable = document.getElementById("mas-opciones");
  aplicarMasOpciones();
  plegable.addEventListener("toggle", () => {
    try {
      localStorage.setItem(CLAVE_MAS_OPCIONES, plegable.open ? "1" : "0");
    } catch {
      // Not remembered: fine.
    }
  });
  actualizarMasOpciones();
}

// The review mode (upload screen's "Modo de revisión", solo-dudoso.js): a
// slider from no review to all, "moderada" by
// default ("completa" before), remembered in this browser like the cleaning options. The
// riskier steps say so in amber.
const CLAVE_MODO_REVISION = "aurora-modo-revision";
const NIVELES_REVISION = ["ninguna", "minima", "moderada", "completa"];
// Saved by earlier versions: the radio buttons' "solo lo dudoso" is now
// "moderada", YOLO "minima"; the slider's "limitada" was renamed
// "moderada".
const MODOS_ANTIGUOS = { dudoso: "moderada", yolo: "minima", limitada: "moderada" };

const DESCRIPCION_REVISION = {
  completa: "Revisas toda la información: todas las páginas y todos los exámenes.",
  moderada: "Cada pantalla muestra solo lo que hay que revisar (en ámbar) y los problemas (en rojo).",
  minima: "Como la moderada, pero se saltan las pantallas sin nada que revisar, y las páginas seguro en blanco se quitan sin enseñártelas.",
  ninguna: "No revisas nada: Aurora acepta sus cortes, sus estudiantes y su limpieza, y pasa directamente a generar el ZIP.",
};
const AVISO_REVISION = {
  minima: "Modo arriesgado: lo que Aurora da por bueno no lo verás.",
  ninguna: "Modo muy arriesgado: no verás nada de lo que Aurora da por bueno ni de lo que habría que revisar. Úsalo solo si te fías del escaneo.",
};

function modoGuardado() {
  let guardado = null;
  try {
    guardado = localStorage.getItem(CLAVE_MODO_REVISION);
  } catch {
    // Storage unavailable: the factory setting.
  }
  guardado = MODOS_ANTIGUOS[guardado] ?? guardado ?? estado.fabrica.modo_revision;
  return NIVELES_REVISION.includes(guardado) ? guardado : "moderada";
}

let aplicarModoRevision = () => {};

export function configurarModoRevision() {
  const rango = document.getElementById("rango-revision");
  const aplicar = (valor) => {
    estado.modoRevision = valor;
    const nivel = NIVELES_REVISION.indexOf(valor);
    rango.value = String(nivel);
    document.querySelectorAll(".marcas-revision span").forEach((marca) =>
      marca.classList.toggle("activa", Number(marca.dataset.nivel) === nivel),
    );
    const nombre = document.querySelector(`.marcas-revision span[data-nivel="${nivel}"]`).textContent;
    rango.setAttribute("aria-valuetext", nombre);
    document.getElementById("descripcion-revision").textContent = DESCRIPCION_REVISION[valor];
    const aviso = document.getElementById("aviso-revision");
    aviso.textContent = AVISO_REVISION[valor] ?? "";
    aviso.classList.toggle("oculto", !AVISO_REVISION[valor]);
  };
  rango.addEventListener("input", () => {
    const valor = NIVELES_REVISION[Number(rango.value)];
    aplicar(valor);
    try {
      localStorage.setItem(CLAVE_MODO_REVISION, valor);
    } catch {
      // Not remembered across a reload: fine.
    }
  });
  // The step names are clickable too.
  document.querySelectorAll(".marcas-revision span").forEach((marca) =>
    marca.addEventListener("click", () => {
      rango.value = marca.dataset.nivel;
      rango.dispatchEvent(new Event("input"));
    }),
  );
  aplicarModoRevision = aplicar;
  aplicar(modoGuardado());
}

// «Restablecer la configuración» (configuracion.js has emptied what was
// kept): the upload screen's settings shown at their factory values -- the
// fold stays as it is, so the change is seen.
export function aplicarConfiguracionSubir() {
  aplicarOpcionesPaginas();
  aplicarModoRevision(modoGuardado());
}

// What an analysis depends on: every file (name, size, date) and option
// sent with it. The same again offers «Seguir con la revisión».
function firmaEntrada() {
  const archivo = (a) => (a ? [a.name, a.size, a.lastModified] : null);
  return JSON.stringify([
    estado.escaneos.map((e) => archivo(e.archivo)),
    archivo(estado.archivos.moodle),
    archivo(estado.archivos.grupos),
    estado.originales.map((e) => archivo(e.archivo)),
    estado.extras.map((e) => archivo(e.archivo)),
    estado.palabrasModelo,
    CASILLAS_PAGINAS.map((id) => document.getElementById(id).checked),
  ]);
}

// Whether the review of the last analysis can go on: back from the splits
// screen with nothing changed.
function sePuedeSeguir() {
  return Boolean(estado.plan) && estado.firmaAnalizada === firmaEntrada();
}

function hayAlgoCargado() {
  return Boolean(
    estado.escaneos.length || estado.archivos.moodle || estado.archivos.grupos || estado.originales.length ||
      estado.extras.length || estado.palabrasModelo.length || estado.plan,
  );
}

// The bottom row: «Quitar los archivos cargados» when there's something
// to quit; «Seguir con la revisión» as the main button when the files and
// options are those analysed (then «Analizar de nuevo», secondary).
function actualizarAccionesSubir() {
  const seguir = sePuedeSeguir();
  const analizar = document.getElementById("btn-subir");
  analizar.textContent = seguir ? "Analizar de nuevo" : "Analizar los exámenes";
  analizar.className = seguir ? "btn-secundario" : "btn-primario";
  document.getElementById("btn-seguir-revision").classList.toggle("oculto", !seguir);
  document.getElementById("nota-reanudar").classList.toggle("oculto", !seguir);
  document.getElementById("btn-quitar-archivos").classList.toggle("oculto", !hayAlgoCargado());
}

// «Quitar los archivos cargados»: every file and model word out, and this
// session's memory of them (server: the review, the «Enunciado» choices);
// the settings stay. Asks first when a review would be lost. Resolves
// true when done (main.js forgets the name zone then).
export async function quitarArchivosCargados() {
  if (
    estado.plan &&
    !(await preguntar(
      "Se quitarán todos los archivos cargados y se perderá la revisión de cortes y estudiantes.",
      "Quitar los archivos",
    ))
  ) {
    return false;
  }
  try {
    await llamarApi("/api/quitar-archivos", { method: "POST" });
  } catch {
    // The server's copies go at the next upload anyway.
  }
  estado.plan = null;
  estado.firmaAnalizada = null;
  estado.zipGenerado = false;
  vaciarEscaneos();
  ["moodle", "grupos"].forEach(vaciarCampo);
  estado.gruposEnCurso = 0;
  estado.originales = [];
  estado.extras = [];
  ["originales", "extras"].forEach((tipo) => {
    renderizarPdfs(tipo);
    document.getElementById(`error-${tipo}`).textContent = "";
  });
  estado.palabrasModelo = [];
  estado.sugerencias = [...PALABRAS_SUGERIDAS];
  renderizarPalabrasModelo();
  document.getElementById("mensaje-subir").textContent = "";
  actualizarBotonSubir();
  return true;
}

export async function subirYDetectar() {
  const mensaje = document.getElementById("mensaje-subir");
  mensaje.textContent = "";
  // A review not exported yet is lost by a new analysis.
  if (estado.plan && !(await preguntar("Se perderá la revisión de cortes y estudiantes.", "Analizar de nuevo"))) return;

  const { moodle, grupos } = estado.archivos;
  if (estado.escaneos.length === 0) {
    mensaje.textContent = "Falta el PDF con los exámenes escaneados.";
    return;
  }
  const formulario = new FormData();
  estado.escaneos.forEach(({ archivo }) => formulario.append("pdf", archivo));
  if (moodle) formulario.append("moodle", moodle);
  if (grupos) formulario.append("grupos", grupos);
  estado.palabrasModelo.forEach((palabra) => formulario.append("palabras_modelo", palabra));
  if (document.getElementById("check-quitar-enunciado").checked) formulario.append("quitar_enunciado", "1");
  estado.originales.forEach(({ archivo }) => formulario.append("originales", archivo));
  estado.extras.forEach(({ archivo }) => formulario.append("extras", archivo));
  if (document.getElementById("check-quitar-hojas").checked) formulario.append("quitar_hojas", "1");

  try {
    estado.plan = null; // the server drops it with this upload
    estado.firmaAnalizada = null;
    const subida = await llamarApi("/api/subir", { method: "POST", body: formulario });
    estado.firmaAnalizada = firmaEntrada();
    estado.quitarPaginas = subida.quitar_paginas;
    estado.paginasBlanco = null;
    estado.modelos = null; // read again for the new splits

    const candidatas = await llamarApi("/api/paginas-candidatas");
    estado.paginasCandidatas = candidatas.paginas;

    // The analysis's steps, one row and bar each, all listed from the
    // start (which ones run depends on the files and options given).
    prepararEtapas(subida.etapas, {
      conOriginales: estado.originales.length + estado.extras.length > 0,
      quitarPaginas: subida.quitar_paginas,
    });
    mostrarPaso("paso-procesando");

    await llamarApi("/api/detectar", { method: "POST" });
    iniciarSondeoProgreso();
  } catch (error) {
    if (["pdf", "originales", "extras"].includes(error.campo)) {
      document.getElementById(`error-${error.campo}`).textContent = error.message;
    } else if (error.campo) {
      marcarCampo(error.campo, false, error.message);
    } else {
      mensaje.textContent = error.message;
    }
  }
}

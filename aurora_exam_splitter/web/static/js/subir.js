// Step 1 -- the files: dropzones (with an immediate server-side check of
// each file), the scans' list, the upload; «Seguir con la revisión» and
// «Quitar los archivos cargados». Its options are opciones.js.

import { preguntar } from "./dialogo.js";
import { estado, llamarApi } from "./estado.js";
import { icono } from "./iconos.js";
import {
  CASILLAS_OPCIONES,
  actualizarMasOpciones,
  comprobarCasillaProblemas,
  problemasParaSubir,
  separacion,
  separarProblemas,
  vaciarListaProblemas,
  vaciarPalabrasModelo,
} from "./opciones.js";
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

// What the tables given make possible (AppState.salida on the server),
// said under their boxes so the choice is informed before analysing. Only
// what they allow -- never the download's shape (folders, how many ZIPs),
// which is arranged on Exportar (descarga.js): nothing said here may be
// contradicted there.
function actualizarResumenSalida() {
  const curso = estadoCampo.grupos === "valido";
  const tarea = estadoCampo.moodle === "valido";
  const porGrupo = curso && estado.gruposEnCurso > 1 ? "; al exportar podrás organizarla también por grupo" : "";
  const texto = !curso && !tarea
    ? "Sin tablas de Moodle, Aurora solo separa los exámenes, numerados en el orden del escaneo (0001.pdf, 0002.pdf…)."
    : !tarea
    ? `Con la tabla de grupos, Aurora lee los nombres: cada PDF lleva el ID y las iniciales de su estudiante${porGrupo}. No sirve para la retroalimentación de Moodle: para eso hace falta la tabla de la tarea.`
    : `Aurora lee los nombres: la descarga tendrá una estructura válida para la retroalimentación de Moodle${porGrupo}.`;
  const problemas = separarProblemas()
    ? " Además, leerá el problema de cada hoja de respuesta; lo revisarás antes de exportar."
    : separacion() === "enunciado"
      ? " Además, separará lo impreso de lo escrito a mano; lo revisarás antes de exportar."
      : "";
  document.getElementById("resumen-salida").textContent = texto + problemas;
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
  comprobarCasillaProblemas(); // another first PDF: looked at again (once)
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

  hacerSoltable(dropzone, input, (archivos) => asignarArchivo(archivos[0]));
  input.addEventListener("change", () => asignarArchivo(input.files[0]));
}

// A drop box: a click (or Intro/Space) opens the file picker, and files
// dropped on it go to `alSoltar` (an array). Both dragenter and dragover
// must be cancelled for the box to count as a drop target in every browser
// (Safari is the strict one; Firefox wants dragenter), and the dropEffect
// makes the cursor show a copy, not a "can't drop" sign.
function hacerSoltable(dropzone, input, alSoltar) {
  dropzone.addEventListener("click", () => input.click());
  hacerElegible(dropzone, input);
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
    alSoltar([...(ev.dataTransfer?.files ?? [])]);
  });
}

// ---------------------------------------------------------------------------
// The boxes taking several PDFs, each file checked on drop and removable:
// - "pdf": the scanned exams -- one PDF, or a stack scanned in several
//   parts, joined on the server in this list's order;
// - "originales" / "extras": the exam's original PDFs (one per model) and
//   other printed sheets (formulas...), kept on «Volver a la pantalla principal». Names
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

// Back to an empty scans box («Volver a la pantalla principal», «Quitar los
// archivos cargados»: new exams, new scans).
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
    hacerSoltable(dropzone, input, (archivos) => anadirPdfs(tipo, archivos));
    input.addEventListener("change", () => {
      anadirPdfs(tipo, [...input.files]);
      input.value = "";
    });
    renderizarPdfs(tipo);
  }
}

// A file dropped just outside a box would otherwise be handled by the
// browser itself -- an .xlsx silently downloaded, a PDF opened in the tab
// -- so it looks like the drop "didn't catch". Swallow file drops anywhere
// else on the page; the boxes handle their own (and stop propagation).
// Only files: a chip dragged within the page (Exportar's levels,
// descarga.js) has its own drop zones, which this must not overrule.
export function evitarSoltarFueraDeLasZonas() {
  for (const tipo of ["dragover", "drop"]) {
    window.addEventListener(tipo, (ev) => {
      const archivos = [...(ev.dataTransfer?.types ?? [])].includes("Files");
      if (archivos && !ev.target.closest?.(".dropzone")) {
        ev.preventDefault();
        if (ev.dataTransfer) ev.dataTransfer.dropEffect = "none";
      }
    });
  }
}

// What an analysis depends on: every file (name, size, date) and option
// sent with it. The same again offers «Seguir con la revisión»; the same
// scans with something else changed keep the review where it still holds.
function entradaActual() {
  const archivo = (a) => (a ? [a.name, a.size, a.lastModified] : null);
  return {
    escaneos: estado.escaneos.map((e) => archivo(e.archivo)),
    tablas: [archivo(estado.archivos.moodle), archivo(estado.archivos.grupos)],
    originales: [estado.originales, estado.extras].map((es) => es.map((e) => archivo(e.archivo))),
    palabras: estado.palabrasModelo,
    casillas: CASILLAS_OPCIONES.map((id) => document.getElementById(id).checked),
    problemas: [separacion(), separarProblemas() ? problemasParaSubir() : null],
  };
}

function firmaEntrada() {
  return JSON.stringify(entradaActual());
}

// Whether analysing now keeps the review: same scans, something else
// changed. (Nothing changed: «Analizar de nuevo» starts from scratch. No
// review here: the server may keep the one before a cancelled analysis.)
function seConservaLaRevision() {
  if (!estado.plan || !estado.firmaAnalizada) return true;
  const antes = JSON.parse(estado.firmaAnalizada);
  return !sePuedeSeguir() && JSON.stringify(antes.escaneos) === JSON.stringify(entradaActual().escaneos);
}

// The question before analysing over a review: null when nothing the user
// decided is at stake.
async function preguntaAntesDeAnalizar() {
  if (!estado.plan) return null;
  if (!seConservaLaRevision()) return "Se perderá la revisión de cortes y estudiantes.";
  const antes = JSON.parse(estado.firmaAnalizada);
  const ahora = entradaActual();
  const cambia = (parte) => JSON.stringify(antes[parte]) !== JSON.stringify(ahora[parte]);
  const originales = cambia("originales");
  const enRiesgo = {
    modelos: originales || cambia("palabras"),
    estudiantes: cambia("tablas"),
    limpieza: originales || cambia("palabras") || antes.casillas.some((c, i) => c && !ahora.casillas[i]),
    problemas: originales || cambia("problemas"),
  };
  const { decisiones } = await llamarApi("/api/decisiones");
  const partes = Object.keys(enRiesgo).filter((p) => enRiesgo[p] && decisiones[p] > 0);
  if (!partes.length) return null;
  const lista = partes.length === 1 ? partes[0] : `${partes.slice(0, -1).join(", ")} y ${partes.at(-1)}`;
  return `Se conservará tu revisión, salvo lo que deje de valer con este cambio: puede perderse algo de lo que elegiste en ${lista}.`;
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
// the settings stay. Always asks first (the button sits just under «Más
// opciones»: a click aimed at the fold could land on it), saying what goes:
// the files, and the review when there is one. Resolves true when done
// (main.js forgets the name zone then).
export async function quitarArchivosCargados() {
  const pregunta = estado.plan
    ? "Se quitarán todos los archivos cargados y se perderá la revisión de cortes y estudiantes."
    : "Se quitarán todos los archivos cargados: tendrás que volver a añadirlos.";
  if (!(await preguntar(pregunta, "Quitar los archivos"))) return false;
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
  vaciarPalabrasModelo();
  vaciarListaProblemas();
  document.getElementById("mensaje-subir").textContent = "";
  actualizarBotonSubir();
  return true;
}

export async function subirYDetectar() {
  const mensaje = document.getElementById("mensaje-subir");
  mensaje.textContent = "";
  try {
    const pregunta = await preguntaAntesDeAnalizar();
    if (pregunta && !(await preguntar(pregunta, "Analizar de nuevo"))) return;
  } catch (error) {
    mensaje.textContent = error.message;
    return;
  }
  const conservar = seConservaLaRevision();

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
  formulario.append("separacion", separacion());
  if (separarProblemas()) formulario.append("problemas", problemasParaSubir());
  if (conservar) formulario.append("conservar", "1");

  try {
    estado.plan = null; // the server drops it with this upload
    estado.firmaAnalizada = null;
    const subida = await llamarApi("/api/subir", { method: "POST", body: formulario });
    estado.firmaAnalizada = firmaEntrada();
    estado.quitarPaginas = subida.quitar_paginas;
    estado.separarProblemas = subida.separacion !== "ninguna"; // the problems step, either way
    estado.enunciadoAparte = subida.separacion === "enunciado";
    document.querySelector("#paso-problemas h2").dataset.titulo = estado.enunciadoAparte
      ? "Revisar el enunciado y las respuestas"
      : "Revisar los problemas";
    estado.problemas = null;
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
    if (["pdf", "originales", "extras", "problemas"].includes(error.campo)) {
      document.getElementById(`error-${error.campo}`).textContent = error.message;
    } else if (error.campo) {
      marcarCampo(error.campo, false, error.message);
    } else {
      mensaje.textContent = error.message;
    }
  }
}

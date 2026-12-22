// Step 1, its options: the words that tell the models apart, the
// cleaning options, splitting by problem, «Más opciones» and the review mode -- settings
// (configuracion.js) besides the files (subir.js). A change here can
// change what «Analizar» would analyse: subir.js hears of it through
// alCambiarOpciones (a callback from main.js, not an import: subir.js
// imports this module).

import { CLAVES, guardar, leer, leerObjeto } from "./configuracion.js";
import { ES_MAC, PALABRAS_SUGERIDAS, estado, llamarApi } from "./estado.js";
import { abrirEditorProblemas, describirProblemas } from "./editor-problemas.js";
import { icono } from "./iconos.js";

let alCambiar = () => {};

export function alCambiarOpciones(funcion) {
  alCambiar = funcion;
}

// «Quitar los archivos cargados»: no model words, the suggestions as at the start.
export function vaciarPalabrasModelo() {
  estado.palabrasModelo = [];
  estado.sugerencias = [...PALABRAS_SUGERIDAS];
  renderizarPalabrasModelo();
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

// The options (cleaning, how each exam is split) stay as the user left
// them: across "Volver a la pantalla principal" (the page isn't reloaded)
// and a reload -- a setting (configuracion.js: until the app closes).
export const CASILLAS_OPCIONES = ["check-quitar-enunciado", "check-quitar-hojas"];

// Each checkbox's factory setting.
const FABRICA_PAGINAS = {
  "check-quitar-enunciado": "limpiar_enunciado",
  "check-quitar-hojas": "quitar_caras_en_blanco",
};

// The splitting scale's levels, as the upload sends them, and what each says.
const NIVELES_SEPARACION = ["ninguna", "enunciado", "problemas"];
const EXPLICACION_SEPARACION = {
  ninguna: "Un PDF por examen.",
  enunciado: "Lo impreso (portada, enunciado, test) en un PDF; lo escrito a mano, en otro. Lo revisarás antes de exportar.",
  problemas: "Lo impreso en un PDF, y cada problema en el suyo: Aurora lee en cada hoja qué problema es. Lo revisarás antes de exportar.",
};

function guardarOpciones() {
  guardar(CLAVES.opcionesPaginas, {
    ...Object.fromEntries(CASILLAS_OPCIONES.map((c) => [c, document.getElementById(c).checked])),
    separacion: separacion(),
  });
}

function aplicarOpcionesPaginas() {
  const guardadas = leerObjeto(CLAVES.opcionesPaginas);
  CASILLAS_OPCIONES.forEach((id) => {
    document.getElementById(id).checked = guardadas[id] ?? estado.fabrica[FABRICA_PAGINAS[id]] ?? false;
  });
  const nivel = NIVELES_SEPARACION.indexOf(guardadas.separacion ?? estado.fabrica.separacion);
  document.getElementById("rango-separacion").value = String(Math.max(0, nivel));
  mostrarCampoProblemas();
  actualizarMasOpciones();
}

export function configurarOpcionesPaginas() {
  aplicarOpcionesPaginas();
  CASILLAS_OPCIONES.forEach((id) => {
    document.getElementById(id).addEventListener("change", () => {
      actualizarMasOpciones();
      guardarOpciones();
    });
  });
  const rango = document.getElementById("rango-separacion");
  rango.addEventListener("input", alCambiarSeparacion);
  document.querySelectorAll(".marca-separacion").forEach((marca) => {
    marca.addEventListener("click", () => {
      rango.value = marca.dataset.nivel;
      alCambiarSeparacion();
    });
  });
}

function alCambiarSeparacion() {
  mostrarCampoProblemas();
  actualizarMasOpciones();
  guardarOpciones();
}

// How each exam is split: "ninguna", "enunciado" (the statement apart) or
// "problemas" (each problem too).
export function separacion() {
  return NIVELES_SEPARACION[Number(document.getElementById("rango-separacion").value)] ?? "ninguna";
}

// ---------------------------------------------------------------------------
// Splitting by problem: the list (the exam's, kept for the run: it's not a
// setting), checked as it's typed by the server's own parser, and a quick
// look at the scanned PDF for a «Problema» box
// ---------------------------------------------------------------------------

let vistazo = { clave: null, casilla: null, hasta: null }; // the last quick look: at which PDF, what it found

export function separarProblemas() {
  return separacion() === "problemas";
}

// The problems as the editor left them, for the upload ({}: Aurora finds the numbers).
export function problemasParaSubir() {
  return JSON.stringify(estado.problemasDefinidos ?? {});
}

function mostrarCampoProblemas() {
  const nivel = separacion();
  const rango = document.getElementById("rango-separacion");
  rango.setAttribute("aria-valuetext", document.querySelector(`.marca-separacion[data-nivel="${rango.value}"]`).textContent);
  document.querySelectorAll(".marca-separacion").forEach((m) => m.classList.toggle("activa", m.dataset.nivel === rango.value));
  document.getElementById("explicacion-separacion").textContent = EXPLICACION_SEPARACION[nivel];
  document.getElementById("campo-problemas").classList.toggle("oculto", !separarProblemas());
  document.getElementById("resumen-problemas").textContent = describirProblemas(estado.problemasDefinidos);
  comprobarCasillaProblemas();
}

// «Quitar los archivos cargados»: another exam, other problems.
export function vaciarListaProblemas() {
  estado.problemasDefinidos = null;
  document.getElementById("resumen-problemas").textContent = describirProblemas(null);
  vistazo = { clave: null, casilla: null, hasta: null };
  document.getElementById("nota-sin-casilla").classList.add("oculto");
}

// The first scanned PDF looked at once (a few seconds of OCR on some of
// its odd pages): without a «Problema» box only the answers' first lines
// say which problem, so the screen says there'll be more to look at.
export async function comprobarCasillaProblemas() {
  const nota = document.getElementById("nota-sin-casilla");
  const primero = estado.escaneos[0]?.archivo;
  if (!separarProblemas() || !primero) {
    nota.classList.add("oculto");
    return;
  }
  const clave = [primero.name, primero.size, primero.lastModified].join("|");
  if (vistazo.clave !== clave) {
    vistazo = { clave, casilla: null, hasta: null };
    const formulario = new FormData();
    formulario.append("pdf", primero);
    try {
      // It runs in the background (the server stays free for the tables):
      // asked for again every half second until it's done.
      const { vistazo: numero } = await llamarApi("/api/casilla-problema", { method: "POST", body: formulario });
      let respuesta = { listo: false };
      while (!respuesta.listo && vistazo.clave === clave) {
        await new Promise((hecho) => setTimeout(hecho, 500));
        respuesta = await llamarApi(`/api/casilla-problema/${numero}`);
      }
      if (vistazo.clave === clave) Object.assign(vistazo, { casilla: respuesta.casilla, hasta: respuesta.hasta });
    } catch {
      if (vistazo.clave === clave) vistazo.casilla = true; // unknown: say nothing
    }
  }
  const sinCasilla = separarProblemas() && vistazo.clave === clave && vistazo.casilla === false;
  nota.textContent = sinCasilla
    ? "No se ve una casilla de problema en las hojas de respuesta: Aurora buscará el número al principio de cada respuesta, y habrá más hojas que revisar."
    : "";
  nota.classList.toggle("oculto", !sinCasilla);
}

// «Definir los problemas…»: the editor; what it gives is kept for the run
// (another group of the same exam keeps it), not a setting.
export function configurarProblemas() {
  document.getElementById("btn-definir-problemas").addEventListener("click", () =>
    abrirEditorProblemas({
      conjunto: estado.problemasDefinidos,
      hasta: vistazo.hasta,
      vacioPermitido: true,
      alAceptar: (conjunto) => {
        estado.problemasDefinidos = conjunto;
        document.getElementById("resumen-problemas").textContent = describirProblemas(conjunto);
        alCambiar();
      },
    }),
  );
}

// "Más opciones" (Apple's progressive
// disclosure): the originals, other sheets, model words and cleaning,
// folded under the tables. Its title says what's set inside, and it opens
// by itself whenever something is (kept across "Volver a la pantalla principal" and,
// for the cleaning, a reload), so nothing set is ever hidden; the user
// opening it is kept in the browser while the app runs.
export function actualizarMasOpciones() {
  const partes = [];
  const n = estado.originales.length;
  if (n) partes.push(n === 1 ? "1 original" : `${n} originales`);
  if (estado.extras.length) partes.push(`${estado.extras.length} ${estado.extras.length === 1 ? "hoja" : "hojas"}`);
  if (estado.palabrasModelo.length) partes.push(estado.palabrasModelo.join(", "));
  if (document.getElementById("check-quitar-enunciado").checked) partes.push("limpiar el enunciado");
  if (document.getElementById("check-quitar-hojas").checked) partes.push("quitar caras en blanco");
  if (separacion() === "enunciado") partes.push("enunciado aparte");
  if (separarProblemas()) partes.push("cada problema aparte");
  document.getElementById("resumen-mas-opciones").textContent = partes.length ? `· ${partes.join(" · ")}` : "";
  if (partes.length) document.getElementById("mas-opciones").open = true;
  alCambiar();
}

function aplicarMasOpciones() {
  const plegable = document.getElementById("mas-opciones");
  const guardado = leer(CLAVES.masOpciones);
  plegable.open = guardado === null ? estado.fabrica.mas_opciones_abierto : guardado === "1";
  actualizarMasOpciones(); // open anyway when something inside is set
}

export function configurarMasOpciones() {
  const plegable = document.getElementById("mas-opciones");
  aplicarMasOpciones();
  plegable.addEventListener("toggle", () => guardar(CLAVES.masOpciones, plegable.open ? "1" : "0"));
  actualizarMasOpciones();
}

// The review mode (upload screen's "Modo de revisión", solo-dudoso.js): a
// slider from no review to all, "moderada" by
// default ("completa" before), a setting like the cleaning options. The
// riskier steps say so in amber.
const NIVELES_REVISION = ["ninguna", "minima", "moderada", "completa"];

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
  const guardado = leer(CLAVES.modoRevision) ?? estado.fabrica.modo_revision;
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
    guardar(CLAVES.modoRevision, valor);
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
export function aplicarOpcionesGuardadas() {
  aplicarOpcionesPaginas();
  aplicarModoRevision(modoGuardado());
}

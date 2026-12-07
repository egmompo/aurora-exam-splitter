// Step 1, its options: the words that tell the models apart, the
// cleaning options, «Más opciones» and the review mode -- settings
// (configuracion.js) besides the files (subir.js). A change here can
// change what «Analizar» would analyse: subir.js hears of it through
// alCambiarOpciones (a callback from main.js, not an import: subir.js
// imports this module).

import { CLAVES, guardar, leer, leerObjeto } from "./configuracion.js";
import { ES_MAC, PALABRAS_SUGERIDAS, estado } from "./estado.js";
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

// The blank-pages options stay as the user left them: across "Volver a
// la pantalla principal" (the page isn't reloaded) and a reload -- a
// setting (configuracion.js: until the app closes).
export const CASILLAS_PAGINAS = ["check-quitar-enunciado", "check-quitar-hojas"];

// Each checkbox's factory setting.
const FABRICA_PAGINAS = { "check-quitar-enunciado": "limpiar_enunciado", "check-quitar-hojas": "quitar_caras_en_blanco" };

function aplicarOpcionesPaginas() {
  const guardadas = leerObjeto(CLAVES.opcionesPaginas);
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
      guardar(CLAVES.opcionesPaginas, Object.fromEntries(CASILLAS_PAGINAS.map((c) => [c, document.getElementById(c).checked])));
    });
  });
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
  let guardado = leer(CLAVES.modoRevision);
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

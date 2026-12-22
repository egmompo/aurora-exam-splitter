// Switching between the steps, and numbering them: only the ones this run
// goes through count (models, students and cleaning are each optional).

import { ocultarHud } from "./avisos.js";
import { alCambiarDePaso } from "./ayuda.js";
import { mostrarBotonDeshacer, ocultarDeshacer, vaciarDeshacer } from "./deshacer.js";
import { conNombres, estado, hayModelos } from "./estado.js";
import { actualizarBotonFinal } from "./ir-al-final.js";

function pasosDeEstaVez() {
  // Before the analysis, what the upload screen says so far: names with a
  // Moodle table loaded, cleaning with an option ticked; the models are
  // only known after it (from the plan on).
  const analizado = Boolean(estado.plan);
  const nombres = analizado ? conNombres() : Boolean(estado.archivos.moodle || estado.archivos.grupos);
  const limpieza = analizado
    ? estado.quitarPaginas
    : document.getElementById("check-quitar-enunciado").checked || document.getElementById("check-quitar-hojas").checked;
  const problemas = analizado ? estado.separarProblemas : document.getElementById("rango-separacion").value !== "0";
  return [
    "paso-subir",
    "paso-procesando",
    "paso-revision",
    // The models screen's own data loads when leaving the splits screen;
    // the plan already names the models found (two or more: that screen).
    ...(analizado && (hayModelos() || (estado.plan.modelos?.length ?? 0) >= 2) ? ["paso-modelos"] : []),
    ...(nombres ? ["paso-asignacion"] : []),
    ...(limpieza ? ["paso-blancas"] : []),
    ...(problemas ? ["paso-problemas"] : []),
    "paso-confirmar",
  ];
}

let pasoActual = null;

// The side list's names (the screens' titles are longer).
const NOMBRES = {
  "paso-subir": "Cargar",
  "paso-procesando": "Analizar",
  "paso-revision": "Cortes",
  "paso-modelos": "Modelos",
  "paso-asignacion": "Estudiantes",
  "paso-blancas": "Limpieza",
  "paso-problemas": "Problemas",
  "paso-confirmar": "Exportar",
};
// With the statement apart, the problems step only sorts printed from handwritten.
function nombreDePaso(id) {
  return id === "paso-problemas" && estado.enunciadoAparte ? "Enunciado" : NOMBRES[id];
}

// The room left of the screen for the list with names, and for numbers only.
const ANCHO_CON_NOMBRES = 210;
const ANCHO_SOLO_NUMEROS = 64;

export function mostrarPaso(idPaso) {
  // Each screen undoes only its own changes: arriving at another one
  // starts its undo history afresh.
  if (idPaso !== pasoActual) vaciarDeshacer();
  pasoActual = idPaso;
  document.querySelectorAll(".paso").forEach((el) => el.classList.add("oculto"));
  const paso = document.getElementById(idPaso);
  paso.classList.remove("oculto");
  rellenarListaPasos();
  // Each step starts at its top: otherwise the window kept the previous
  // step's scroll position, and the assign screen opened on an exam in the
  // middle of the list instead of the first one.
  window.scrollTo(0, 0);
  ocultarDeshacer();
  mostrarBotonDeshacer(["paso-revision", "paso-modelos", "paso-asignacion", "paso-blancas", "paso-problemas"].includes(idPaso));
  // The HUD lives outside .paso (position: fixed), so hide it when leaving for a step without exam cards. Not on the
  // review screens: their render functions run *before* mostrarPaso() and
  // have already filled the HUD with that screen's content.
  if (!["paso-revision", "paso-modelos", "paso-asignacion", "paso-problemas"].includes(idPaso)) {
    ocultarHud();
  }
  actualizarBotonFinal();
  alCambiarDePaso(idPaso);
}

// The side list: done (blue dot), current (highlighted), still to come
// (grey); this run's steps only (no models, no "Modelos").
export function rellenarListaPasos() {
  const pasos = pasosDeEstaVez();
  const actual = pasos.indexOf(pasoActual);
  const lista = document.getElementById("lista-pasos-items");
  lista.replaceChildren(
    ...pasos.map((id, i) => {
      const li = document.createElement("li");
      li.className = i < actual ? "hecho" : i === actual ? "actual" : "pendiente";
      if (i === actual) li.setAttribute("aria-current", "step");
      li.title = nombreDePaso(id);
      const numero = document.createElement("span");
      numero.className = "numero-paso";
      numero.textContent = String(i + 1);
      const nombre = document.createElement("span");
      nombre.className = "nombre-paso";
      nombre.textContent = nombreDePaso(id);
      li.append(numero, nombre);
      return li;
    }),
  );
  colocarListaPasos();
}

// Where the list goes: in the room left of the screen, at the HUD's height
// (fixed: in view on scrolling); numbers only when the names don't fit (the
// help panel open, a smaller window), gone when nothing fits -- then the
// titles carry the step's number instead.
// The gap between the screen's box and the floating boxes beside it: the
// steps list on the left, the HUD and the floating «Ayuda» on the right.
const SEPARACION = 20;
const ANCHO_HUD = 240; // .hud's 15rem

function colocarListaPasos() {
  const nav = document.getElementById("lista-pasos");
  const paso = document.getElementById(pasoActual);
  if (!paso) return;
  const caja = paso.getBoundingClientRect();
  colocarALaDerecha(caja);
  const hueco = caja.left;
  const modo = hueco >= ANCHO_CON_NOMBRES ? "nombres" : hueco >= ANCHO_SOLO_NUMEROS ? "numeros" : "ninguna";
  nav.classList.toggle("oculto", modo === "ninguna");
  nav.classList.toggle("solo-numeros", modo === "numeros");
  const pasos = pasosDeEstaVez();
  document.querySelectorAll(".paso h2[data-titulo]").forEach((titulo) => {
    const numero = pasos.indexOf(titulo.closest(".paso").id) + 1;
    titulo.textContent = modo === "ninguna" && numero > 0 ? `${numero}. ${titulo.dataset.titulo}` : titulo.dataset.titulo;
  });
  if (modo === "ninguna") return;
  // Its height is the HUD's (CSS): both floating boxes level, in view on
  // scrolling.
  nav.style.left = `${Math.max(8, hueco - (modo === "nombres" ? 170 + SEPARACION : 32 + SEPARACION))}px`;
}

// The HUD and the floating «Ayuda» mirror the steps list: left-aligned,
// SEPARACION right of the screen's box -- when the full HUD fits before the
// window's edge (or the help panel). Otherwise the CSS's places hold: by
// the window's right edge, collapsed to dots, or at the bottom.
function colocarALaDerecha(caja) {
  const panel = document.getElementById("panel-ayuda");
  const limite = panel.classList.contains("oculto")
    ? document.documentElement.clientWidth
    : panel.getBoundingClientRect().left;
  const izquierda = caja.right + SEPARACION;
  // Below 1400px the CSS collapses the HUD to dots by the window's edge.
  const cabe = limite - izquierda >= ANCHO_HUD + 8 && window.matchMedia("(min-width: 1400px)").matches;
  document.body.classList.toggle("flotantes-junto", cabe);
  if (cabe) document.body.style.setProperty("--izquierda-flotantes", `${izquierda}px`);
}

export function configurarListaPasos() {
  // The upload screen's choices change the steps to come.
  document.getElementById("paso-subir").addEventListener("change", () => pasoActual === "paso-subir" && rellenarListaPasos());
  window.addEventListener("resize", colocarListaPasos);
  // The help panel opening or closing moves the screen (the page makes
  // room): the page's width changes.
  new ResizeObserver(colocarListaPasos).observe(document.body);
}

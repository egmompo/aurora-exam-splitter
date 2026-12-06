// Information lists and the HUD of fixable issues (splits and assign screens).

import { comportamientoDesplazamiento } from "./estado.js";
import { icono } from "./iconos.js";

// ---------------------------------------------------------------------------
// Collapsible information lists (what the user can't fix in the app).
// Neutral, not amber: amber means "take a look at this card", and these
// aren't about a card -- one of them repeats a red HUD problem as a list.
// ---------------------------------------------------------------------------

const TEXTOS_AVISOS_COLAPSABLES = {
  sin_id_moodle: "Estudiantes sin ID de Moodle asociado (no se creará su carpeta)",
  // Informational, not alarming: usually correct (the student was absent),
  // sometimes a real mismatch (a reassignment moved them elsewhere) -- a
  // collapsible list rather than a per-card badge.
  sin_examen: "Estudiantes de Moodle sin examen asignado (no presentados)",
};

// The box's title, by what it holds (both lists: a title naming both).
const TITULOS_CAJA = {
  sin_id_moodle: "Estudiantes sin ID de Moodle",
  sin_examen: "Estudiantes sin examen",
};

// Shared by both the splits screen and the assignment screen, which each
// have their own avisos container (#avisos, #avisos-asignacion): a hidden
// .paso's contents never render, so the warnings panel has to be rendered
// once per visible screen rather than shared as a single DOM node.

// Which of these boxes the user opened, per container: the screens
// re-render often (every reassignment), and a box snapping shut under the
// user's eyes each time would be annoying.
const abiertos = new Set();

function detallesRecordados(clave, clase) {
  const detalles = document.createElement("details");
  detalles.className = clase;
  detalles.open = abiertos.has(clave);
  detalles.addEventListener("toggle", () => (detalles.open ? abiertos.add(clave) : abiertos.delete(clave)));
  return detalles;
}

// Everything about the students in ONE collapsed box (three or four stacked boxes pushed the exams down), each
// list a fold of its own inside.
export function renderizarAvisos(avisos, idContenedor, omitir = []) {
  const contenedor = document.getElementById(idContenedor);
  contenedor.innerHTML = "";
  const partes = [];

  for (const clave of Object.keys(TEXTOS_AVISOS_COLAPSABLES)) {
    if (omitir.includes(clave)) continue;
    const items = avisos[clave];
    if (!items || items.length === 0) continue;

    const detalles = detallesRecordados(`${idContenedor}:${clave}`, "info-anidada");
    const resumen = document.createElement("summary");
    resumen.textContent = `${TEXTOS_AVISOS_COLAPSABLES[clave]}: ${items.length}`;
    detalles.appendChild(resumen);
    const lista = document.createElement("ul");
    lista.className = "info-detalle";
    items.forEach((item) => {
      const li = document.createElement("li");
      li.textContent = item;
      lista.appendChild(li);
    });
    detalles.appendChild(lista);
    partes.push(detalles);
  }

  if (partes.length === 0) return;

  const caja = detallesRecordados(`${idContenedor}:caja`, "info-colapsable");
  const resumen = document.createElement("summary");
  // Named by what it holds, not "Información sobre los estudiantes".
  const presentes = Object.keys(TITULOS_CAJA).filter((c) => !omitir.includes(c) && avisos[c]?.length);
  resumen.textContent =
    presentes.length === 1
      ? `${TITULOS_CAJA[presentes[0]]} (${avisos[presentes[0]].length})`
      : "Estudiantes sin examen o sin ID de Moodle";
  caja.append(resumen, ...partes);
  contenedor.appendChild(caja);
}

// ---------------------------------------------------------------------------
// HUD: small fixed boxes (top right) listing what the user can fix on this
// screen, split by severity so red and amber never mix: "Problemas" (red,
// will cause a problem) and "Para revisar" (amber, may well be fine), plus
// the splits screen's live split count in its own box above them. Each
// box has a plain title (dot, name, total) and one row per kind with its
// count; clicking a row goes to the next card of that kind. Rows with
// nothing to go to ("cortes que faltan") are shown, not clickable.
// Callers pass mutually exclusive selectors (each card in one row only), so
// the counts add up. Information the user can't fix here (Moodle vs. order
// list) stays in the collapsible lists, not in the HUD. Fixed rather than
// in-flow, so it never shifts the grid as counts change.
// ---------------------------------------------------------------------------

// contador: { compacto (the collapsed HUD's: a count with its word, "6 cortes",
// never a bare number), texto, coincide (true/false, or null: nothing compared), titulo } or null (splits screen
// only). filas: [{ tipo: "error"|"aviso", numero, texto, selector?, titulo? }]
// -- rows with numero 0 are skipped.
export function actualizarHud({ contador = null, filas }) {
  const caja = document.getElementById("hud-contador");
  caja.classList.toggle("oculto", !contador);
  if (contador) {
    // Green / red only when something is compared (splits against the
    // list); a plain count (coincide: null) is neutral.
    const clase = contador.coincide === null ? "neutro" : contador.coincide ? "coincide" : "discrepante";
    caja.className = `hud-caja hud-contador ${clase}`;
    caja.title = contador.titulo || "";
    caja.replaceChildren(crearSpan("hud-texto", contador.texto), crearSpan("hud-num", contador.compacto));
  }
  const visibles = filas.filter((f) => f.numero > 0);
  const hayProblemas = pintarCaja("problemas", "Problemas", visibles.filter((f) => f.tipo === "error"));
  const hayAvisos = pintarCaja("revisar", "Para revisar", visibles.filter((f) => f.tipo === "aviso"));
  document.getElementById("hud").classList.toggle("oculto", !contador && !hayProblemas && !hayAvisos);
}

function crearSpan(clase, texto) {
  const span = document.createElement("span");
  span.className = clase;
  span.textContent = texto;
  return span;
}

// One severity box: a title (dot, name, total), then one row per kind.
// Returns whether it's shown.
function pintarCaja(id, nombre, filas) {
  const caja = document.getElementById(`hud-${id}`);
  caja.classList.toggle("oculto", filas.length === 0);
  if (filas.length === 0) return false;

  const total = filas.reduce((suma, f) => suma + f.numero, 0);
  const titulo = document.getElementById(`hud-titulo-${id}`);
  titulo.replaceChildren(crearSpan("hud-punto", ""), crearSpan("hud-texto", nombre), crearSpan("hud-num", total));

  const lista = document.getElementById(`hud-lista-${id}`);
  lista.replaceChildren(
    ...filas.map((fila) => {
      const boton = document.createElement("button");
      boton.type = "button";
      boton.className = "hud-fila";
      boton.title = fila.titulo || "";
      boton.disabled = !fila.selector;
      boton.append(crearSpan("hud-num", fila.numero), crearSpan("hud-texto", fila.texto));
      if (fila.selector) {
        boton.insertAdjacentHTML("beforeend", icono("siguiente", "hud-flecha"));
        boton.addEventListener("click", () => irASiguiente(fila.selector));
      }
      const item = document.createElement("li");
      item.appendChild(boton);
      return item;
    })
  );
  return true;
}

export function ocultarHud() {
  document.getElementById("hud").classList.add("oculto");
}

// Scrolls to the next matching card, with a brief pulse. If the last card
// visited is in this list, it's the one after it (page order, wrapping);
// otherwise the first one below the middle of the screen. Position alone
// isn't enough: a card near the end of the page can't be scrolled to the
// middle, so "next below the middle" kept finding it again.
let ultimaVisitada = null;

export function irASiguiente(selector) {
  const tarjetas = [...document.querySelectorAll(selector)];
  if (tarjetas.length === 0) return;
  const indice = tarjetas.indexOf(ultimaVisitada);
  let siguiente;
  if (indice >= 0) {
    siguiente = tarjetas[(indice + 1) % tarjetas.length];
  } else {
    const mitad = window.innerHeight / 2;
    siguiente = tarjetas.find((el) => el.getBoundingClientRect().top > mitad) || tarjetas[0];
  }
  ultimaVisitada = siguiente;
  desplazarHasta(siguiente);
  siguiente.classList.remove("resaltado");
  void siguiente.offsetWidth; // restart the animation if it's the same card again
  siguiente.classList.add("resaltado");
}

// Smooth scroll to the card, then make sure it actually got there: once
// the scroll has settled, if the card isn't near the middle, finish the
// jump instantly. A smooth scroll can stop short -- a trackpad's inertial
// scrolling cancels it, and images loading on the way can move the target
// (a user saw jumps cover only part of the distance on a Mac).
export function desplazarHasta(elemento) {
  elemento.scrollIntoView({ behavior: comportamientoDesplazamiento(), block: "center" });
  let anterior = -1;
  let quietos = 0;
  let intentos = 0;
  const comprobar = () => {
    intentos += 1;
    quietos = Math.abs(window.scrollY - anterior) < 1 ? quietos + 1 : 0;
    anterior = window.scrollY;
    if (quietos < 2 && intentos < 30) {
      setTimeout(comprobar, 100);
      return;
    }
    const caja = elemento.getBoundingClientRect();
    if (Math.abs((caja.top + caja.bottom) / 2 - window.innerHeight / 2) > 60) {
      elemento.scrollIntoView({ block: "center" });
    }
  };
  setTimeout(comprobar, 150);
}

// "Why is this amber?" (proposal B3): an ⓘ on a
// card's warning line opens a small box beside it -- what the warning
// means and what to do -- with "Más en la ayuda" for the screen's panel.
// One box for the whole page, placed under (or above) the ⓘ pressed. Like
// a popover, it has no close button: a click elsewhere or Escape closes it.

import { abrirAyuda } from "./ayuda.js";
import { icono } from "./iconos.js";
import { EXPLICACIONES } from "./textos-ayuda.js";

let botonAbierto = null;

// Adds the ⓘ to a warning line (after textoConIcono). Its click never
// reaches the card (which may toggle a split or a page on click).
export function conExplicacion(linea, clave) {
  const texto = EXPLICACIONES[clave];
  if (!texto) return;
  const boton = document.createElement("button");
  boton.type = "button";
  boton.className = "btn-explicar";
  boton.setAttribute("aria-label", `Qué significa: ${texto.titulo}`);
  boton.setAttribute("aria-haspopup", "dialog");
  boton.setAttribute("aria-expanded", "false");
  boton.title = "Qué significa y qué hacer";
  boton.innerHTML = icono("info", "");
  boton.addEventListener("click", (ev) => {
    ev.stopPropagation();
    if (botonAbierto === boton) cerrarExplicacion();
    else abrirExplicacion(boton, clave);
  });
  // At the end, glued to the last word so it never wraps alone: the
  // warning starts with its reason's icon (textoConIcono) and ends with its ⓘ.
  const ultimo = [...linea.childNodes].reverse().find((n) => n.nodeType === Node.TEXT_NODE && n.textContent.trim());
  if (!ultimo) {
    (linea.querySelector(".sin-salto") ?? linea).append(boton); // one word: it's in the icon's start
    return;
  }
  const palabras = ultimo.textContent.trimEnd();
  const corte = palabras.lastIndexOf(" ") + 1;
  const final = document.createElement("span");
  final.className = "sin-salto";
  final.append(palabras.slice(corte), boton);
  ultimo.replaceWith(palabras.slice(0, corte), final);
}

function abrirExplicacion(boton, clave) {
  cerrarExplicacion();
  const texto = EXPLICACIONES[clave];
  const caja = document.getElementById("explicacion");
  document.getElementById("explicacion-titulo").textContent = texto.titulo;
  document.getElementById("explicacion-que").textContent = texto.que;
  document.getElementById("explicacion-hacer").replaceChildren(
    ...texto.hacer.map((paso) => {
      const li = document.createElement("li");
      li.textContent = paso;
      return li;
    }),
  );
  caja.classList.remove("oculto");
  colocar(caja, boton);
  botonAbierto = boton;
  boton.setAttribute("aria-expanded", "true");
  caja.focus({ preventScroll: true }); // read out by screen readers; Tab reaches "Más en la ayuda"
}

// Under the ⓘ, inside the window; above it when there's no room below.
function colocar(caja, boton) {
  const r = boton.getBoundingClientRect();
  const margen = 8;
  const ancho = caja.offsetWidth;
  const alto = caja.offsetHeight;
  const izquierda = Math.min(Math.max(margen, r.left + r.width / 2 - ancho / 2), window.innerWidth - ancho - margen);
  const abajo = r.bottom + margen + alto <= window.innerHeight;
  caja.style.left = `${izquierda}px`;
  caja.style.top = `${abajo ? r.bottom + margen : Math.max(margen, r.top - margen - alto)}px`;
}

function cerrarExplicacion() {
  const caja = document.getElementById("explicacion");
  if (caja.classList.contains("oculto")) return;
  caja.classList.add("oculto");
  const boton = botonAbierto;
  botonAbierto = null;
  if (boton) {
    boton.setAttribute("aria-expanded", "false");
    if (boton.isConnected && (caja === document.activeElement || caja.contains(document.activeElement))) boton.focus({ preventScroll: true });
  }
}

export function configurarExplicaciones() {
  const caja = document.getElementById("explicacion");
  document.getElementById("btn-explicacion-mas").addEventListener("click", () => {
    cerrarExplicacion();
    abrirAyuda();
  });
  // A click elsewhere closes it.
  document.addEventListener("pointerdown", (ev) => {
    if (botonAbierto && !caja.contains(ev.target) && !botonAbierto.contains(ev.target)) cerrarExplicacion();
  });
  document.addEventListener("keydown", (ev) => {
    if (ev.key === "Escape" && botonAbierto && !document.querySelector("dialog[open]")) cerrarExplicacion();
  });
  // It follows its ⓘ while the page moves (images loading above shift it
  // too, and a box closing by itself would be confusing); once the ⓘ
  // leaves the window, or its card is rebuilt, it closes.
  const seguir = () => {
    if (!botonAbierto) return;
    const r = botonAbierto.getBoundingClientRect();
    if (!botonAbierto.isConnected || r.bottom < 0 || r.top > window.innerHeight) cerrarExplicacion();
    else colocar(caja, botonAbierto);
  };
  window.addEventListener("scroll", seguir, { passive: true });
  window.addEventListener("resize", seguir);
}

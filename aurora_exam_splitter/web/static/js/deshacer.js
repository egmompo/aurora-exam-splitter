// Undoing changes on the review screens -- split edits, models, students,
// cleaning -- with the bottom-left notice after each one, and a permanent
// round "Deshacer" button there for when the notice has gone (disabled
// with nothing to undo). Each change is numbered by the server, which kept
// a copy of everything it could change; undoing puts that copy back
// (POST /api/deshacer) -- ambers and confirmations as they were (undoing by the opposite action left them settled). ⌘Z (Ctrl+Z
// elsewhere) undoes too, wherever the round button shows -- except in a text box, which keeps its own undo.

import { estado, llamarApi } from "./estado.js";
import { icono } from "./iconos.js";
import { avisar } from "./dialogo.js";

const DURACION_AVISO = 15000; // ms the notice stays (it was 10 s: easy to miss)

// [{ texto, numero, alDeshacer }]: undone newest first. Emptied when a
// screen starts (each screen undoes its own changes).
const historial = [];

let temporizadorAviso = null;

const ES_MAC = /Mac|iPhone|iPad/.test(navigator.platform || navigator.userAgent);
const ATAJO = ES_MAC ? "⌘Z" : "Ctrl+Z";

function actualizarBoton() {
  const boton = document.getElementById("btn-historial-deshacer");
  if (!boton) return;
  const n = historial.length;
  boton.disabled = n === 0;
  boton.title = n === 0 ? "Nada que deshacer" : `Deshacer (${ATAJO}): ${historial[n - 1].texto}`;
  boton.setAttribute("aria-label", n === 0 ? "Nada que deshacer" : "Deshacer el último cambio");
}

// Hides the notice only (leaving a step): the history stays.
export function ocultarDeshacer() {
  clearTimeout(temporizadorAviso);
  document.getElementById("aviso-deshacer")?.classList.add("oculto");
}

// The round button shows on the splits and assign screens.
export function mostrarBotonDeshacer(visible) {
  document.getElementById("btn-historial-deshacer")?.classList.toggle("oculto", !visible);
  actualizarBoton();
}

export function vaciarDeshacer() {
  historial.length = 0;
  ocultarDeshacer();
  actualizarBoton();
}

// A change just made: `numero` the server's (its response's "deshacer"),
// `alDeshacer` redraws the screen once the copy is back.
export function mostrarDeshacer(texto, numero, alDeshacer) {
  if (numero === undefined || numero === null) return;
  historial.push({ texto, numero, alDeshacer });
  clearTimeout(temporizadorAviso);
  document.getElementById("aviso-deshacer-texto").textContent = texto;
  document.getElementById("aviso-deshacer").classList.remove("oculto");
  temporizadorAviso = setTimeout(ocultarDeshacer, DURACION_AVISO);
  actualizarBoton();
}

export async function ejecutarDeshacer() {
  const entrada = historial.pop();
  ocultarDeshacer();
  actualizarBoton();
  if (!entrada) return;
  try {
    const respuesta = await llamarApi("/api/deshacer", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ id: entrada.numero }),
    });
    estado.plan = respuesta.plan;
    if (respuesta.aspecto_portada) estado.aspectoPortada = respuesta.aspecto_portada;
    await entrada.alDeshacer();
  } catch (error) {
    avisar(error.message);
  }
}

export function configurarDeshacer() {
  const boton = document.getElementById("btn-historial-deshacer");
  boton.innerHTML = icono("deshacer", "");
  boton.addEventListener("click", ejecutarDeshacer);
  document.getElementById("btn-deshacer").addEventListener("click", ejecutarDeshacer);
  document.addEventListener("keydown", (ev) => {
    if (ev.key.toLowerCase() !== "z" || ev.shiftKey || ev.altKey || !(ES_MAC ? ev.metaKey : ev.ctrlKey)) return;
    if (ev.target.closest?.("input, textarea, [contenteditable]")) return; // the box's own undo
    if (boton.classList.contains("oculto") || document.querySelector("dialog[open]")) return;
    ev.preventDefault();
    if (historial.length > 0) ejecutarDeshacer();
  });
  actualizarBoton();
}

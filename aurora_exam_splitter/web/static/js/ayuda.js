// In-app help (proposals B1 + B3):
// - an "Ayuda" button beside each screen's title opens a side panel with
//   what to do there, what's on the screen -- each with "Señálamelo",
//   which points at the matching cards -- shortcuts and frequent problems;
// - on the review screens, "Cómo funciona esta pantalla": three points,
//   open the first time the screen is shown, folded after (remembered).
// The texts are in textos-ayuda.js; the ⓘ on each warning, explicaciones.js.

import { desplazarHasta, irASiguiente } from "./avisos.js";
import { ES_MAC, comportamientoDesplazamiento } from "./estado.js";
import { icono } from "./iconos.js";
import { AYUDA } from "./textos-ayuda.js";

const CLAVE_COMO_FUNCIONA = "aurora-como-funciona";
// The keys by role (textos-ayuda.js), as this system calls them: Apple's
// Spanish keyboards and manuals say Retorno and Tabulador.
const TECLAS = ES_MAC ? { "mod+Z": "⌘Z", tab: "Tabulador", intro: "Retorno" } : { "mod+Z": "Ctrl+Z", tab: "Tab", intro: "Intro" };
let pasoActual = null;
let senalando = null; // the selector being pointed at, or null

// ---------------------------------------------------------------------------
// Set-up: the buttons beside the titles, the folds, the keys
// ---------------------------------------------------------------------------

export function configurarAyuda() {
  pasoActual = document.querySelector(".paso:not(.oculto)")?.id ?? null;
  for (const [idPaso, ayuda] of Object.entries(AYUDA)) {
    const paso = document.getElementById(idPaso);
    const titulo = paso.querySelector("h2");
    // Beside the title, not inside it: mostrarPaso() rewrites the title's text.
    const cabecera = document.createElement("div");
    cabecera.className = "cabecera-paso";
    titulo.replaceWith(cabecera);
    const boton = document.createElement("button");
    boton.type = "button";
    boton.className = "btn-ayuda";
    boton.setAttribute("aria-controls", "panel-ayuda");
    boton.setAttribute("aria-expanded", "false");
    boton.innerHTML = `${icono("ayuda", "")}<span>Ayuda</span>`;
    boton.addEventListener("click", () => (panelAbierto() ? cerrarAyuda() : abrirAyuda()));
    cabecera.append(titulo, boton);
    if (ayuda.puntos) construirComoFunciona(paso, idPaso, ayuda.puntos);
  }
  document.getElementById("btn-cerrar-ayuda").innerHTML = icono("cerrar", "");
  document.getElementById("btn-cerrar-ayuda").addEventListener("click", cerrarAyuda);
  document.getElementById("btn-senalar-siguiente").addEventListener("click", () => senalando && irASiguiente(senalando));
  document.getElementById("btn-senalar-terminar").addEventListener("click", terminarSenalar);
  // Pointing ends with the next click anywhere else (usually on the card
  // pointed at: its own click then does what it always does).
  document.addEventListener("pointerdown", (ev) => {
    if (!senalando) return;
    if (ev.target.closest("#aviso-senalar, #panel-ayuda")) return;
    terminarSenalar();
  });
  document.addEventListener("keydown", (ev) => {
    if (ev.key !== "Escape" || document.querySelector("dialog[open]")) return;
    if (!document.getElementById("explicacion").classList.contains("oculto")) return; // the ⓘ box closes first
    if (senalando) terminarSenalar();
    else if (panelAbierto()) cerrarAyuda();
  });
}

// Called by mostrarPaso(): the panel follows the screen (or closes where
// there's no help), pointing stops, and the screen's fold opens the first
// time it's shown.
export function alCambiarDePaso(idPaso) {
  pasoActual = idPaso;
  terminarSenalar();
  if (panelAbierto()) {
    if (AYUDA[idPaso]) rellenarPanel(idPaso);
    else cerrarAyuda();
  }
  const pliegue = document.querySelector(`#${idPaso} .como-funciona`);
  if (pliegue) pliegue.open = estadoComoFunciona(idPaso) !== "plegada";
  marcarVisto(idPaso);
}

// ---------------------------------------------------------------------------
// "Cómo funciona esta pantalla"
// ---------------------------------------------------------------------------

function construirComoFunciona(paso, idPaso, puntos) {
  const pliegue = document.createElement("details");
  pliegue.className = "como-funciona";
  const resumen = document.createElement("summary");
  resumen.textContent = "Cómo funciona esta pantalla";
  const lista = document.createElement("ol");
  lista.append(
    ...puntos.map((punto) => {
      const li = document.createElement("li");
      li.append(...conIconoInfo(punto));
      return li;
    }),
  );
  pliegue.append(resumen, lista);
  // Only the user's own toggles are remembered (opening it by code fires
  // "toggle" too, so compare with what was set).
  pliegue.addEventListener("toggle", () => {
    if (pliegue.dataset.porCodigo === String(pliegue.open)) return;
    pliegue.dataset.porCodigo = String(pliegue.open);
    guardarComoFunciona(idPaso, pliegue.open ? "abierta" : "plegada");
  });
  paso.querySelector(".cabecera-paso").after(pliegue);
}

function leerComoFunciona() {
  try {
    return JSON.parse(localStorage.getItem(CLAVE_COMO_FUNCIONA)) || {};
  } catch {
    return {};
  }
}

function guardarComoFunciona(idPaso, valor) {
  const guardado = leerComoFunciona();
  guardado[idPaso] = valor;
  try {
    localStorage.setItem(CLAVE_COMO_FUNCIONA, JSON.stringify(guardado));
  } catch {
    // Not remembered: it opens again next time, which is harmless.
  }
}

// Open the first time ("nueva"), folded after, unless the user left it open.
function estadoComoFunciona(idPaso) {
  const valor = leerComoFunciona()[idPaso];
  if (valor === undefined) return "nueva";
  return valor === "abierta" ? "abierta" : "plegada";
}

function marcarVisto(idPaso) {
  const pliegue = document.querySelector(`#${idPaso} .como-funciona`);
  if (!pliegue) return;
  pliegue.dataset.porCodigo = String(pliegue.open);
  if (estadoComoFunciona(idPaso) === "nueva") guardarComoFunciona(idPaso, "vista");
}

// ---------------------------------------------------------------------------
// The panel
// ---------------------------------------------------------------------------

function panelAbierto() {
  return !document.getElementById("panel-ayuda").classList.contains("oculto");
}

export function abrirAyuda() {
  if (!AYUDA[pasoActual]) return;
  rellenarPanel(pasoActual);
  document.getElementById("panel-ayuda").classList.remove("oculto");
  document.body.classList.add("ayuda-abierta");
  document.querySelectorAll(".btn-ayuda").forEach((b) => b.setAttribute("aria-expanded", "true"));
  document.getElementById("titulo-ayuda").focus({ preventScroll: true });
}

export function cerrarAyuda() {
  const panel = document.getElementById("panel-ayuda");
  if (panel.classList.contains("oculto")) return;
  const tenia = panel.contains(document.activeElement);
  panel.classList.add("oculto");
  document.body.classList.remove("ayuda-abierta");
  document.querySelectorAll(".btn-ayuda").forEach((b) => b.setAttribute("aria-expanded", "false"));
  if (tenia) document.querySelector(`#${pasoActual} .btn-ayuda`)?.focus({ preventScroll: true });
}

function visibles(selector) {
  return [...document.querySelectorAll(selector)].filter((el) => el.getClientRects().length > 0);
}

function rellenarPanel(idPaso) {
  const ayuda = AYUDA[idPaso];
  const titulo = document.querySelector(`#${idPaso} h2`);
  document.getElementById("titulo-ayuda").textContent = `Ayuda · ${titulo.dataset.titulo || titulo.textContent.replace(/^\d+\.\s*/, "")}`;
  const partes = [parrafo(ayuda.queHacer, "ayuda-que-hacer")];

  if (ayuda.elementos.length > 0) {
    const lista = document.createElement("ul");
    lista.className = "ayuda-elementos";
    for (const elemento of ayuda.elementos) lista.appendChild(filaElemento(elemento));
    partes.push(seccion("En esta pantalla", lista));
  }
  if (ayuda.atajos.length > 0) {
    const lista = document.createElement("ul");
    lista.className = "ayuda-atajos";
    for (const atajo of ayuda.atajos) {
      const li = document.createElement("li");
      atajo.teclas.forEach((tecla) => {
        const kbd = document.createElement("kbd");
        kbd.textContent = TECLAS[tecla] ?? tecla;
        li.append(kbd, " ");
      });
      li.append(atajo.texto);
      lista.appendChild(li);
    }
    partes.push(seccion("Atajos", lista));
  }
  if (ayuda.problemas.length > 0) {
    const caja = document.createElement("div");
    for (const { pregunta, respuesta } of ayuda.problemas) {
      const pliegue = document.createElement("details");
      pliegue.className = "ayuda-problema";
      const resumen = document.createElement("summary");
      resumen.textContent = pregunta;
      pliegue.append(resumen, parrafo(respuesta));
      caja.appendChild(pliegue);
    }
    partes.push(seccion("Problemas frecuentes", caja));
  }
  document.getElementById("contenido-ayuda").replaceChildren(...partes);
}

function filaElemento({ muestra, texto, nombre, selector }) {
  const li = document.createElement("li");
  const ejemplo = document.createElement("span");
  ejemplo.className = `ayuda-muestra muestra-${muestra}`;
  ejemplo.setAttribute("aria-hidden", "true");
  if (muestra === "corte") ejemplo.textContent = "Corte";
  else if (muestra === "interruptor") ejemplo.innerHTML = "<span></span><span></span>"; // its blue and red halves
  else if (muestra !== "aviso" && muestra !== "error") ejemplo.innerHTML = icono(muestra, "");
  // The words before the first colon in bold ("Tabla de grupos
  // (opcional)", "Ámbar"), the button under the text: the text keeps the
  // panel's width.
  const cuerpo = document.createElement("div");
  cuerpo.className = "ayuda-cuerpo";
  const descripcion = document.createElement("p");
  descripcion.className = "ayuda-descripcion";
  const dosPuntos = texto.indexOf(": ");
  if (dosPuntos > 0) {
    const fuerte = document.createElement("strong");
    fuerte.textContent = texto.slice(0, dosPuntos);
    descripcion.append(fuerte, texto.slice(dosPuntos));
  } else {
    descripcion.textContent = texto;
  }
  cuerpo.appendChild(descripcion);
  li.append(ejemplo, cuerpo);
  if (selector) {
    const hay = visibles(selector).length;
    if (hay === 0) {
      cuerpo.appendChild(Object.assign(document.createElement("span"), { className: "ayuda-ninguno", textContent: "Ahora no hay" }));
    } else {
      const boton = document.createElement("button");
      boton.type = "button";
      boton.className = "btn-secundario btn-pequeno btn-senalar";
      boton.textContent = "Señálamelo";
      boton.title = hay > 1 ? `Señala los ${hay} en la pantalla` : "Señálalo en la pantalla";
      boton.addEventListener("click", () => senalar(selector, nombre));
      cuerpo.appendChild(boton);
    }
  }
  return li;
}

// A text's "ⓘ" as the info icon the cards show (a font's ⓘ differs per
// system, and screen readers spell it out), named for screen readers.
function conIconoInfo(texto) {
  const partes = texto.split("ⓘ");
  const nodos = [partes[0]];
  for (const parte of partes.slice(1)) {
    const marca = document.createElement("span");
    marca.className = "icono-en-texto";
    marca.setAttribute("role", "img");
    marca.setAttribute("aria-label", "botón de información");
    marca.innerHTML = icono("info", "");
    nodos.push(marca, parte);
  }
  return nodos;
}

function seccion(nombre, contenido) {
  const s = document.createElement("section");
  s.className = "ayuda-seccion";
  const h = document.createElement("h3");
  h.textContent = nombre;
  s.append(h, contenido);
  return s;
}

function parrafo(texto, clase = "") {
  const p = document.createElement("p");
  if (clase) p.className = clase;
  p.textContent = texto;
  return p;
}

// ---------------------------------------------------------------------------
// "Señálamelo": everything else on the screen dims, the matching things get
// a blue ring, and the first one comes into view
// ---------------------------------------------------------------------------

function senalar(selector, nombre) {
  terminarSenalar();
  const elementos = visibles(selector);
  if (elementos.length === 0) return;
  senalando = selector;
  document.body.classList.add("senalando");
  elementos.forEach((el) => {
    el.classList.add("senalada");
    if (getComputedStyle(el).position === "static") el.classList.add("senalada-elevada");
  });
  // A narrow window: the panel covers the screen, so it steps aside.
  if (window.matchMedia("(max-width: 760px)").matches) cerrarAyuda();
  const fijo = getComputedStyle(elementos[0]).position === "fixed";
  // All of them fit on the screen at once (the two Moodle tables, side by
  // side): shown together, no "Siguiente". Else, the first one, and
  // "Siguiente" through the rest.
  const cajas = elementos.map((el) => el.getBoundingClientRect());
  const arriba = Math.min(...cajas.map((c) => c.top));
  const abajo = Math.max(...cajas.map((c) => c.bottom));
  const caben = abajo - arriba <= window.innerHeight - 160;
  if (!fijo && caben) {
    if (arriba < 80 || abajo > window.innerHeight - 80) {
      window.scrollTo({ top: window.scrollY + (arriba + abajo) / 2 - window.innerHeight / 2, behavior: comportamientoDesplazamiento() });
    }
  } else if (!fijo) {
    desplazarHasta(elementos[0]);
  }
  document.getElementById("texto-senalar").textContent =
    elementos.length === 1 ? `Señalando ${nombre}` : `Señalando ${nombre} (${elementos.length})`;
  document.getElementById("btn-senalar-siguiente").classList.toggle("oculto", elementos.length < 2 || fijo || caben);
  document.getElementById("aviso-senalar").classList.remove("oculto");
}

export function terminarSenalar() {
  if (!senalando) return;
  senalando = null;
  document.body.classList.remove("senalando");
  document.querySelectorAll(".senalada").forEach((el) => el.classList.remove("senalada", "senalada-elevada"));
  document.getElementById("aviso-senalar").classList.add("oculto");
}

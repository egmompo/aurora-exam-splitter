// In-app help (proposals B1 + B3):
// - the "Ayuda" button in the header (F1 on Windows and Linux; no key on a
//   Mac, where ⌘? belongs to the browser's Help menu) opens a side panel with
//   what to do there, what's on the screen -- each with "Señálamelo",
//   which points at the matching cards -- shortcuts and frequent problems;
// - on the review screens, "Cómo funciona esta pantalla": three points,
//   open the first time the screen is shown, folded after (kept while the app runs);
// - the Moodle guides (GUIAS): screenshots with numbered steps, in the same
//   panel, opened by any button with data-guia and from the panels that
//   list them.
// The texts are in textos-ayuda.js; the ⓘ on each warning, explicaciones.js.

import { desplazarHasta, irASiguiente } from "./avisos.js";
import { ES_MAC, comportamientoDesplazamiento } from "./estado.js";
import { icono } from "./iconos.js";
import { abrirImagen } from "./visor.js";
import { AYUDA, GUIAS } from "./textos-ayuda.js";
import { CLAVES, guardar, leerObjeto } from "./configuracion.js";

// The keys by role (textos-ayuda.js), as this system calls them: Apple's
// Spanish keyboards and manuals say Retorno and Tabulador.
const TECLAS = ES_MAC
  ? { "mod+Z": "⌘Z", tab: "Tabulador", intro: "Retorno", "mayus+intro": "⇧ Retorno" }
  : { "mod+Z": "Ctrl+Z", tab: "Tab", intro: "Intro", "mayus+intro": "Mayús+Intro" };
let pasoActual = null;
let senalando = null; // the selector being pointed at, or null
let resaltando = null; // the selector highlighted while its name is hovered, or null

// ---------------------------------------------------------------------------
// Set-up: the header's button, the folds, the keys
// ---------------------------------------------------------------------------

export function configurarAyuda() {
  pasoActual = document.querySelector(".paso:not(.oculto)")?.id ?? null;
  // One button, in the header, for whichever screen is showing (a fixed
  // place, as help is on a Mac); over a guide, it brings back the
  // screen's help instead of closing.
  const boton = document.getElementById("btn-ayuda");
  boton.innerHTML = `${icono("ayuda", "")}<span>Ayuda</span>`;
  boton.title = ES_MAC ? "Ayuda de esta pantalla" : "Ayuda de esta pantalla (F1)";
  boton.addEventListener("click", alternarAyuda);
  boton.disabled = !AYUDA[pasoActual];
  // Its floating copy, once the header has scrolled away (long pages).
  const flotante = document.getElementById("btn-ayuda-flotante");
  flotante.innerHTML = boton.innerHTML;
  flotante.title = boton.title;
  flotante.addEventListener("click", alternarAyuda);
  new IntersectionObserver(([entrada]) => {
    cabeceraVisible = entrada.isIntersecting;
    actualizarFlotante();
  }).observe(document.querySelector("header"));
  for (const [idPaso, ayuda] of Object.entries(AYUDA)) {
    if (ayuda.puntos) construirComoFunciona(document.getElementById(idPaso), idPaso, ayuda.puntos);
  }
  // The guides' links in the page (under the tables' boxes, on the confirm
  // screen). Their click mustn't reach a drop box, which opens the file
  // picker.
  document.querySelectorAll("[data-guia]").forEach((boton) =>
    boton.addEventListener("click", (ev) => {
      ev.stopPropagation();
      abrirGuia(boton.dataset.guia);
    }),
  );
  let pendiente = false;
  const alMoverse = () => {
    if (pendiente || !panelAbierto()) return;
    pendiente = true;
    requestAnimationFrame(() => {
      pendiente = false;
      actualizarSenalables();
    });
  };
  window.addEventListener("scroll", alMoverse, { passive: true });
  window.addEventListener("resize", alMoverse);
  new ResizeObserver(alMoverse).observe(document.body);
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
  // F1, the help key on Windows and Linux. A Mac has none a page can use
  // (⌘? is the browser's Help menu, and "?" sits elsewhere on some keyboards).
  document.addEventListener("keydown", (ev) => {
    if (ES_MAC || ev.key !== "F1" || document.querySelector("dialog[open]") || !AYUDA[pasoActual]) return;
    ev.preventDefault();
    alternarAyuda();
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
function alternarAyuda() {
  if (panelAbierto() && !document.body.classList.contains("ayuda-guia")) cerrarAyuda();
  else abrirAyuda();
}

export function alCambiarDePaso(idPaso) {
  pasoActual = idPaso;
  quitarResalte();
  document.getElementById("btn-ayuda").disabled = !AYUDA[idPaso];
  actualizarFlotante();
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
  paso.querySelector("h2").after(pliegue);
}

function leerComoFunciona() {
  return leerObjeto(CLAVES.comoFunciona);
}

// Not kept (storage unavailable): it opens again next time, which is harmless.
function guardarComoFunciona(idPaso, valor) {
  guardar(CLAVES.comoFunciona, { ...leerComoFunciona(), [idPaso]: valor });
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

// The floating «Ayuda»: only while the header (and its own) is out of view,
// on a screen with help, and the panel closed.
let cabeceraVisible = true;

function actualizarFlotante() {
  document.getElementById("btn-ayuda-flotante")
    .classList.toggle("oculto", cabeceraVisible || panelAbierto() || !AYUDA[pasoActual]);
}

export function abrirAyuda() {
  if (!AYUDA[pasoActual]) return;
  rellenarPanel(pasoActual);
  mostrarPanel();
}

function mostrarPanel() {
  document.getElementById("panel-ayuda").classList.remove("oculto");
  document.body.classList.add("ayuda-abierta");
  document.getElementById("btn-ayuda").setAttribute("aria-expanded", "true");
  actualizarFlotante();
  document.getElementById("titulo-ayuda").focus({ preventScroll: true });
}

function cerrarAyuda() {
  const panel = document.getElementById("panel-ayuda");
  if (panel.classList.contains("oculto")) return;
  const tenia = panel.contains(document.activeElement);
  quitarResalte();
  panel.classList.add("oculto");
  document.body.classList.remove("ayuda-abierta", "ayuda-guia");
  document.getElementById("btn-ayuda").setAttribute("aria-expanded", "false");
  actualizarFlotante();
  // Focus back on the «Ayuda» in sight: the header's, or its floating copy.
  if (tenia) document.getElementById(cabeceraVisible ? "btn-ayuda" : "btn-ayuda-flotante").focus({ preventScroll: true });
}

function visibles(selector) {
  return [...document.querySelectorAll(selector)].filter((el) => el.getClientRects().length > 0);
}

function rellenarPanel(idPaso) {
  quitarResalte();
  document.body.classList.remove("ayuda-guia");
  document.getElementById("panel-ayuda").scrollTop = 0;
  const ayuda = AYUDA[idPaso];
  const titulo = document.querySelector(`#${idPaso} h2`);
  document.getElementById("titulo-ayuda").textContent = `Ayuda · ${titulo.dataset.titulo || titulo.textContent.replace(/^\d+\.\s*/, "")}`;
  const partes = [parrafo(ayuda.queHacer, "ayuda-que-hacer")];

  if (ayuda.elementos.length > 0) {
    const lista = document.createElement("ul");
    lista.className = "ayuda-elementos";
    // What this run's screen doesn't show (no groups: no ZIP options) has
    // no item: only things that can come and go ("Señálamelo"'s cards) say
    // "Ahora no hay".
    for (const elemento of ayuda.elementos) {
      const condicion = elemento.resaltar ?? elemento.mostrarSi;
      if (condicion && visibles(condicion).length === 0) continue;
      lista.appendChild(filaElemento(elemento));
    }
    if (lista.children.length > 0) partes.push(seccion("En esta pantalla", lista));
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
  actualizarSenalables();
}

function filaElemento({ muestra, texto, nombre, selector, resaltar, mostrarSi, guia }) {
  const li = document.createElement("li");
  // What it points at: the browser suite checks the panel follows the
  // screen's order.
  const apunta = selector ?? resaltar ?? mostrarSi;
  if (apunta) li.dataset.objetivo = apunta;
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
    // Hovering the name highlights the thing on the screen, as before
    // "Señálamelo" (which stays only for what's hard to find).
    const objetivo = selector ?? resaltar;
    if (objetivo) {
      fuerte.className = "ayuda-resaltable";
      fuerte.addEventListener("pointerenter", () => resaltarAlPasar(objetivo));
      fuerte.addEventListener("pointerleave", quitarResalte);
    }
  } else {
    descripcion.textContent = texto;
  }
  cuerpo.appendChild(descripcion);
  if (guia) cuerpo.appendChild(botonGuia(guia, GUIAS[guia].enlace));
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
  } else if (resaltar && dosPuntos > 0) {
    // One thing (a box, a bar, a button): hovering its name shows it, so
    // «Señálamelo» only while it's scrolled out of view
    // (actualizarSenalables) -- never for what's always on screen (the HUD,
    // the undo button).
    const boton = document.createElement("button");
    boton.type = "button";
    boton.className = "btn-secundario btn-pequeno btn-senalar oculto";
    boton.textContent = "Señálamelo";
    boton.title = "Señálalo en la pantalla";
    boton.dataset.siFuera = resaltar;
    boton.addEventListener("click", () => senalar(resaltar, nombre ?? texto.slice(0, dosPuntos)));
    cuerpo.appendChild(boton);
  }
  return li;
}

// The single things' «Señálamelo»: shown while every one of its matches is
// out of view, hidden once one is on screen (hovering the name then shows
// it). On scrolling, and when the page changes size (a fold opening).
function actualizarSenalables() {
  document.querySelectorAll("#panel-ayuda .btn-senalar[data-si-fuera]").forEach((boton) => {
    const elementos = visibles(boton.dataset.siFuera);
    const fuera = elementos.length > 0 && elementos.every((el) => {
      const caja = el.getBoundingClientRect();
      return caja.bottom <= 0 || caja.top >= window.innerHeight;
    });
    boton.classList.toggle("oculto", !fuera);
  });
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

// ---------------------------------------------------------------------------
// The Moodle guides: one screenshot per step, its actions numbered like the
// numbers drawn on it; a click on the picture enlarges it. The panel widens
// for them (the pictures are wide), and "Ayuda de esta pantalla" goes back.
// ---------------------------------------------------------------------------

function botonGuia(clave, texto) {
  const boton = document.createElement("button");
  boton.type = "button";
  boton.className = "btn-enlace";
  boton.textContent = texto;
  boton.addEventListener("click", () => abrirGuia(clave));
  return boton;
}

function abrirGuia(clave) {
  quitarResalte();
  const guia = GUIAS[clave];
  document.getElementById("titulo-ayuda").textContent = guia.titulo;
  const partes = [];
  if (AYUDA[pasoActual]) {
    const volver = document.createElement("button");
    volver.type = "button";
    volver.className = "btn-enlace guia-volver";
    volver.innerHTML = `${icono("anterior", "")}<span>Ayuda de esta pantalla</span>`;
    volver.addEventListener("click", () => {
      rellenarPanel(pasoActual);
      document.getElementById("titulo-ayuda").focus({ preventScroll: true });
    });
    partes.push(volver);
  }
  partes.push(parrafo(guia.intro, "ayuda-que-hacer"));
  const pasos = document.createElement("ol");
  pasos.className = "guia-pasos";
  for (const paso of guia.pasos) {
    const li = document.createElement("li");
    li.appendChild(parrafo(paso.texto, "guia-texto"));
    const ampliar = document.createElement("button");
    ampliar.type = "button";
    ampliar.className = "guia-imagen";
    ampliar.title = "Ampliar";
    const img = document.createElement("img");
    img.src = `/static/ayuda/${paso.imagen}.webp`;
    img.alt = `Moodle: ${paso.texto.replace(/:$/, "")}`;
    ampliar.appendChild(img);
    ampliar.addEventListener("click", () => abrirImagen({ src: img.src, titulo: `${guia.titulo}: ${paso.texto.replace(/:$/, "")}` }));
    li.appendChild(ampliar);
    const acciones = document.createElement("ol");
    acciones.className = "guia-acciones";
    for (const accion of paso.acciones) {
      const a = document.createElement("li");
      a.textContent = accion;
      acciones.appendChild(a);
    }
    li.appendChild(acciones);
    if (paso.cierre) li.appendChild(parrafo(paso.cierre, "guia-texto"));
    pasos.appendChild(li);
  }
  partes.push(pasos);
  if (guia.nota) partes.push(parrafo(guia.nota, "nota-ayuda"));
  document.getElementById("contenido-ayuda").replaceChildren(...partes);
  document.getElementById("panel-ayuda").scrollTop = 0;
  document.body.classList.add("ayuda-guia");
  mostrarPanel();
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

// Hovering an item's name: the same veil and ring, while the pointer
// stays, with no scrolling and no notice (what's out of view isn't shown).
function resaltarAlPasar(selector) {
  if (senalando) return;
  quitarResalte();
  const elementos = visibles(selector);
  if (elementos.length === 0) return;
  resaltando = selector;
  marcar(elementos);
}

function quitarResalte() {
  if (!resaltando) return;
  resaltando = null;
  if (!senalando) desmarcar();
}

function marcar(elementos) {
  document.body.classList.add("senalando");
  elementos.forEach((el) => {
    el.classList.add("senalada");
    if (getComputedStyle(el).position === "static") el.classList.add("senalada-elevada");
  });
}

function desmarcar() {
  document.body.classList.remove("senalando");
  document.querySelectorAll(".senalada").forEach((el) => el.classList.remove("senalada", "senalada-elevada"));
}

function senalar(selector, nombre) {
  quitarResalte();
  terminarSenalar();
  const elementos = visibles(selector);
  if (elementos.length === 0) return;
  senalando = selector;
  marcar(elementos);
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

function terminarSenalar() {
  if (!senalando) return;
  senalando = null;
  desmarcar();
  document.getElementById("aviso-senalar").classList.add("oculto");
}

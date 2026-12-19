// Step 2 -- progress polling: one row and bar per step, simulated in-between
// pages and time left.

import { vaciarDeshacer } from "./deshacer.js";
import { estado, llamarApi } from "./estado.js";
import { icono } from "./iconos.js";
import { mostrarPaso } from "./pasos.js";
import { renderizarRevision } from "./revision.js";

let intervaloProgreso = null;

// What to do once the analysis is done: by default the splits screen;
// main.js sets it (the review modes may skip that screen).
let alTerminar = () => {
  renderizarRevision();
  mostrarPaso("paso-revision");
};

export function configurarProcesando(opciones) {
  alTerminar = opciones.alTerminar;
}

let intervaloAnimacionProgreso = null;

// ---------------------------------------------------------------------------
// Paso 2: procesando (sondeo de progreso)
// ---------------------------------------------------------------------------

// The analysis's steps, one row each with its own bar, all listed from the
// start: grey while waiting, blue while running, green once done. Which
// ones run (POST /api/subir's "etapas"): finding the covers always (the
// same pass reads the names' lines too) and scoring those lines against
// every Moodle name, always; with the exam's originals or a
// cleaning option, measuring every page -- matched to the originals and/or
// scored for blank pages, so its title says which.
function tituloEtapa(etapa, { conOriginales, quitarPaginas }) {
  if (etapa === "ocr") return "Buscar las portadas";
  if (etapa === "nombres") return "Leer los nombres escritos";
  if (etapa === "problemas") return "Leer los problemas";
  if (conOriginales && quitarPaginas) return "Comparar con los originales y buscar las páginas en blanco";
  return conOriginales ? "Comparar con los originales" : "Buscar las páginas en blanco";
}

const DETALLE_ETAPA = {
  ocr: (actual, total) => (total > 0 ? `página ${actual} de ${total}` : "preparando…"),
  nombres: (actual, total) => `${actual} de ${total} páginas`,
  problemas: (actual, total) => `${actual} de ${total} páginas`,
  paginas: (actual, total) => `${Math.round((actual / Math.max(total, 1)) * 100)} %`,
};

const ICONO_ESTADO = { pendiente: "pendiente", activa: "enCurso", hecha: "hecho" };

let filasEtapa = []; // [{etapa, fila, icono, detalle, restante, relleno}]

export function prepararEtapas(etapas, opciones) {
  const lista = document.getElementById("etapas-progreso");
  lista.replaceChildren();
  filasEtapa = etapas.map((etapa) => {
    const fila = document.createElement("li");
    fila.className = "etapa";
    fila.innerHTML =
      '<div class="fila-progreso"><p><span class="etapa-icono"></span><span class="etapa-titulo"></span>' +
      '<span class="etapa-detalle"></span></p><p class="tiempo-restante"></p></div>' +
      '<div class="barra-progreso"><div class="barra-progreso-relleno"></div></div>';
    fila.querySelector(".etapa-titulo").textContent = tituloEtapa(etapa, opciones);
    // A progress bar a screen reader can read: its stage and how far.
    const barra = fila.querySelector(".barra-progreso");
    barra.setAttribute("role", "progressbar");
    barra.setAttribute("aria-label", tituloEtapa(etapa, opciones));
    barra.setAttribute("aria-valuemin", "0");
    barra.setAttribute("aria-valuemax", "100");
    barra.setAttribute("aria-valuenow", "0");
    lista.appendChild(fila);
    return {
      etapa,
      fila,
      icono: fila.querySelector(".etapa-icono"),
      detalle: fila.querySelector(".etapa-detalle"),
      restante: fila.querySelector(".tiempo-restante"),
      relleno: fila.querySelector(".barra-progreso-relleno"),
    };
  });
  marcarEtapaActiva(etapas[0]);
}

// Every row before `etapa` done, `etapa` running, the rest waiting.
function marcarEtapaActiva(etapa) {
  const activa = filasEtapa.findIndex((f) => f.etapa === etapa);
  filasEtapa.forEach((f, i) => {
    const estadoFila = i < activa ? "hecha" : i === activa ? "activa" : "pendiente";
    if (f.fila.dataset.estado === estadoFila) return;
    f.fila.dataset.estado = estadoFila;
    f.fila.className = `etapa ${estadoFila}`;
    f.icono.innerHTML = icono(ICONO_ESTADO[estadoFila]);
    if (estadoFila !== "activa") {
      f.detalle.textContent = estadoFila === "hecha" ? " · hecho" : "";
      f.restante.textContent = "";
      f.relleno.style.width = estadoFila === "hecha" ? "100%" : "0%";
      f.relleno.parentElement.setAttribute("aria-valuenow", estadoFila === "hecha" ? "100" : "0");
    }
  });
}

function pintarFila(etapa, detalle, restante, fraccion) {
  const f = filasEtapa.find((x) => x.etapa === etapa);
  if (!f) return;
  f.detalle.textContent = ` · ${detalle}`;
  f.restante.textContent = restante;
  f.relleno.style.width = `${Math.min(fraccion, 1) * 100}%`;
  f.relleno.parentElement.setAttribute("aria-valuenow", String(Math.round(Math.min(fraccion, 1) * 100)));
}

// ---------------------------------------------------------------------------
// Time left (measured by replaying real stacks' per-page times). Per stage: the pace is the average time per unit (page read,
// page scored, work step) over the last 30 units, and each real step gives
// an estimate of the time left; the screen shows the HIGHEST of the last
// 10 estimates, each counted down by the time since it was made. Against
// the old pace (70 % old, 30 % last page): the same accuracy on average
// (+2 %), 90 % of the time within -5 %..+13 % instead of -16 %..+18 %, and
// the shown time going back up 7-10 s per minute instead of ~95 (the
// "fuzzy" sawtooth the user saw). Worded coarsely ("unos 3 min").
// ---------------------------------------------------------------------------

const MS_POR_PAGINA_ANALIZADA_INICIAL = 800; // measured OCR cost per analyzed page, before any is measured

const VENTANA_RITMO = 30; // units averaged for the pace
const VENTANA_ESTIMACIONES = 10; // estimates the shown maximum is taken over
const CALENTAMIENTO = 4; // first steps of a stage not measured: the engine warming up ran ~30 % slow
const MINIMO_PASOS = 3; // measured steps before any time is shown

// The later stages, before they start, as a share of the cover search's
// whole duration (measured on 04, 05 and 08 with the app: names 0.10-0.23,
// pages 0.18-0.26 -- the high end, so the total errs long).
// Problems: each page's box crop recognised, a few per cent of OCR's time.
const PARTE_DE_LA_BUSQUEDA = { nombres: 0.2, problemas: 0.05, paginas: 0.25 };

function nuevoEstimador(ahora, actual) {
  return { ritmos: [], estimaciones: [], ultimo: ahora, actual, inicio: ahora, pasos: 0, calentando: 0 };
}

// A real step: `unidades` units done since the last one, `restantes` left.
function registrarPaso(est, ahora, unidades, restantes) {
  if (unidades <= 0) return;
  if (est.calentando < CALENTAMIENTO) {
    est.calentando += 1;
    est.ultimo = ahora;
    return;
  }
  const ms = (ahora - est.ultimo) / unidades;
  for (let i = 0; i < Math.min(unidades, VENTANA_RITMO); i++) est.ritmos.push(ms);
  est.ritmos.splice(0, Math.max(0, est.ritmos.length - VENTANA_RITMO));
  est.ultimo = ahora;
  est.pasos += 1;
  est.estimaciones.push({ momento: ahora, ms: ritmo(est) * restantes });
  est.estimaciones.splice(0, Math.max(0, est.estimaciones.length - VENTANA_ESTIMACIONES));
}

// Before any unit is measured, the initial guess (only the bar's glide
// uses it then: no time is shown before MINIMO_PASOS steps). It used to
// sit in the average too, and made the first estimates ~50 % long.
function ritmo(est) {
  if (est.ritmos.length === 0) return MS_POR_PAGINA_ANALIZADA_INICIAL;
  return est.ritmos.reduce((a, b) => a + b, 0) / est.ritmos.length;
}

// The time left shown (ms), or null before enough steps.
function restanteMostrado(est, ahora) {
  if (est.pasos < MINIMO_PASOS || est.estimaciones.length === 0) return null;
  return Math.max(0, ...est.estimaciones.map((e) => e.ms - (ahora - e.momento)));
}

// "Tiempo restante: unos 3 min" -- coarse on purpose.
function textoRestante(ms, rotulo = "Tiempo restante") {
  if (ms === null) return "";
  const s = ms / 1000;
  const cuanto =
    s < 15 ? "unos segundos"
    : s < 60 ? "menos de 1 min"
    : s < 90 ? "algo más de 1 min"
    : `unos ${Math.round(s / 60)} min`;
  return `${rotulo}: ${cuanto}`;
}

// The cover search: real progress comes as odd page numbers (1, 3, 5 of
// all pages), so a unit is an analysed page, two physical ones.
let busqueda = null; // estimator, plus {real, total} for the bar's glide
let duracionBusqueda = null; // ms, once it's over (for the later stages' share)

function registrarProgresoReal(actual, total) {
  const ahora = performance.now();
  if (!busqueda) busqueda = { ...nuevoEstimador(ahora, 0), real: 0, total };
  busqueda.total = total;
  if (actual > busqueda.real) {
    const analizadas = (actual - busqueda.real) / 2;
    if (busqueda.real > 0) registrarPaso(busqueda, ahora, analizadas, Math.floor((total - actual) / 2));
    else busqueda.ultimo = ahora; // the first page includes setting up: not a pace
    busqueda.real = actual;
  }
}

// Once a stage after the search has started: which one and its estimator.
let etapaPosterior = null; // {etapa, actual, total, est}

// The whole analysis: this stage's time left plus the stages still to
// come, each as its share of the search's duration (elapsed + left while
// it runs).
function restanteTotal(ahora) {
  const etapas = filasEtapa.map((f) => f.etapa);
  let duracion = duracionBusqueda;
  let actual;
  if (etapaPosterior) {
    actual = restanteMostrado(etapaPosterior.est, ahora);
    // Its first steps: its expected share of the search, for what's left.
    const { etapa, actual: hecho, total } = etapaPosterior;
    if (actual === null && duracion !== null) {
      actual = (PARTE_DE_LA_BUSQUEDA[etapa] ?? 0) * duracion * (1 - hecho / Math.max(total, 1));
    }
  } else {
    actual = busqueda ? restanteMostrado(busqueda, ahora) : null;
    if (actual !== null) duracion = ahora - busqueda.inicio + actual;
  }
  if (actual === null || duracion === null) return null;
  const desde = etapas.indexOf(etapaPosterior ? etapaPosterior.etapa : "ocr") + 1;
  return etapas.slice(desde).reduce((suma, e) => suma + (PARTE_DE_LA_BUSQUEDA[e] ?? 0) * duracion, actual);
}

function pintarTotal(ahora) {
  const total = document.getElementById("tiempo-total");
  const ms = filasEtapa.length > 1 ? restanteTotal(ahora) : null; // one stage: its own line says it
  total.textContent = textoRestante(ms, "En total");
}

// Simulated in-between progress. Only odd pages are actually analyzed
// (the backend reports 1, 3, 5, ... of <all pages>), so on its own the
// display would sit still for a whole OCR step and then jump by 2. Instead,
// from the last real page and the measured pace:
//   - the text moves on to the in-between even page halfway through that
//     interval, and
//   - the bar glides continuously towards the next real page,
// but never reaches it -- capped just short of it until the backend
// actually reports it, so a slow or stuck page makes the display wait
// there too instead of running ahead of the real work. Purely cosmetic:
// nothing here affects detection.
const AVANCE_SIMULADO_MAXIMO = 0.95; // of the way to the next real page

function pintarProgreso() {
  const ahora = performance.now();
  pintarTotal(ahora);
  if (etapaPosterior) {
    const { etapa, actual, total, est } = etapaPosterior;
    marcarEtapaActiva(etapa);
    pintarFila(etapa, DETALLE_ETAPA[etapa](actual, total), textoRestante(restanteMostrado(est, ahora)), actual / Math.max(total, 1));
    return;
  }
  if (!busqueda || busqueda.total <= 0) {
    pintarFila("ocr", DETALLE_ETAPA.ocr(0, 0), "", 0);
    return;
  }
  const { real, total, ultimo } = busqueda;
  const avance = Math.min((ahora - ultimo) / ritmo(busqueda), AVANCE_SIMULADO_MAXIMO);
  const pagina = Math.min(real + (avance >= 0.5 ? 1 : 0), total);
  const posicion = Math.min(real + 2 * avance, total);
  pintarFila("ocr", DETALLE_ETAPA.ocr(pagina, total), textoRestante(restanteMostrado(busqueda, ahora)), posicion / total);
}

export function iniciarSondeoProgreso() {
  detenerSondeoProgreso();
  busqueda = null;
  duracionBusqueda = null;
  etapaPosterior = null;
  intervaloProgreso = setInterval(sondearProgreso, 400);
  intervaloAnimacionProgreso = setInterval(pintarProgreso, 100);
}

export function detenerSondeoProgreso() {
  if (intervaloProgreso !== null) {
    clearInterval(intervaloProgreso);
    intervaloProgreso = null;
  }
  if (intervaloAnimacionProgreso !== null) {
    clearInterval(intervaloAnimacionProgreso);
    intervaloAnimacionProgreso = null;
  }
}

async function sondearProgreso() {
  try {
    const respuesta = await llamarApi("/api/progreso");
    const { etapa, actual = 0, total = 0, mensaje: mensajeError } = respuesta.progreso;

    if (etapa === "ocr") {
      registrarProgresoReal(actual, total);
      pintarProgreso();
    } else if (etapa === "nombres" || etapa === "problemas" || etapa === "paginas") {
      const ahora = performance.now();
      if (duracionBusqueda === null) duracionBusqueda = busqueda ? ahora - busqueda.inicio : null;
      if (etapaPosterior?.etapa !== etapa) {
        etapaPosterior = { etapa, actual, total, est: nuevoEstimador(ahora, actual) };
      } else if (actual > etapaPosterior.actual) {
        registrarPaso(etapaPosterior.est, ahora, actual - etapaPosterior.actual, total - actual);
      }
      etapaPosterior.actual = actual;
      etapaPosterior.total = total;
      pintarProgreso();
    } else if (etapa === "listo") {
      detenerSondeoProgreso();
      const respuestaPlan = await llamarApi("/api/plan");
      estado.plan = respuestaPlan.plan;
      estado.generacion = respuestaPlan.generacion;
      estado.extensionesTinta = respuestaPlan.extensiones_tinta || {};
      estado.tamanoPagina = respuestaPlan.tamano_pagina;
      estado.aspectoPortada = respuestaPlan.aspecto_portada || {};
      estado.paginasGiradas = respuestaPlan.paginas_giradas || [];
      estado.hojasIntercambiadas = respuestaPlan.hojas_intercambiadas || [];
      estado.iniciosEscaneos = respuestaPlan.escaneos || [];
      estado.numPaginas = respuestaPlan.num_paginas || 0;
      estado.modoTarjeta.clear();
      estado.paginaVista.clear();
      vaciarDeshacer(); // a new detection: nothing to undo
      alTerminar();
    } else if (etapa === "error") {
      detenerSondeoProgreso();
      mostrarPaso("paso-subir");
      document.getElementById("mensaje-subir").textContent =
        mensajeError || "Fallo al detectar los exámenes.";
    }
  } catch (error) {
    detenerSondeoProgreso();
    mostrarPaso("paso-subir");
    document.getElementById("mensaje-subir").textContent = error.message;
  }
}

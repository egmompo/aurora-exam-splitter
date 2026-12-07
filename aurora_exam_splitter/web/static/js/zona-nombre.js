// Assign screen's name zone: drawing it, side trim, zoom frames, corner icon, blank-zone check.

import { estado, limitar, llamarApi } from "./estado.js";
import { icono } from "./iconos.js";

// ---------------------------------------------------------------------------
// Zona del nombre: the user drags a rectangle over any exam's header to
// mark where the name is handwritten. Every card keeps a fixed-size frame
// (same height zoomed or not), PROPORCION_MARCO as tall as the header crop
// (side margins trimmed): the rest of the header turned out to be
// irrelevant once the zone is known (2026-11-08). "Zoomed" is a CSS
// transform of the crop's image onto the name zone, capped at ZOOM_MAXIMO
// so some context stays visible; the full header is the same image shrunk
// to fit the frame. Drawing the zone uses a full-height frame (precision
// over a stable layout, and it's a temporary mode). Each card's corner
// icon shows and switches its state:
//   zoom     - zoomed into the name zone (magnifier −: show full header)
//   completa - full header (magnifier +: zoom in)
//   aviso    - amber: nothing written in the zone on this exam, so the full
//              header is shown (click to zoom in anyway)
// The zone is stored as fractions of the whole PAGE (x across its width, y
// down its height), so it survives a different side trim on another PDF and
// a different crop height. The crop shows at least the top 25% of the page
// and grows to fit the zone (a surnames field just below 25% was cut off,
// 2026-11-06), or on request ("Mostrar más cabecera").
// ---------------------------------------------------------------------------

// Set by main.js (configurarZonaNombre): redraws the assign screen. A
// callback rather than an import, because asignacion.js imports this module.
let redibujarAsignacion = () => {};

export function configurarZonaNombre({ redibujar }) {
  redibujarAsignacion = redibujar;
}

const CLAVE_ZONA_NOMBRE = "aurora.zonaNombrePagina";

// Until 2026-11: the zone in fractions of a fixed 25% header crop.
const CLAVE_ZONA_ANTIGUA = "aurora.zonaNombre";

const CLAVE_ALTO_CABECERA = "aurora.altoCabecera";

const ALTO_CABECERA_MINIMO = 0.25; // core/name_zone.py HEADER_FRACTION

const ALTO_CABECERA_MAXIMO = 0.6; // core/name_zone.py MAX_HEADER_FRACTION

const PASO_ALTO_CABECERA = 0.1; // "Mostrar más / menos cabecera"

const ESPACIO_BAJO_ZONA = 0.03; // crop room below the zone, page height

const ANCHO_MINIMO_ZONA = 0.02; // core/name_zone.py MIN_WIDTH

const ALTO_MINIMO_ZONA = 0.005; // core/name_zone.py MIN_HEIGHT

const MARGEN_ZONA_X = 0.02; // core/name_zone.py MARGIN_X (page width)

const MARGEN_ZONA_Y = 0.01; // core/name_zone.py MARGIN_Y (page height)

const MARGEN_RECORTE_LATERAL = 0.02; // padding around the shared ink extent

const ZOOM_MAXIMO = 2;

const PROPORCION_MARCO = 0.6; // card frame height / header crop height

// Corner icon per state (see the top of this file).
const ICONOS_VISTA = {
  zoom: icono("zoomMenos", ""),
  completa: icono("zoomMas", ""),
  aviso: icono("zonaVacia", ""),
};

const TITULOS_VISTA = {
  zoom: "Ver la cabecera completa",
  completa: "Ampliar la zona del nombre",
  aviso:
    "No se ve nada escrito en la zona del nombre de este examen: se muestra la cabecera completa. " +
    "Pulsa para ampliar la zona igualmente.",
};

function zonaValida(texto) {
  if (typeof texto !== "string") return false;
  const v = texto.split(",").map(Number);
  return (
    v.length === 4 &&
    v.every((n) => Number.isFinite(n) && n >= 0 && n <= 1) &&
    v[2] - v[0] >= ANCHO_MINIMO_ZONA &&
    v[3] - v[1] >= ALTO_MINIMO_ZONA
  );
}

// localStorage can be unavailable (private mode, blocked storage): the
// zone then just isn't remembered between sessions, nothing breaks.
export function leerZonaGuardada() {
  try {
    let valor = localStorage.getItem(CLAVE_ZONA_NOMBRE);
    const antigua = localStorage.getItem(CLAVE_ZONA_ANTIGUA);
    if (!valor && antigua) {
      // One-off conversion: header-crop fractions (fixed 25%) -> page fractions.
      const [x0, y0, x1, y1] = antigua.split(",").map(Number);
      valor = [x0, y0 * ALTO_CABECERA_MINIMO, x1, y1 * ALTO_CABECERA_MINIMO].map((v) => v.toFixed(4)).join(",");
      localStorage.removeItem(CLAVE_ZONA_ANTIGUA);
      if (zonaValida(valor)) localStorage.setItem(CLAVE_ZONA_NOMBRE, valor);
    }
    return zonaValida(valor) ? valor : null;
  } catch {
    return null;
  }
}

export function leerAltoCabeceraGuardado() {
  try {
    const valor = Number(localStorage.getItem(CLAVE_ALTO_CABECERA));
    return valor >= ALTO_CABECERA_MINIMO && valor <= ALTO_CABECERA_MAXIMO ? valor : ALTO_CABECERA_MINIMO;
  } catch {
    return ALTO_CABECERA_MINIMO;
  }
}

// How much of the page's top every card shows (page fraction, the same for
// all cards): what the user asked for, grown to fit the name zone with
// some room below it. Rounded so image URLs stay stable (cacheable).
function altoCabecera() {
  return Math.max(altoNecesario(), redondearAlto(estado.altoCabeceraPedido));
}

// The shortest crop possible right now: the default, grown to fit the zone.
function altoNecesario() {
  let alto = ALTO_CABECERA_MINIMO;
  if (estado.zonaNombre) {
    const y1 = Number(estado.zonaNombre.split(",")[3]);
    alto = Math.max(alto, y1 + MARGEN_ZONA_Y + ESPACIO_BAJO_ZONA);
  }
  return redondearAlto(alto);
}

function redondearAlto(alto) {
  return Math.round(limitar(alto, ALTO_CABECERA_MINIMO, ALTO_CABECERA_MAXIMO) * 100) / 100;
}

// "Mostrar más / menos cabecera": steps from what's shown, remembered.
// Stepping back down to (or below) the shortest possible crop resets the
// request, so one "más" is undone by one "menos" even when the zone had
// already grown the crop (it took two clicks, the second changing nothing).
export function cambiarAltoCabecera(sentido) {
  const nuevo = redondearAlto(altoCabecera() + sentido * PASO_ALTO_CABECERA);
  estado.altoCabeceraPedido = nuevo <= altoNecesario() ? ALTO_CABECERA_MINIMO : nuevo;
  try {
    localStorage.setItem(CLAVE_ALTO_CABECERA, String(estado.altoCabeceraPedido));
  } catch {
    // not remembered across sessions -- still applies to this one
  }
  redibujarAsignacion();
}

function guardarZona(valor) {
  try {
    if (valor) localStorage.setItem(CLAVE_ZONA_NOMBRE, valor);
    else localStorage.removeItem(CLAVE_ZONA_NOMBRE);
  } catch {
    // not remembered across sessions -- still applies to this one
  }
}

// Shared side trim [x0, x1] (page-width fractions): the union of the ink
// extents of the CURRENT exam start pages, plus padding. Same for every
// card, so they're framed identically; anything written in a margin on any
// exam widens all of them instead of being cut off. Top/bottom untouched.
export function recorteLateral() {
  const extensiones = estado.plan.boundaries
    .map((p) => estado.extensionesTinta[p])
    .filter(Boolean);
  if (extensiones.length === 0) return [0, 1];
  const x0 = Math.min(...extensiones.map((e) => e[0])) - MARGEN_RECORTE_LATERAL;
  const x1 = Math.max(...extensiones.map((e) => e[1])) + MARGEN_RECORTE_LATERAL;
  // Rounded so the image URLs stay stable (cacheable) across re-renders.
  return [limitar(x0, 0, 1), limitar(x1, 0, 1)].map((v) => Math.round(v * 1000) / 1000);
}

function proporcionMarco(recorte, alto, proporcion) {
  const [anchoPagina, altoPagina] = estado.tamanoPagina || [595, 842]; // A4 points as a fallback
  return `${(recorte[1] - recorte[0]) * anchoPagina} / ${alto * altoPagina * proporcion}`;
}

// The whole header, shrunk to the (shorter) frame's height and centred.
const TRANSFORMACION_COMPLETA = `translate(${((1 - PROPORCION_MARCO) / 2) * 100}%, 0) scale(${PROPORCION_MARCO})`;

// Name zone (page fractions) -> fractions of the trimmed header image.
function zonaEnImagen(zona, recorte, alto) {
  const [x0, y0, x1, y1] = zona.split(",").map(Number);
  const ancho = recorte[1] - recorte[0];
  return [(x0 - recorte[0]) / ancho, y0 / alto, (x1 - recorte[0]) / ancho, y1 / alto];
}

// CSS transform (transform-origin 0 0) that fits the name zone plus its
// safety margin into the frame, at most ZOOM_MAXIMO, centred on the zone
// and clamped so the image never leaves blank gaps at the frame's edges.
// The image is as wide as the frame and 1 / PROPORCION_MARCO as tall;
// translate percentages are of that image box. A zone too tall for the
// frame at full width gets the whole header instead.
function transformacionZoom(zona, recorte, alto) {
  const k = PROPORCION_MARCO;
  const [zx0, zy0, zx1, zy1] = zonaEnImagen(zona, recorte, alto);
  const mx = MARGEN_ZONA_X / (recorte[1] - recorte[0]);
  const my = MARGEN_ZONA_Y / alto;
  const anchoZona = Math.min(1, zx1 - zx0 + 2 * mx);
  const altoZona = Math.min(1, zy1 - zy0 + 2 * my);
  const escala = Math.min(ZOOM_MAXIMO, 1 / anchoZona, k / altoZona);
  if (escala < 1) return TRANSFORMACION_COMPLETA;
  const tx = limitar(0.5 - escala * ((zx0 + zx1) / 2), 1 - escala, 0);
  const ty = limitar(k / 2 - escala * ((zy0 + zy1) / 2), k - escala, 0);
  return `translate(${tx * 100}%, ${ty * 100}%) scale(${escala})`;
}

// Which exam start pages have nothing written in the zone -- one request
// for all cards, re-asked only when the upload, zone or splits change.
let claveZonasVacias = "";

export function actualizarZonasVacias() {
  if (!estado.zonaNombre) {
    estado.zonasVacias = new Set();
    claveZonasVacias = "";
    return;
  }
  const clave = `${estado.generacion}|${estado.zonaNombre}|${estado.plan.boundaries.join(",")}`;
  if (clave === claveZonasVacias) return;
  claveZonasVacias = clave;
  estado.zonasVacias = new Set();
  llamarApi(`/api/zonas-vacias?zona=${estado.zonaNombre}`)
    .then((respuesta) => {
      if (clave !== claveZonasVacias) return; // superseded meanwhile
      estado.zonasVacias = new Set(respuesta.vacias);
      if (!document.getElementById("paso-asignacion").classList.contains("oculto")) {
        redibujarAsignacion();
      }
    })
    .catch(() => {
      // Without the check every card just stays zoomed; the corner icon
      // still lets the user switch any of them to the full header.
    });
}

function modoVista(pagina) {
  if (!estado.zonaNombre || estado.dibujandoZona) return "sin-zona";
  const elegido = estado.modoTarjeta.get(pagina);
  if (elegido) return elegido;
  return estado.zonasVacias.has(pagina) ? "aviso" : "zoom";
}

// From the names read, the server learns where they're written on the
// covers (core/name_reader.py) -- page fractions, y over the whole page.
// Applied once per upload as this screen's zone, not saved: drawing one
// replaces it (and is remembered as usual), "Quitar zoom" removes it.
let generacionZonaSugerida = -1;

export function aplicarZonaSugerida() {
  if (generacionZonaSugerida === estado.generacion) return;
  generacionZonaSugerida = estado.generacion;
  const sugerida = estado.plan.zona_sugerida;
  if (!sugerida) return;
  const zona = sugerida.map((v) => limitar(v, 0, 1).toFixed(4)).join(",");
  if (!zonaValida(zona)) return;
  estado.zonaNombre = zona;
  estado.zonaSugerida = true;
  estado.modoTarjeta.clear();
}

// The toolbar, two labelled groups: "Zona del
// nombre" -- Ajustar / Redibujar (Cancelar while drawing), Quitar zoom --
// and "Cabecera" -- Menos / Más, disabled at their limits rather than
// hidden, so the group keeps its shape.
export function actualizarBarraZona() {
  const boton = document.getElementById("btn-zona-nombre");
  if (estado.dibujandoZona) boton.textContent = "Cancelar";
  else boton.textContent = estado.zonaNombre ? "Redibujar" : "Ajustar";
  boton.title = estado.dibujandoZona ? "" : "Marcar dónde se escribe el nombre arrastrando sobre una cabecera";
  document
    .getElementById("btn-quitar-zona")
    .classList.toggle("oculto", !estado.zonaNombre || estado.dibujandoZona);
  document.getElementById("ayuda-zona-nombre").classList.toggle("oculto", !estado.dibujandoZona);
  const alto = altoCabecera();
  const mas = document.getElementById("btn-mas-cabecera");
  const menos = document.getElementById("btn-menos-cabecera");
  mas.disabled = alto >= ALTO_CABECERA_MAXIMO;
  menos.disabled = alto <= altoNecesario();
  mas.title = "Mostrar más de la cabecera en cada examen";
  menos.title = "Mostrar menos de la cabecera";
  document
    .getElementById("nota-zona-sugerida")
    .classList.toggle("oculto", !estado.zonaSugerida || !estado.zonaNombre || estado.dibujandoZona);
}

export function alternarDibujoZona() {
  estado.dibujandoZona = !estado.dibujandoZona;
  redibujarAsignacion();
}

export function quitarZona() {
  estado.zonaNombre = null;
  estado.zonaSugerida = false;
  guardarZona(null);
  estado.modoTarjeta.clear();
  redibujarAsignacion();
}

// «Quitar los archivos cargados»: the zone and header height belong to the
// exam, so they go with its files (nothing to redraw: no exams loaded).
export function olvidarZona() {
  estado.zonaNombre = null;
  estado.zonaSugerida = false;
  estado.altoCabeceraPedido = ALTO_CABECERA_MINIMO;
  estado.modoTarjeta.clear();
  guardarZona(null);
  try {
    localStorage.removeItem(CLAVE_ALTO_CABECERA);
  } catch {
    // nothing kept anyway
  }
}

// Drawing mode: drag on any card's (unzoomed) header to define the zone.
function habilitarDibujoZona(contenedor, recorte, alto) {
  contenedor.classList.add("dibujable");
  let inicio = null;
  const marco = document.createElement("div");
  marco.className = "marco-zona";

  const punto = (ev) => {
    const r = contenedor.getBoundingClientRect();
    return { x: limitar((ev.clientX - r.left) / r.width, 0, 1), y: limitar((ev.clientY - r.top) / r.height, 0, 1) };
  };
  const pintarMarco = (a, b) => {
    marco.style.left = `${Math.min(a.x, b.x) * 100}%`;
    marco.style.top = `${Math.min(a.y, b.y) * 100}%`;
    marco.style.width = `${Math.abs(a.x - b.x) * 100}%`;
    marco.style.height = `${Math.abs(a.y - b.y) * 100}%`;
  };

  contenedor.addEventListener("pointerdown", (ev) => {
    ev.preventDefault();
    inicio = punto(ev);
    contenedor.setPointerCapture(ev.pointerId);
    pintarMarco(inicio, inicio);
    contenedor.appendChild(marco);
  });
  contenedor.addEventListener("pointermove", (ev) => {
    if (inicio) pintarMarco(inicio, punto(ev));
  });
  contenedor.addEventListener("pointerup", (ev) => {
    if (!inicio) return;
    const fin = punto(ev);
    // trimmed-image fractions -> page fractions
    const ancho = recorte[1] - recorte[0];
    const zona = [
      recorte[0] + Math.min(inicio.x, fin.x) * ancho,
      Math.min(inicio.y, fin.y) * alto,
      recorte[0] + Math.max(inicio.x, fin.x) * ancho,
      Math.max(inicio.y, fin.y) * alto,
    ]
      .map((v) => v.toFixed(4))
      .join(",");
    inicio = null;
    marco.remove();
    if (!zonaValida(zona)) return; // a click or a tiny accidental drag: ignore
    estado.zonaNombre = zona;
    estado.zonaSugerida = false;
    guardarZona(zona);
    estado.dibujandoZona = false;
    estado.modoTarjeta.clear();
    redibujarAsignacion();
  });
}

// One card's header frame: fixed size, trimmed header image, zoom
// transform, and the corner icon. `mostrada`: another page of the exam
// (the card's ‹ ›, or where the name was read): its whole header, no zoom
// -- the name zone is the cover's. `marcas`: where the name and the group
// were read on the page shown ({nombre: [box], grupo: [box]}, page
// fractions), framed like the models screen's words. The image and its frames share one layer, which the zoom
// transforms, so the frames follow it.
export function construirVistaEncabezado(pagina, recorte, mostrada = pagina, marcas = {}) {
  const alto = altoCabecera();
  const contenedor = document.createElement("div");
  contenedor.className = "vista-encabezado";
  const proporcion = estado.dibujandoZona ? 1 : PROPORCION_MARCO;
  contenedor.style.aspectRatio = proporcionMarco(recorte, alto, proporcion);

  const lienzo = document.createElement("div");
  lienzo.className = "lienzo-encabezado";
  lienzo.style.height = `${100 / proporcion}%`;
  if (proporcion !== 1) lienzo.style.transform = TRANSFORMACION_COMPLETA;
  const img = document.createElement("img");
  img.className = "encabezado";
  img.loading = "lazy";
  img.draggable = false;
  img.src = `/api/encabezado/${mostrada}?v=${estado.generacion}&x0=${recorte[0]}&x1=${recorte[1]}&alto=${alto}`;
  img.alt = `Encabezado de la página ${mostrada + 1}`;
  lienzo.appendChild(img);
  if (!estado.dibujandoZona) {
    const ancho = recorte[1] - recorte[0];
    for (const [clase, cajas] of [["marca-nombre", marcas.nombre], ["marca-grupo", marcas.grupo]]) {
      for (const [x0, y0, x1, y1] of cajas ?? []) {
        if (y0 >= alto) continue; // below the crop
        const marca = document.createElement("div");
        marca.className = `marca-lectura ${clase}`;
        Object.assign(marca.style, {
          left: `${((x0 - recorte[0]) / ancho) * 100}%`,
          width: `${((x1 - x0) / ancho) * 100}%`,
          top: `${(y0 / alto) * 100}%`,
          height: `${((Math.min(y1, alto) - y0) / alto) * 100}%`,
        });
        lienzo.appendChild(marca);
      }
    }
  }
  contenedor.appendChild(lienzo);

  if (estado.dibujandoZona) {
    habilitarDibujoZona(contenedor, recorte, alto);
    return contenedor;
  }
  if (!estado.zonaNombre || mostrada !== pagina) return contenedor;

  const boton = document.createElement("button");
  boton.type = "button";
  contenedor.appendChild(boton);

  const pintar = () => {
    const modo = modoVista(pagina);
    lienzo.style.transform = modo === "zoom" ? transformacionZoom(estado.zonaNombre, recorte, alto) : TRANSFORMACION_COMPLETA;
    boton.className = "btn-vista" + (modo === "aviso" ? " aviso" : "");
    boton.innerHTML = ICONOS_VISTA[modo];
    boton.title = TITULOS_VISTA[modo];
    boton.setAttribute("aria-label", TITULOS_VISTA[modo]);
  };
  boton.addEventListener("click", () => {
    const modo = modoVista(pagina);
    const vacia = estado.zonasVacias.has(pagina);
    // zoom -> full header; full/aviso -> zoom. Back to the default state
    // when it matches (so a later blank-zone result can still apply).
    const siguiente = modo === "zoom" ? "completa" : "zoom";
    const porDefecto = vacia ? "aviso" : "zoom";
    if (siguiente === porDefecto) estado.modoTarjeta.delete(pagina);
    else estado.modoTarjeta.set(pagina, siguiente);
    pintar();
  });
  // (The card is amber while nothing's written in the zone -- even if the
  // user zoomed in anyway: asignacion.js sets that class.)
  pintar();
  return contenedor;
}

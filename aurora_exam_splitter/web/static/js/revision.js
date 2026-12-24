// Step 3 -- reviewing and editing splits, plus the enlarged-page dialog.

import { renderizarAsignacion } from "./asignacion.js";
import { mostrarDeshacer } from "./deshacer.js";
import { actualizarHud, renderizarAvisos } from "./avisos.js";
import {
  botonConfirmar,
  conNombres,
  estado,
  filaConConfirmar,
  fijarClases,
  fijarContenido,
  hacerPulsable,
  llamarApi,
  mayusculaInicial,
  reconciliar,
  referenciaPagina,
} from "./estado.js";
import { conExplicacion } from "./explicaciones.js";
import { icono, textoConIcono } from "./iconos.js";
import { mostrarPaso } from "./pasos.js";
import { empezarVisita, filtrarSoloDudoso } from "./solo-dudoso.js";
import { abrirVisor, paginasDelPdf } from "./visor.js";
import { aplicarZonaSugerida } from "./zona-nombre.js";
import { avisar, preguntar } from "./dialogo.js";
import { CORTES } from "./selectores.js";

// A flagged card on this screen: what its HUD counts (and what the review
// modes keep, solo-dudoso.js).
export const MARCADA_CORTES =
  ".sin-estudiante, .no-parece-portada, .parece-portada, .portada-dudosa, .activa.atipico, .antes-primer-corte";

export function renderizarRevision() {
  // This screen is split-boundaries-only (see "Paso 4" below for student
  // assignment) -- no student names or Moodle-id badges here, only
  // split-related signals: is this split active, is its page count an
  // outlier, is it beyond the roster entirely (sin-estudiante).
  // Without "students without an exam": that's about assigning students,
  // the next step's business (shown there).
  renderizarAvisos(estado.plan.avisos, "avisos", ["sin_examen"]);
  renderizarNotaMetodo();
  renderizarNotaGiradas();
  renderizarNotaIntercambiadas();

  const examenPorPagina = {};
  estado.plan.examenes.forEach((examen) => {
    examenPorPagina[examen.pagina_inicio] = examen;
  });
  const splitsActivos = new Set(estado.plan.boundaries);
  // Several scanned PDFs: each one after the first marked on the first
  // card at or after its start, so a part out of order is easy to spot.
  const inicioEscaneo = {};
  estado.iniciosEscaneos.slice(1).forEach(({ nombre, pagina }) => {
    const tarjeta = estado.paginasCandidatas.find((p) => p >= pagina);
    if (tarjeta !== undefined) inicioEscaneo[tarjeta] = { nombre, pagina };
  });

  // The cards stay; only what each one says and its colours are updated
  // (reconciliar: a click used to rebuild every card and image).
  // Pages the user clicked: their look is settled by the click (below). Undo brings the amber back (the server's copy).
  const revisados = new Set(estado.plan.cortes_revisados || []);
  // «Confirmar»: the user looked and it's fine as it is -- no amber of any
  // kind on that card (a red one isn't confirmable: it will cause a problem).
  const confirmados = new Set(estado.plan.cortes_confirmados || []);
  const habituales = estado.plan.paginas_habituales;
  const contenedor = document.getElementById("miniaturas");
  const contexto = { splitsActivos, examenPorPagina, inicioEscaneo, revisados, confirmados, habituales };
  reconciliar(contenedor, estado.paginasCandidatas, crearTarjetaCorte, (tarjeta, pagina) => {
    const { clases, lineas } = contenidoCorte(pagina, contexto);
    fijarClases(tarjeta, clases);
    tarjeta.dataset.pagina = pagina;
    // Rebuilt only when a line changes.
    fijarContenido(tarjeta.querySelector(".info-tarjeta"), JSON.stringify(lineas), () =>
      lineas.map(([clase, texto, nombreIcono, explicacion, conConfirmar]) => {
        const linea = document.createElement("p");
        linea.className = clase;
        if (nombreIcono) textoConIcono(linea, texto, nombreIcono);
        else linea.textContent = texto;
        if (explicacion) conExplicacion(linea, explicacion);
        if (!conConfirmar) return linea;
        return filaConConfirmar(linea, botonConfirmar("Está bien así: quitar el aviso", () => confirmarCorte(pagina)));
      }),
    );
  });
  filtrarSoloDudoso("miniaturas", {
    tarjetas: contenedor.children,
    marcada: (t) => t.matches(MARCADA_CORTES),
    vecinos: true,
    // An exam with an unusual page count: everything from the previous
    // split to the next (the missing cover is inside it; a split too many
    // is judged against the exam before).
    contexto: (t) => (t.matches(".activa.atipico") ? paginasEntreCortes(Number(t.dataset.pagina)) : []),
    huecos: true,
    clave: (t) => t.dataset.pagina,
    idNota: "nota-dudoso-cortes",
    alCambiar: renderizarRevision,
  });
  actualizarHudRevision();
}

// What a splits card shows, from the plan alone (no DOM): its classes and
// its lines [class, text, icon, explanation (the warning's ⓘ,
// textos-ayuda.js), with «Confirmar»]. A split beyond the number of students
// (sin-estudiante) is only marked red, with no text: students are assigned
// on the next screen, so "Sin estudiante asociado" here read as an error
// too early. The HUD's "cortes sobrantes" row explains it.
function contenidoCorte(pagina, { splitsActivos, examenPorPagina, inicioEscaneo, revisados, confirmados, habituales }) {
  const activa = splitsActivos.has(pagina);
  const examen = activa ? examenPorPagina[pagina] : null;
  // A split can be active with no `examen`: there are more cortes than
  // students, so this one is beyond the roster and will never get a
  // folder. Flag it the same way as an outlier -- it needs a second look.
  // (Without Moodle's tables no exam has a student: nothing to flag.)
  const sinEstudiante = activa && !examen && conNombres();
  // Its length and outlier flag, with or without a student.
  const corte = activa ? estado.plan.cortes?.[pagina] : null;
  const confirmado = confirmados.has(pagina);
  const atipico = Boolean(corte?.atipico) && !confirmado;
  // Second opinion, by the page's look against the median look of the
  // covers (core/cover_look.py): a split that clearly doesn't look like a
  // cover, a page without one that clearly does, or -- either way -- a
  // doubtful look, said once and the same whether or not it's a split
  // (it used to say "no parece" as a split and "parece" once removed).
  // Amber: each can be fine. A click on a page decides it: it
  // settles a doubtful look, and a choice against a clear one (a split on
  // a page that plainly isn't a cover, or removed from one that plainly
  // is) is only warned about, with no «Confirmar» -- that's for Aurora's
  // own choices; the click already decided.
  const decidida = revisados.has(pagina);
  const visto = estado.aspectoPortada[pagina];
  const aspecto = confirmado || (decidida && visto === "dudosa") ? null : visto;
  const noPareceportada = activa && aspecto === "no";
  const pareceportada = !activa && aspecto === "portada";
  const portadaDudosa = aspecto === "dudosa";
  // Before the first split: in no exam, so in no PDF. Possible when the
  // scan doesn't start with a cover (the original gave the reference).
  const antesDelPrimero = !confirmado && pagina < (estado.plan.boundaries[0] ?? 0);
  const clases =
    "miniatura" +
    (activa ? " activa" : "") +
    (atipico ? " atipico" : "") +
    (sinEstudiante ? " sin-estudiante" : "") +
    (noPareceportada ? " no-parece-portada" : "") +
    (pareceportada ? " parece-portada" : "") +
    (portadaDudosa ? " portada-dudosa" : "") +
    (antesDelPrimero ? " antes-primer-corte" : "");

  const lineas = [["", mayusculaInicial(referenciaPagina(pagina)), null, null]];
  const escaneo = inicioEscaneo[pagina];
  if (escaneo) {
    lineas.push([
      "stat inicio-escaneo",
      `Empieza «${escaneo.nombre}»`, // the card's own line says which of its pages
      null,
      null,
    ]);
  }
  if (corte && !sinEstudiante) {
    // Its own icon: a page-count symptom (the cause may be a neighbouring
    // split), unlike the look's line below.
    // An outlier says which way, against the usual length: too many
    // pages (a missing split) and too few (a split too many) read alike.
    const muchas = corte.num_paginas > habituales;
    lineas.push([
      "stat" + (atipico ? " atipico" : ""),
      atipico
        ? `${corte.num_paginas} páginas: muchas ${muchas ? "más" : "menos"} que la mayoría (${Math.round(habituales)})`
        : `${corte.num_paginas} páginas`,
      atipico ? "paginas" : null,
      atipico ? (muchas ? "paginas-muchas" : "paginas-pocas") : null,
    ]);
  }
  if (noPareceportada || pareceportada || portadaDudosa) {
    // Evidence about THIS page, so it says what the click does. Red on a
    // red card (one colour per card), amber otherwise.
    lineas.push([
      "stat " + (sinEstudiante ? "error" : "atipico"),
      portadaDudosa
        ? "¿Es una portada?"
        : noPareceportada
          ? "No parece una portada"
          : "Parece una portada",
      "portada",
      portadaDudosa ? "portada-dudosa" : noPareceportada ? "no-parece-portada" : "parece-portada",
    ]);
  }
  if (antesDelPrimero && !pareceportada) {
    lineas.push(["stat atipico", "Antes del primer corte: no irá en ningún PDF", "paginas", "antes-primer-corte"]);
  }
  // Amber, not red: «Confirmar» says it's fine as it is, without a click
  // on the card (which adds or removes a split) -- on the row of the last
  // warning, after its ⓘ, as on every screen. It's for Aurora's choices:
  // a page the user clicked only warns (what follows from that click --
  // its look, the exam's length -- was chosen by the click).
  if (!sinEstudiante && !decidida && (atipico || noPareceportada || pareceportada || portadaDudosa || antesDelPrimero)) {
    lineas.at(-1)[4] = true;
  }
  return { clases, lineas };
}

// HUD for the splits screen: the live split count (always shown -- it's
// the number this screen's edits move; neutral: the Moodle export is often
// the whole course, not who sat the exam, so there's nothing to compare it
// with), then what's fixable here: splits beyond the number of students
// (red, go to them), splits that don't look like a cover and pages that
// do (amber), unusual page counts (amber).
function actualizarHudRevision() {
  const numCortes = estado.plan.boundaries.length;
  const contador = {
    compacto: `${numCortes} ${numCortes === 1 ? "corte" : "cortes"}`,
    texto: `Cortes: ${numCortes}`,
    coincide: null,
  };

  // Mutually exclusive, most severe first, so the counts add up.
  const selSobrantes = CORTES.sobrantes;
  const selNoPortada = CORTES.noPortada;
  const selPortada = CORTES.portada;
  const selDudosa = CORTES.portadaDudosa;
  const selInusuales =
    "#miniaturas .miniatura.activa.atipico:not(.sin-estudiante):not(.no-parece-portada):not(.portada-dudosa)";
  const selAntes = "#miniaturas .miniatura.antes-primer-corte:not(.parece-portada)";
  const noPortada = document.querySelectorAll(selNoPortada).length;
  const portada = document.querySelectorAll(selPortada).length;
  const sobrantes = document.querySelectorAll(selSobrantes).length;

  actualizarHud({
    contador,
    filas: [
      {
        tipo: "error",
        numero: sobrantes,
        texto: sobrantes === 1 ? "corte sobrante" : "cortes sobrantes",
        selector: selSobrantes,
        titulo: "Hay más cortes que estudiantes: estos cortes no tienen estudiante.",
      },
      {
        tipo: "aviso",
        numero: noPortada,
        texto: noPortada === 1 ? "corte que no parece portada" : "cortes que no parecen portada",
        selector: selNoPortada,
        titulo: "Cortes cuya página no se parece a las portadas: comprueba que es el inicio de un examen.",
      },
      {
        tipo: "aviso",
        numero: portada,
        texto: portada === 1 ? "página que parece portada" : "páginas que parecen portada",
        selector: selPortada,
        titulo: "Páginas sin corte que se parecen a las portadas: comprueba si ahí empieza un examen.",
      },
      {
        tipo: "aviso",
        numero: document.querySelectorAll(selDudosa).length,
        texto: "que podrían ser una portada",
        selector: selDudosa,
        titulo: "Páginas cuyo parecido con las portadas no es claro: comprueba si ahí empieza un examen (con o sin corte).",
      },
      {
        tipo: "aviso",
        numero: document.querySelectorAll(selAntes).length,
        texto: "antes del primer corte",
        selector: selAntes,
        titulo: "Páginas antes del primer corte: no irán en el PDF de ningún estudiante. Si son de un examen, añade un corte.",
      },
      {
        tipo: "aviso",
        numero: document.querySelectorAll(selInusuales).length,
        texto: "con páginas inusuales",
        selector: selInusuales,
        titulo: "Exámenes con muchas más o muchas menos páginas que la mayoría: comprueba sus cortes.",
      },
    ],
  });
}

// A single cover found: the scan probably doesn't start with one.
// Information, not a problem (the HUD has the doubts).
function renderizarNotaMetodo() {
  const nota = document.getElementById("nota-metodo-cortes");
  const una = estado.plan.boundaries.length <= 1;
  nota.classList.toggle("oculto", !una);
  if (una) {
    nota.textContent =
      "Solo se ha encontrado una portada: comprueba que el PDF empieza por la portada de un examen, o carga el examen original.";
  }
}

// Covers scanned upside down, found and turned during the analysis:
// information (nothing to fix), so the user knows why those pages differ
// from the scan.
function renderizarNotaGiradas() {
  const nota = document.getElementById("nota-paginas-giradas");
  const giradas = estado.paginasGiradas;
  nota.classList.toggle("oculto", giradas.length === 0);
  if (giradas.length === 0) return;
  const lista = enumerar(giradas.map(referenciaPagina));
  nota.textContent =
    giradas.length === 1
      ? `${mayusculaInicial(lista)} estaba escaneada del revés: se ha girado (también en su PDF).`
      : `Estaban escaneadas del revés, y se han girado (también en sus PDF): ${lista}.`;
}

// Sheets scanned back first (a statement fed face-down: its cover on an
// even page), found and swapped during the analysis: information, like
// the turned pages.
function renderizarNotaIntercambiadas() {
  const nota = document.getElementById("nota-hojas-intercambiadas");
  const hojas = estado.hojasIntercambiadas;
  nota.classList.toggle("oculto", hojas.length === 0);
  if (hojas.length === 0) return;
  // Each sheet by its first page: "página 7 de a.pdf (y la siguiente)".
  const lista = enumerar(hojas.map((p) => `${referenciaPagina(p)} (y la siguiente)`));
  nota.textContent =
    hojas.length === 1
      ? `La hoja de la ${lista} estaba dada la vuelta: se han intercambiado sus caras (también en su PDF).`
      : `Estaban dadas la vuelta, y se han intercambiado sus caras (también en sus PDF), las hojas de: ${lista}.`;
}

// "a, b y c".
function enumerar(partes) {
  return partes.length === 1 ? partes[0] : `${partes.slice(0, -1).join(", ")} y ${partes.at(-1)}`;
}

// One card of the splits grid, made once per page: the thumbnail, the
// magnifier (opens the page large, stepping through its neighbours) and
// the text part the updates fill in. Its click reads the plan at click
// time: the card outlives many edits.
function crearTarjetaCorte(pagina) {
  const tarjeta = document.createElement("div");
  const img = document.createElement("img");
  img.loading = "lazy";
  // Reserve the thumbnail's space before it loads: otherwise lazy images
  // arriving during a jump push the target further down mid-scroll.
  if (estado.tamanoPagina) img.style.aspectRatio = `${estado.tamanoPagina[0]} / ${estado.tamanoPagina[1]}`;
  img.src = `/api/miniatura/${pagina}?v=${estado.generacion}`;
  img.alt = mayusculaInicial(referenciaPagina(pagina));
  // The picture and its "Corte" tag (bottom left) in one frame.
  const marco = document.createElement("div");
  marco.className = "marco-miniatura";
  marco.appendChild(img);
  tarjeta.appendChild(marco);

  // Same magnifier icon as the assign screen's frames. Its own click must
  // not toggle the split (the card's click).
  const lupa = document.createElement("button");
  lupa.type = "button";
  lupa.className = "btn-vista";
  lupa.innerHTML = icono("zoomMas", "");
  lupa.title = `Ver ${referenciaPagina(pagina)} ampliada`;
  lupa.setAttribute("aria-label", lupa.title);
  lupa.addEventListener("click", (ev) => {
    ev.stopPropagation();
    abrirVisor({ paginas: paginasDelPdf(), pagina });
  });
  tarjeta.appendChild(lupa);

  // "Corte" on every page that starts an exam, whatever colour the card
  // has (CSS shows it on .activa): amber used to hide the split's blue.
  const etiqueta = document.createElement("span");
  etiqueta.className = "etiqueta-corte";
  etiqueta.textContent = "Corte";
  marco.appendChild(etiqueta);

  const info = document.createElement("div");
  info.className = "info-tarjeta";
  tarjeta.appendChild(info);
  hacerPulsable(tarjeta, () => alternarSplit(pagina, estado.plan.boundaries.includes(pagina)));
  return tarjeta;
}

// The candidate pages from the split before `pagina` to the one after it.
function paginasEntreCortes(pagina) {
  const cortes = estado.plan.boundaries;
  const j = cortes.indexOf(pagina);
  const desde = cortes[j - 1] ?? 0;
  const hasta = cortes[j + 1] ?? Infinity;
  return estado.paginasCandidatas.filter((p) => p >= desde && p <= hasta);
}

async function confirmarCorte(pagina) {
  try {
    const respuesta = await llamarApi("/api/plan/confirmar-corte", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ pagina }),
    });
    estado.plan = respuesta.plan;
    mostrarDeshacer(`${mayusculaInicial(referenciaPagina(pagina))}: confirmada.`, respuesta.deshacer, renderizarRevision);
    renderizarRevision();
  } catch (error) {
    avisar(error.message);
  }
}

// The exams (first pages) whose pages change with that split added or
// removed: the one it's in or starts, and with it removed the one before.
function examenesQueCambian(pagina, estaActiva) {
  const anterior = estado.plan.boundaries.filter((p) => p < pagina).at(-1);
  return [anterior, estaActiva ? pagina : undefined].filter((p) => p !== undefined);
}

async function alternarSplit(pagina, estaActiva) {
  // A split edit proposes the students again on the backend, keeping the
  // user's own picks of the exams it doesn't change: warn when one it
  // changes has a pick.
  if (
    examenesQueCambian(pagina, estaActiva).some((p) => estado.plan.asignaciones_manuales.includes(p)) &&
    !(await preguntar(
      "Has cambiado o confirmado a mano el estudiante de un examen que cambia con este corte. Se perderá, " +
        "y Aurora volverá a proponerlo según los nombres leídos.",
      "Cambiar los cortes",
    ))
  ) {
    return;
  }
  const ruta = estaActiva ? "/api/plan/eliminar-split" : "/api/plan/anadir-split";
  try {
    const respuesta = await llamarApi(ruta, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ pagina }),
    });
    estado.plan = respuesta.plan;
    if (respuesta.aspecto_portada) estado.aspectoPortada = respuesta.aspecto_portada; // against the new splits
    // Undone by the server's copy of the state before it (students,
    // doubts and the look's ambers as they were), so edits undo one by one.
    mostrarDeshacer(
      `${estaActiva ? "Corte quitado" : "Corte añadido"} en la ${referenciaPagina(pagina)}`,
      respuesta.deshacer,
      renderizarRevision,
    );
    renderizarRevision();
  } catch (error) {
    avisar(error.message);
  }
}

export function irAAsignacion() {
  estado.dibujandoZona = false;
  empezarVisita("asignaciones");
  aplicarZonaSugerida();
  renderizarAsignacion();
  mostrarPaso("paso-asignacion");
}

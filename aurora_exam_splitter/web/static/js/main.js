// Entry point: wires every button to its module and starts the app.

import {
  configurarOpcionesDescarga,
  confirmarCreacion,
  iniciarLatido,
  irAConfirmar,
  salirApp,
  volverAPantallaPrincipal,
  volverDesdeConfirmar,
} from "./confirmar.js";
import { cargarConfiguracion, configuracionCambiada, restablecerConfiguracion } from "./configuracion.js";
import {
  aplicarOrdenGuardado,
  cargarPaginasBlanco,
  configurarBlancas,
  irAPaginasBlanco,
  noQuitarNinguna,
  restaurarPropuesta,
} from "./blancas.js";
import { configurarAyuda } from "./ayuda.js";
import { configurarDeshacer } from "./deshacer.js";
import { configurarExplicaciones } from "./explicaciones.js";
import { EXTENSIONES_HOJA_CALCULO, conNombres, estado, hayModelos, llamarApi } from "./estado.js";
import { MARCADA_MODELOS, cargarModelos, irAModelos } from "./modelos.js";
import { configurarEditorProblemas } from "./editor-problemas.js";
import { MARCADA_FILA_PROBLEMAS, cargarProblemas, configurarProblemasPaso, renderizarProblemas } from "./problemas.js";
import { configurarListaPasos, mostrarPaso } from "./pasos.js";
import { configurarProcesando, detenerSondeoProgreso } from "./procesando.js";
import { MARCADA_CORTES, irAAsignacion, renderizarRevision } from "./revision.js";
import { empezarVisita } from "./solo-dudoso.js";
import {
  actualizarBotonSubir,
  configurarDropzone,
  configurarZonasPdf,
  evitarSoltarFueraDeLasZonas,
  quitarArchivosCargados,
  subirYDetectar,
} from "./subir.js";
import {
  alCambiarOpciones,
  aplicarOpcionesGuardadas,
  configurarMasOpciones,
  configurarModoRevision,
  configurarOpcionesPaginas,
  configurarPalabrasModelo,
  configurarProblemas,
} from "./opciones.js";
import { MARCADA_ASIGNACION, renderizarAsignacion } from "./asignacion.js";
import { configurarBuscadorAlumno } from "./buscar-alumno.js";
import { configurarBotonFinal } from "./ir-al-final.js";
import {
  alternarDibujoZona,
  cambiarAltoCabecera,
  configurarZonaNombre,
  leerAltoCabeceraGuardado,
  leerZonaGuardada,
  olvidarZona,
  quitarZona,
} from "./zona-nombre.js";
import { avisar, configurarDialogos, preguntar } from "./dialogo.js";
import { configurarVisor } from "./visor.js";
import { icono } from "./iconos.js";

// ---------------------------------------------------------------------------
// Arranque
// ---------------------------------------------------------------------------

// Filled once at start-up, so the dialog already shows it when opened.
async function mostrarVersion() {
  try {
    const { version } = await llamarApi("/api/version");
    document.getElementById("version-app").textContent = version;
  } catch {
    document.getElementById("version-app").textContent = "desconocida";
  }
}

// ---------------------------------------------------------------------------
// The flow between the review screens, by the review mode (upload
// screen's slider). "completa" and "moderada" show
// every screen; "minima" (the old YOLO) skips a screen with nothing
// flagged on it -- never one with something flagged, amber or red: a
// missed split merges two students, and nothing later catches it -- and
// "ninguna" ("nadie al volante") skips them all, straight to confirm. Both apply the cleaning proposal
// as it stands, unseen (surely blank pages removed, doubtful ones kept:
// the deliberate exception to "never removed unseen").
// ---------------------------------------------------------------------------

function hayMarcadas(idContenedor, marcada) {
  return [...document.getElementById(idContenedor).children].some((t) => t.matches(marcada));
}

// Whether this mode skips a review screen (rendered already, so its cards
// can be checked): `marcada` its flagged cards.
function seSalta(idContenedor, marcada) {
  if (estado.modoRevision === "ninguna") return true;
  return estado.modoRevision === "minima" && !hayMarcadas(idContenedor, marcada);
}

function trasElAnalisis() {
  empezarVisita("miniaturas"); // a new analysis: nothing shown yet
  renderizarRevision();
  if (seSalta("miniaturas", MARCADA_CORTES)) {
    pasarAModelos();
    return;
  }
  mostrarPaso("paso-revision");
}

// The models step, with two models or more (read again for the splits as
// they are now); else straight on.
async function pasarAModelos() {
  try {
    await cargarModelos();
  } catch (error) {
    avisar(error.message);
    return;
  }
  if (!hayModelos()) {
    pasarAAsignacion();
    return;
  }
  irAModelos();
  if (seSalta("modelos-examenes", MARCADA_MODELOS)) pasarAAsignacion();
}

// Without a Moodle table no names were read: no assign step.
function pasarAAsignacion() {
  if (!conNombres()) {
    avanzarTrasAsignacion();
    return;
  }
  irAAsignacion();
  if (seSalta("asignaciones", MARCADA_ASIGNACION)) avanzarTrasAsignacion();
}

// "minima" and "ninguna" apply the cleaning proposal unseen.
async function avanzarTrasAsignacion() {
  if (!estado.quitarPaginas) {
    pasarAProblemas();
    return;
  }
  if (estado.modoRevision === "minima" || estado.modoRevision === "ninguna") {
    try {
      await cargarPaginasBlanco();
      pasarAProblemas();
      return;
    } catch {
      // Couldn't get the proposal: show the screen, which reports it.
    }
  }
  irAPaginasBlanco();
}

// Splitting by problem (asked for on upload): its step after the cleaning
// (removed pages get no problem); skipped like the others by the review mode.
async function irAProblemas() {
  try {
    await cargarProblemas();
  } catch (error) {
    avisar(error.message);
    return false;
  }
  empezarVisita("problemas-examenes");
  renderizarProblemas();
  mostrarPaso("paso-problemas");
  return true;
}

async function pasarAProblemas() {
  if (!estado.separarProblemas) {
    irAConfirmar();
    return;
  }
  if (!(await irAProblemas())) return;
  if (seSalta("problemas-examenes", MARCADA_FILA_PROBLEMAS)) irAConfirmar();
}

function volverAntesDeProblemas() {
  if (estado.quitarPaginas) irAPaginasBlanco();
  else volverAntesDeBlancas();
}

// "Volver": each step goes back to the one before it in this run (the
// models, students and cleaning steps are each optional).
function volverARevision() {
  renderizarRevision();
  mostrarPaso("paso-revision");
}

function volverAntesDeAsignacion() {
  if (hayModelos()) irAModelos();
  else volverARevision();
}

function volverAntesDeBlancas() {
  if (conNombres()) {
    renderizarAsignacion();
    mostrarPaso("paso-asignacion");
  } else {
    volverAntesDeAsignacion();
  }
}

// Back on the upload screen from the splits screen: the review stays, and
// «Seguir con la revisión» goes on with it while nothing changed.
function volverASubir() {
  mostrarPaso("paso-subir");
  actualizarBotonSubir();
}

function seguirConLaRevision() {
  renderizarRevision();
  mostrarPaso("paso-revision");
}

// «Cancelar» while analysing: asked first, then the analysis really stops
// (the server answers once it has: the next one starts clean). If it
// finished while asking, the review it gave is kept.
async function cancelarAnalisis() {
  const pregunta = "Se detendrá el análisis. Tendrás que analizar los exámenes de nuevo desde el principio.";
  if (!(await preguntar(pregunta, "Detener", { cancelar: "Seguir analizando" }))) return;
  if (document.getElementById("paso-procesando").classList.contains("oculto")) return;
  detenerSondeoProgreso();
  estado.firmaAnalizada = null;
  try {
    await llamarApi("/api/detener", { method: "POST" });
  } catch {
    // The next upload stops it anyway.
  }
  volverASubir();
}

async function quitarArchivos() {
  if (await quitarArchivosCargados()) olvidarZona();
}

function restablecer() {
  restablecerConfiguracion();
  aplicarOpcionesGuardadas();
  aplicarOrdenGuardado();
  actualizarRestablecer();
}

// Greyed out while every setting is the factory one: nothing to restore.
function actualizarRestablecer() {
  document.getElementById("btn-restablecer-configuracion").disabled = !configuracionCambiada();
}

async function iniciar() {
  // Before anything reads a setting: every launch starts from the factory ones.
  await cargarConfiguracion();
  // The header's buttons, one shape: «Acerca de» with its icon too.
  document.getElementById("btn-acerca-de").innerHTML = `${icono("info", "")}<span>Acerca de</span>`;
  configurarDialogos();
  configurarZonaNombre({ redibujar: renderizarAsignacion });
  configurarBotonFinal();
  evitarSoltarFueraDeLasZonas();
  configurarDropzone("moodle", EXTENSIONES_HOJA_CALCULO, ".ods, .xlsx, .xls o .csv");
  configurarDropzone("grupos", EXTENSIONES_HOJA_CALCULO, ".ods, .xlsx, .xls o .csv");
  alCambiarOpciones(actualizarBotonSubir); // an option changed: does the analysis still match?
  configurarPalabrasModelo();
  configurarOpcionesPaginas();
  configurarProblemas();
  configurarModoRevision();
  configurarProcesando({ alTerminar: trasElAnalisis });
  configurarZonasPdf();
  configurarMasOpciones();
  configurarOpcionesDescarga();
  actualizarBotonSubir();

  document.getElementById("btn-subir").addEventListener("click", subirYDetectar);
  const acercaDe = document.getElementById("dialogo-acerca-de");
  document.getElementById("btn-acerca-de").addEventListener("click", () => acercaDe.showModal());
  mostrarVersion();
  // Its button, Esc (the browser's) or a click outside close it.
  document.getElementById("btn-cerrar-acerca-de").addEventListener("click", () => acercaDe.close());
  acercaDe.addEventListener("click", (ev) => {
    if (ev.target === acercaDe) acercaDe.close();
  });
  document.getElementById("btn-revision-continuar").addEventListener("click", pasarAModelos);
  document.getElementById("btn-modelos-continuar").addEventListener("click", pasarAAsignacion);
  document.getElementById("btn-modelos-volver").addEventListener("click", volverARevision);
  configurarDeshacer();
  configurarVisor();
  configurarListaPasos();
  configurarAyuda();
  configurarExplicaciones();
  configurarBlancas();
  estado.zonaNombre = leerZonaGuardada();
  estado.altoCabeceraPedido = leerAltoCabeceraGuardado();
  document.getElementById("btn-mas-cabecera").addEventListener("click", () => cambiarAltoCabecera(1));
  document.getElementById("btn-menos-cabecera").addEventListener("click", () => cambiarAltoCabecera(-1));
  document.getElementById("btn-zona-nombre").addEventListener("click", alternarDibujoZona);
  configurarBuscadorAlumno();
  document.getElementById("btn-quitar-zona").addEventListener("click", quitarZona);
  document.getElementById("btn-asignacion-volver").addEventListener("click", volverAntesDeAsignacion);
  // Leaving blank pages out adds a step before confirming.
  document.getElementById("btn-asignacion-continuar").addEventListener("click", avanzarTrasAsignacion);
  document.getElementById("btn-blancas-volver").addEventListener("click", volverAntesDeBlancas);
  document.getElementById("btn-blancas-continuar").addEventListener("click", pasarAProblemas);
  document.getElementById("btn-problemas-volver").addEventListener("click", volverAntesDeProblemas);
  document.getElementById("btn-problemas-continuar").addEventListener("click", irAConfirmar);
  configurarProblemasPaso();
  configurarEditorProblemas();
  document.getElementById("btn-blancas-ninguna").addEventListener("click", noQuitarNinguna);
  document.getElementById("btn-blancas-propuesta").addEventListener("click", restaurarPropuesta);
  document.getElementById("btn-confirmar").addEventListener("click", confirmarCreacion);
  document.getElementById("btn-salir").addEventListener("click", salirApp);

  document.getElementById("btn-volver-procesando").addEventListener("click", cancelarAnalisis);
  document.getElementById("btn-volver-revision").addEventListener("click", volverASubir);
  document.getElementById("btn-seguir-revision").addEventListener("click", seguirConLaRevision);
  document.getElementById("btn-quitar-archivos").addEventListener("click", quitarArchivos);
  document.getElementById("btn-restablecer-configuracion").addEventListener("click", restablecer);
  document.getElementById("btn-volver-confirmar").addEventListener("click", () =>
    volverDesdeConfirmar(estado.separarProblemas ? irAProblemas : estado.quitarPaginas ? irAPaginasBlanco : volverAntesDeBlancas),
  );
  document.getElementById("btn-pantalla-principal").addEventListener("click", volverAPantallaPrincipal);

  // Any setting changed anywhere (captured: the slider's step names send a
  // non-bubbling "input"): the reset link follows.
  document.addEventListener("input", actualizarRestablecer, true);
  document.addEventListener("change", actualizarRestablecer, true);
  actualizarRestablecer();

  mostrarPaso("paso-subir"); // the first screen, through the same door (the side list, the help)
  iniciarLatido();
}

iniciar();

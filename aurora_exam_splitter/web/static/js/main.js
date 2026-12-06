// Entry point: wires every button to its module and starts the app.

import {
  configurarOpcionesDescarga,
  confirmarCreacion,
  empezarDeNuevo,
  iniciarLatido,
  irAConfirmar,
  salirApp,
  volverDesdeConfirmar,
} from "./confirmar.js";
import { cargarPaginasBlanco, configurarBlancas, irAPaginasBlanco, noQuitarNinguna, restaurarPropuesta } from "./blancas.js";
import { configurarAyuda } from "./ayuda.js";
import { configurarDeshacer } from "./deshacer.js";
import { configurarExplicaciones } from "./explicaciones.js";
import { EXTENSIONES_HOJA_CALCULO, conNombres, estado, hayModelos, llamarApi } from "./estado.js";
import { MARCADA_MODELOS, cargarModelos, irAModelos } from "./modelos.js";
import { configurarListaPasos, mostrarPaso } from "./pasos.js";
import { configurarProcesando, detenerSondeoProgreso } from "./procesando.js";
import { MARCADA_CORTES, irAAsignacion, renderizarRevision } from "./revision.js";
import { empezarVisita } from "./solo-dudoso.js";
import {
  actualizarBotonSubir,
  configurarDropzone,
  configurarOpcionesPaginas,
  configurarMasOpciones,
  configurarZonasPdf,
  configurarPalabrasModelo,
  configurarModoRevision,
  evitarSoltarFueraDeLasZonas,
  subirYDetectar,
} from "./subir.js";
import { MARCADA_ASIGNACION, renderizarAsignacion } from "./asignacion.js";
import { configurarBuscadorAlumno } from "./buscar-alumno.js";
import { configurarBotonFinal } from "./ir-al-final.js";
import {
  alternarDibujoZona,
  cambiarAltoCabecera,
  configurarZonaNombre,
  leerAltoCabeceraGuardado,
  leerZonaGuardada,
  quitarZona,
} from "./zona-nombre.js";
import { avisar, configurarDialogos } from "./dialogo.js";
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
    irAConfirmar();
    return;
  }
  if (estado.modoRevision === "minima" || estado.modoRevision === "ninguna") {
    try {
      await cargarPaginasBlanco();
      irAConfirmar();
      return;
    } catch {
      // Couldn't get the proposal: show the screen, which reports it.
    }
  }
  irAPaginasBlanco();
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

function iniciar() {
  // The header's buttons, one shape: «Acerca de» with its icon too.
  document.getElementById("btn-acerca-de").innerHTML = `${icono("info", "")}<span>Acerca de</span>`;
  configurarDialogos();
  configurarZonaNombre({ redibujar: renderizarAsignacion });
  configurarBotonFinal();
  evitarSoltarFueraDeLasZonas();
  configurarDropzone("moodle", EXTENSIONES_HOJA_CALCULO, ".ods, .xlsx, .xls o .csv");
  configurarDropzone("grupos", EXTENSIONES_HOJA_CALCULO, ".ods, .xlsx, .xls o .csv");
  configurarPalabrasModelo();
  configurarOpcionesPaginas();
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
  document.getElementById("btn-blancas-continuar").addEventListener("click", irAConfirmar);
  document.getElementById("btn-blancas-ninguna").addEventListener("click", noQuitarNinguna);
  document.getElementById("btn-blancas-propuesta").addEventListener("click", restaurarPropuesta);
  document.getElementById("btn-confirmar").addEventListener("click", confirmarCreacion);
  document.getElementById("btn-salir").addEventListener("click", salirApp);

  document.getElementById("btn-volver-procesando").addEventListener("click", () => {
    detenerSondeoProgreso();
    mostrarPaso("paso-subir");
  });
  document.getElementById("btn-volver-revision").addEventListener("click", () => mostrarPaso("paso-subir"));
  document.getElementById("btn-volver-confirmar").addEventListener("click", () =>
    volverDesdeConfirmar(estado.quitarPaginas ? irAPaginasBlanco : volverAntesDeBlancas),
  );
  document.getElementById("btn-empezar-de-nuevo").addEventListener("click", empezarDeNuevo);

  mostrarPaso("paso-subir"); // the first screen, through the same door (the side list, the help)
  iniciarLatido();
}

iniciar();

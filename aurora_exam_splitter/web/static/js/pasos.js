// Switching between the steps, and numbering them: only the ones this run
// goes through count (models, students and cleaning are each optional).

import { ocultarHud } from "./avisos.js";
import { alCambiarDePaso } from "./ayuda.js";
import { mostrarBotonDeshacer, ocultarDeshacer, vaciarDeshacer } from "./deshacer.js";
import { conNombres, estado, hayModelos } from "./estado.js";
import { actualizarBotonFinal } from "./ir-al-final.js";

function pasosDeEstaVez() {
  return [
    "paso-subir",
    "paso-procesando",
    "paso-revision",
    ...(hayModelos() ? ["paso-modelos"] : []),
    ...(conNombres() ? ["paso-asignacion"] : []),
    ...(estado.quitarPaginas ? ["paso-blancas"] : []),
    "paso-confirmar",
  ];
}

let pasoActual = null;

export function mostrarPaso(idPaso) {
  // Each screen undoes only its own changes: arriving at another one
  // starts its undo history afresh.
  if (idPaso !== pasoActual) vaciarDeshacer();
  pasoActual = idPaso;
  document.querySelectorAll(".paso").forEach((el) => el.classList.add("oculto"));
  const paso = document.getElementById(idPaso);
  paso.classList.remove("oculto");
  const titulo = paso.querySelector("h2[data-titulo]");
  const numero = pasosDeEstaVez().indexOf(idPaso) + 1;
  if (titulo && numero > 0) titulo.textContent = `${numero}. ${titulo.dataset.titulo}`;
  // Each step starts at its top: otherwise the window kept the previous
  // step's scroll position, and the assign screen opened on an exam in the
  // middle of the list instead of the first one.
  window.scrollTo(0, 0);
  ocultarDeshacer();
  mostrarBotonDeshacer(["paso-revision", "paso-modelos", "paso-asignacion", "paso-blancas"].includes(idPaso));
  // The HUD lives outside .paso (position: fixed), so hide it when leaving for a step without exam cards. Not on the
  // review screens: their render functions run *before* mostrarPaso() and
  // have already filled the HUD with that screen's content.
  if (!["paso-revision", "paso-modelos", "paso-asignacion"].includes(idPaso)) {
    ocultarHud();
  }
  actualizarBotonFinal();
  alCambiarDePaso(idPaso);
}

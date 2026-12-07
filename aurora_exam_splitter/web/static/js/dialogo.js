// The app's own question and notice dialogs, instead of the browser's
// confirm()/alert() ("127.0.0.1 dice…", Aceptar/Cancelar): the main button
// says what it does ("Salir y borrar", not "Aceptar"), and for a lossy
// action "Cancelar" has the focus, so Intro or Esc never loses work
// (Apple's way).

let resolver = null;

function cerrar(valor) {
  const dialogo = document.getElementById("dialogo-pregunta");
  if (dialogo.open) dialogo.close();
  const r = resolver;
  resolver = null;
  r?.(valor);
}

function abrir(texto, accion, { peligro, conCancelar, cancelar: textoCancelar = "Cancelar" }) {
  cerrar(false); // a question still open counts as cancelled
  const dialogo = document.getElementById("dialogo-pregunta");
  const aceptar = document.getElementById("btn-pregunta-aceptar");
  const cancelar = document.getElementById("btn-pregunta-cancelar");
  document.getElementById("texto-pregunta").textContent = texto;
  aceptar.textContent = accion;
  aceptar.className = peligro ? "btn-secundario btn-peligro" : "btn-primario";
  cancelar.textContent = textoCancelar;
  cancelar.classList.toggle("oculto", !conCancelar);
  return new Promise((resolve) => {
    resolver = resolve;
    dialogo.showModal();
    (peligro && conCancelar ? cancelar : aceptar).focus();
  });
}

// Resolves true when the user picks `accion`, false on Cancelar, Esc or a
// click outside. `peligro`: the action loses work (red, Cancelar focused).
// `cancelar`: the other button's text, when "Cancelar" would be ambiguous
// (asked by a «Cancelar» button: «Seguir analizando»).
export function preguntar(texto, accion, { peligro = true, cancelar = "Cancelar" } = {}) {
  return abrir(texto, accion, { peligro, conCancelar: true, cancelar });
}

// A notice (an error, mostly), with one button.
export function avisar(texto) {
  return abrir(texto, "Entendido", { peligro: false, conCancelar: false });
}

export function configurarDialogos() {
  const dialogo = document.getElementById("dialogo-pregunta");
  document.getElementById("btn-pregunta-aceptar").addEventListener("click", () => cerrar(true));
  document.getElementById("btn-pregunta-cancelar").addEventListener("click", () => cerrar(false));
  dialogo.addEventListener("cancel", (ev) => {
    ev.preventDefault(); // Esc: closed here, so the promise resolves
    cerrar(false);
  });
  dialogo.addEventListener("click", (ev) => {
    if (ev.target === dialogo) cerrar(false); // the backdrop
  });
}

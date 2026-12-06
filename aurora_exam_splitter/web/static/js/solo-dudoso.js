// The review modes' filter (upload screen's "Modo de revisión", a
// slider): "moderada" and "minima" show on each review screen
// only its flagged cards -- the very ones its HUD counts, amber and red --
// plus what makes them readable (the splits screen: each one's
// neighbours). A line above says how many are shown, with "Ver todo".
// (Which screens are shown at all is main.js's.)

import { estado } from "./estado.js";

const verTodo = new Set(); // screens where the user chose "Ver todo"
const vistas = new Map(); // screen -> keys of the cards already shown on this visit

// A new visit to a screen: nothing shown yet, filtered again.
export function empezarVisita(idContenedor) {
  vistas.delete(idContenedor);
  verTodo.delete(idContenedor);
}

// Keeps one card on screen for the rest of this visit (the assign
// screen's search jumping to an exam the filter had hidden).
export function mostrarTarjeta(idContenedor, tarjeta, clave) {
  if (!vistas.has(idContenedor)) vistas.set(idContenedor, new Set());
  vistas.get(idContenedor).add(clave);
  tarjeta.classList.remove("oculto");
}

// Hides the cards that aren't flagged (`marcada`), with each flagged
// card's neighbours (`vecinos`) and, with `clave`, every card already shown
// on this visit -- so confirming a doubtful exam doesn't make it vanish
// under the user's eyes, and one that turns doubtful later appears.
// `alCambiar` redraws the screen (the "Ver todo" toggle); `textoNada` is
// the note when nothing is flagged (the cleaning step's faces: its
// statement box has doubtful pages of its own, never hidden).
// Returns how many cards are left on screen.
export function filtrarSoloDudoso(idContenedor, { tarjetas, marcada, vecinos = false, clave = null, idNota, alCambiar,
                                                  textoNada = "Nada que revisar en esta pantalla." }) {
  const lista = [...tarjetas];
  const nota = document.getElementById(idNota);
  if (estado.modoRevision === "completa") {
    lista.forEach((t) => t.classList.remove("oculto"));
    nota.classList.add("oculto");
    return lista.length;
  }
  const visible = lista.map((t) => marcada(t));
  if (vecinos) {
    const marcas = [...visible];
    marcas.forEach((m, i) => {
      if (!m) return;
      if (i > 0) visible[i - 1] = true;
      if (i < lista.length - 1) visible[i + 1] = true;
    });
  }
  if (clave) {
    const ya = vistas.get(idContenedor) ?? new Set();
    lista.forEach((t, i) => {
      if (visible[i]) ya.add(clave(t));
      else if (ya.has(clave(t))) visible[i] = true;
    });
    vistas.set(idContenedor, ya);
  }
  const todo = verTodo.has(idContenedor);
  lista.forEach((t, i) => t.classList.toggle("oculto", !todo && !visible[i]));

  const n = visible.filter(Boolean).length;
  const boton = document.createElement("button");
  boton.type = "button";
  boton.className = "btn-enlace";
  boton.textContent = todo ? "Ver solo lo que hay que revisar" : "Ver todo";
  boton.addEventListener("click", () => {
    if (todo) verTodo.delete(idContenedor);
    else verTodo.add(idContenedor);
    alCambiar();
  });
  nota.replaceChildren(
    n === 0
      ? textoNada
      : `Revisión ${estado.modoRevision === "minima" ? "mínima" : "moderada"}: se muestran ${n} de ${lista.length}.`,
    " ",
    boton,
  );
  nota.classList.remove("oculto");
  return todo ? lista.length : n;
}

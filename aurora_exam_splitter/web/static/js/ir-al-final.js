// Bottom-right "go to the end" button on the review screens (splits, models,
// students, blank pages): jumps to the end of the list (where "Continuar" is).

import { comportamientoDesplazamiento } from "./estado.js";
import { icono } from "./iconos.js";

const PASOS_CON_LISTA = ["paso-revision", "paso-modelos", "paso-asignacion", "paso-blancas", "paso-problemas"];
const MARGEN_FINAL = 200; // px from the bottom at which it counts as "already at the end"

// Shown only on a review screen and only while there's still a fair bit of
// page below; hides itself once you're at the end.
export function actualizarBotonFinal() {
  const boton = document.getElementById("btn-ir-final");
  // After "Salir" the page is replaced by its goodbye message, and the
  // listeners below still fire: nothing left to update then.
  if (!boton) return;
  const enLista = PASOS_CON_LISTA.some((id) => document.getElementById(id)?.classList.contains("oculto") === false);
  const restante = document.documentElement.scrollHeight - (window.scrollY + window.innerHeight);
  boton.classList.toggle("oculto", !enLista || restante < MARGEN_FINAL);
}

export function configurarBotonFinal() {
  const boton = document.getElementById("btn-ir-final");
  boton.innerHTML = icono("abajo", "");
  boton.addEventListener("click", () => {
    window.scrollTo({ top: document.documentElement.scrollHeight, behavior: comportamientoDesplazamiento() });
  });
  window.addEventListener("scroll", actualizarBotonFinal, { passive: true });
  window.addEventListener("resize", actualizarBotonFinal);
  // The page's height changes as the lists render and images load.
  new ResizeObserver(actualizarBotonFinal).observe(document.body);
}

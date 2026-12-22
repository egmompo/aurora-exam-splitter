// The enlarged-page dialog, with previous / next: the splits and cleaning screens' magnifier opens a page and
// steps through its neighbours; the assign screen's opens the whole exam.
// ← and → step too while it's open. It also shows one picture alone (the
// Moodle guides' screenshots), with no stepping.

import { estado, mayusculaInicial, referenciaPagina } from "./estado.js";
import { icono } from "./iconos.js";

let actual = null; // {paginas, indice, url, sufijo, pie}

function pintar() {
  const { paginas, indice, url, sufijo, pie } = actual;
  const pagina = paginas[indice];
  document.getElementById("titulo-dialogo-pagina").textContent =
    mayusculaInicial(referenciaPagina(pagina)) + (sufijo ? ` ${sufijo(indice, paginas)}` : "");
  const img = document.getElementById("img-dialogo-pagina");
  img.src = url(pagina);
  img.alt = mayusculaInicial(referenciaPagina(pagina));
  document.getElementById("btn-pagina-anterior").disabled = indice === 0;
  document.getElementById("btn-pagina-siguiente").disabled = indice === paginas.length - 1;
  // Under the buttons, what the opener puts there for this page (the
  // problems step: «Separar esta página» on a back), or nothing: the row
  // stays, empty, on every page when the opener has one.
  const parte = pie ? pie(pagina) : null;
  const hueco = document.getElementById("pie-dialogo-pagina");
  hueco.replaceChildren(...(parte ? [parte] : []));
  hueco.classList.toggle("oculto", !pie);
  document.getElementById("dialogo-pagina").classList.toggle("con-pie", Boolean(pie));
}

// Drawn again (its footer) after a change made from it, while it's open.
export function repintarVisor() {
  if (actual && document.getElementById("dialogo-pagina").open) pintar();
}

function mover(paso) {
  if (!actual) return;
  const indice = actual.indice + paso;
  if (indice < 0 || indice >= actual.paginas.length) return;
  actual.indice = indice;
  pintar();
}

// `paginas`: the pages to step through, `pagina` the one to open;
// `contraste`: the cleaning screen's contrast-stretched render; `sufijo`
// (optional): extra title text, e.g. "(3 de 10 del examen)".
export function abrirVisor({ paginas, pagina, contraste = false, sufijo = null, pie = null }) {
  const url = contraste
    ? (p) => `/api/pagina-contraste/${p}?dpi=110&v=${estado.generacion}`
    : (p) => `/api/pagina/${p}?v=${estado.generacion}`;
  actual = { paginas, indice: Math.max(0, paginas.indexOf(pagina)), url, sufijo, pie };
  pasos(true);
  pintar();
  document.getElementById("dialogo-pagina").showModal();
}

// One picture at its own size (`src` drawn at double resolution, for
// sharp screens), with a title and no previous / next.
export function abrirImagen({ src, titulo }) {
  document.getElementById("pie-dialogo-pagina").classList.add("oculto");
  document.getElementById("dialogo-pagina").classList.remove("con-pie");
  actual = null;
  pasos(false);
  document.getElementById("titulo-dialogo-pagina").textContent = titulo;
  const img = document.getElementById("img-dialogo-pagina");
  img.alt = titulo;
  img.onload = () => (img.style.width = `${img.naturalWidth / 2}px`);
  img.src = src;
  document.getElementById("dialogo-pagina").showModal();
}

function pasos(visibles) {
  document.querySelector("#dialogo-pagina .segmentado").classList.toggle("oculto", !visibles);
  if (visibles) {
    const img = document.getElementById("img-dialogo-pagina");
    img.onload = null;
    img.style.width = "";
  }
}

// Every page of the stack, around `pagina` (the splits and cleaning
// magnifiers: a page's neighbours, its back side above all).
export function paginasDelPdf() {
  return Array.from({ length: estado.numPaginas }, (_, i) => i);
}

export function configurarVisor() {
  const dialogo = document.getElementById("dialogo-pagina");
  document.getElementById("btn-pagina-anterior").innerHTML = icono("anterior", "");
  document.getElementById("btn-pagina-siguiente").innerHTML = icono("siguiente", "");
  document.getElementById("btn-pagina-anterior").addEventListener("click", () => mover(-1));
  document.getElementById("btn-pagina-siguiente").addEventListener("click", () => mover(1));
  document.getElementById("btn-cerrar-pagina").addEventListener("click", () => dialogo.close());
  dialogo.addEventListener("click", (ev) => {
    if (ev.target === dialogo) dialogo.close(); // the backdrop
  });
  dialogo.addEventListener("keydown", (ev) => {
    if (ev.key === "ArrowLeft") mover(-1);
    else if (ev.key === "ArrowRight") mover(1);
  });
  dialogo.addEventListener("close", () => (actual = null));
}

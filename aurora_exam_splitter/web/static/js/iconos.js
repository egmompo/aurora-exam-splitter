// The app's icons: small inline SVGs in one stroke style, drawn in the
// surrounding text colour (currentColor). SVG rather than Unicode
// characters: "⚠" turned into a yellow emoji on some systems, and arrows or
// "×" depended on each OS's font.

const TRAZO = 'fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"';

const ICONOS = {
  // magnifier with "−": zoomed in, click for the full header
  zoomMenos: '<circle cx="10.5" cy="10.5" r="6.5"/><path d="M15.5 15.5 21 21M7.5 10.5h6"/>',
  // magnifier with "+": click to zoom in / enlarge
  zoomMas: '<circle cx="10.5" cy="10.5" r="6.5"/><path d="M15.5 15.5 21 21M7.5 10.5h6M10.5 7.5v6"/>',
  // a person: something about a student (doubtful name, no student)
  alumno: '<circle cx="12" cy="8" r="4"/><path d="M4 21c0-4.4 3.6-7 8-7s8 2.6 8 7"/>',
  // an ID card: a student without a Moodle id
  idMoodle: '<rect x="3" y="5" width="18" height="14" rx="2"/><circle cx="9" cy="11" r="2.2"/><path d="M5.8 16.5c.6-1.6 1.8-2.4 3.2-2.4s2.6.8 3.2 2.4M14.5 10h4M14.5 13.5h3"/>',
  // a sheet with a folded corner: a page that may be blank
  pagina: '<path d="M6 3h8l4 4v14H6z"/><path d="M14 3v4h4"/>',
  // a dashed frame: nothing written in the name zone
  zonaVacia: '<rect x="3" y="6" width="18" height="12" rx="1.5" stroke-dasharray="3 2.5"/>',
  // arrow down: go to the end of the list
  abajo: '<path d="M12 4v16M5.5 13.5 12 20l6.5-6.5"/>',
  // chevrons up / down: move up or down a list
  arriba: '<path d="m6 15 6-6 6 6"/>',
  bajar: '<path d="m6 9 6 6 6-6"/>',
  // the processing screen's steps: waiting, running, done
  pendiente: '<circle cx="12" cy="12" r="8"/>',
  enCurso: '<circle cx="12" cy="12" r="8"/><circle cx="12" cy="12" r="3" fill="currentColor"/>',
  hecho: '<path d="m5 12.5 4.5 4.5L19 7.5"/>',
  // cross: remove
  cerrar: '<path d="M6 6l12 12M18 6 6 18"/>',
  // chevrons: go to the next one / the previous one
  siguiente: '<path d="m9 5 7 7-7 7"/>',
  anterior: '<path d="m15 5-7 7 7 7"/>',
  // pages fanned out: see the whole exam
  examen: '<path d="M8 3h10v14H8z"/><path d="M5 6v15h11"/><path d="M11 7.5h4M11 10.5h4"/>',
  // stacked pages: an exam's page count (unusual length)
  paginas: '<path d="M9 3h8l3 3v12H9z"/><path d="M5.5 7v13.5H16"/>',
  // a cover sheet (title lines): a page's look against the first cover
  portada: '<path d="M6 3h12v18H6z"/><path d="M9 7.5h6M9 11h6M9 14.5h3.5"/>',
  // curved arrow back: undo
  deshacer: '<path d="M9 14 4 9l5-5"/><path d="M4 9h10.5a5.5 5.5 0 0 1 0 11H11"/>',
  // plain magnifier: search
  buscar: '<circle cx="10.5" cy="10.5" r="6.5"/><path d="M15.5 15.5 21 21"/>',
  // question mark in a circle: the screen's help
  ayuda: '<circle cx="12" cy="12" r="9"/><path d="M9.3 9.3a2.8 2.8 0 0 1 5.4 1c0 1.9-2.7 2.5-2.7 4"/><path d="M12 17.3v.2"/>',
  // "i" in a circle: what a warning means
  info: '<circle cx="12" cy="12" r="9"/><path d="M12 11v5.5"/><path d="M12 7.6v.2"/>',
  puntos: '<path d="M6 12h.01M12 12h.01M18 12h.01" stroke-width="3.4"/>',
};

// SVG markup for one icon. `clase` "icono" sizes it like the text around it
// (style.css); the corner buttons size their SVG themselves.
export function icono(nombre, clase = "icono") {
  return `<svg class="${clase}" viewBox="0 0 24 24" ${TRAZO} aria-hidden="true">${ICONOS[nombre]}</svg>`;
}

// A card's status line: its reason's icon, then `texto` -- the icon first,
// so two warnings on one card read as two, each saying its kind before
// its words; kept on the same line as the first word (on a narrow card it
// otherwise sat on a line of its own). The ⓘ goes at the line's end, glued
// to the last word (explicaciones.js conExplicacion).
export function textoConIcono(elemento, texto, nombre) {
  const corte = texto.indexOf(" ") + 1 || texto.length;
  const inicio = document.createElement("span");
  inicio.className = "sin-salto";
  inicio.innerHTML = icono(nombre);
  inicio.append(texto.slice(0, corte));
  elemento.replaceChildren(inicio, texto.slice(corte));
}

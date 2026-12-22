// The problems editor («Definir los problemas…» on the upload screen,
// «Cambiar» on the problems screen): one row per file, its pills the
// problems in it. A pill dropped on another row goes in that file (several
// problems, one PDF: «-p3-p4.pdf»); dropped ON another pill it becomes
// another name of that problem («Bonus / extra»: either one read in the
// box); dropped on the last row, a file of its own. A pill's × (on hover
// or focus) removes it; a name's × in a pill of several names splits it
// off. Alt+↑ / Alt+↓ move a focused pill to the row above or below.
// No menus. The problems as the server takes them: {nombres: [[...]],
// archivos: [[...]]} (core/problems.problem_set).

import { icono } from "./iconos.js";

const TIPO_ARRASTRE = "application/x-aurora-editor-problema";
const NOMBRE = /^(\d{1,2}|[\p{L}][\p{L}\p{N}_ ]*)$/u;
const MAXIMO = 12; // as the server: more is a typo, not an exam

let actual = null; // {nombres, archivos, alAceptar, vacioPermitido}

function plano(texto) {
  return texto.normalize("NFKD").replace(/[̀-ͯ]/g, "").toLowerCase();
}

// How a problem reads: «Problema 3», a word as typed.
function nombreProblema(item) {
  return /^\d+$/.test(item) ? `Problema ${item}` : item;
}

// A file's ending, as the server names it: «p3», «bonus», joined «p3-p4».
function sufijo(archivo) {
  return archivo
    .map((x) => (/^\d+$/.test(x) ? `p${x}` : plano(x).replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "")))
    .join("-");
}

// The problems in a sentence, for the upload screen: «1, 2, 3 y 4 juntos,
// 5, Bonus (o extra)».
export function describirProblemas(conjunto) {
  if (!conjunto?.nombres?.length) return "Sin definir: Aurora buscará los números en las casillas.";
  const nombres = new Map(conjunto.nombres.map((n) => [n[0], n]));
  const uno = (x) => {
    const n = nombres.get(x);
    return n.length > 1 ? `${n[0]} (o ${n.slice(1).join(", ")})` : n[0];
  };
  const y = (partes) => (partes.length > 1 ? `${partes.slice(0, -1).join(", ")} y ${partes.at(-1)}` : partes[0]);
  return `Problemas: ${conjunto.archivos.map((a) => (a.length > 1 ? `${y(a.map(uno))} juntos` : uno(a[0]))).join(", ")}.`;
}

// ---------------------------------------------------------------------------
// The model: changes keep it tidy (each file in the exam's order, the files
// by their first problem)
// ---------------------------------------------------------------------------

function orden(item) {
  return actual.nombres.findIndex((n) => n[0] === item);
}

function ordenar() {
  actual.archivos = actual.archivos
    .filter((a) => a.length)
    .map((a) => [...a].sort((x, z) => orden(x) - orden(z)))
    .sort((a, b) => orden(a[0]) - orden(b[0]));
}

function existe(nombre) {
  return actual.nombres.some((n) => n.some((x) => plano(x) === plano(nombre)));
}

function quitarDeSuArchivo(item) {
  actual.archivos = actual.archivos.map((a) => a.filter((x) => x !== item));
}

function anadir(nombre, posicion = actual.nombres.length) {
  actual.nombres.splice(posicion, 0, [nombre]);
  actual.archivos.push([nombre]);
}

// «Del 1 al N»: the numbers not there yet, each among the numbers in order.
function anadirNumeros(n) {
  for (let k = 1; k <= n; k++) {
    if (existe(String(k))) continue;
    const despues = actual.nombres.findIndex((x) => /^\d+$/.test(x[0]) && Number(x[0]) > k);
    anadir(String(k), despues === -1 ? actual.nombres.length : despues);
  }
}

function quitar(item) {
  actual.nombres = actual.nombres.filter((n) => n[0] !== item);
  quitarDeSuArchivo(item);
}

// Into the file at `fila` (several problems, one PDF).
function moverAFila(item, fila) {
  if (!actual.archivos[fila] || actual.archivos[fila].includes(item)) return;
  quitarDeSuArchivo(item); // new arrays, same places: empty ones go when tidied
  actual.archivos[fila].push(item);
}

// A file of its own.
function aParte(item) {
  if (actual.archivos.some((a) => a.length === 1 && a[0] === item)) return;
  quitarDeSuArchivo(item);
  actual.archivos.push([item]);
}

// Dropped on another pill: its names join that problem's.
function comoOtroNombre(item, objetivo) {
  if (item === objetivo) return;
  const suyos = actual.nombres.find((n) => n[0] === item);
  actual.nombres.find((n) => n[0] === objetivo).push(...suyos);
  quitar(item);
}

// A name's × in a pill of several: a problem of its own, in its own file.
function separarNombre(item, nombre) {
  const k = orden(item);
  const nombres = actual.nombres[k];
  const resto = nombres.filter((x) => x !== nombre);
  actual.nombres[k] = resto;
  if (nombre === item) {
    // the pill's first name went: the problem goes by the next one
    actual.archivos = actual.archivos.map((a) => a.map((x) => (x === item ? resto[0] : x)));
  }
  anadir(nombre, k + 1);
}

// ---------------------------------------------------------------------------
// Drawing
// ---------------------------------------------------------------------------

function cambiar(accion) {
  accion();
  ordenar();
  mensaje("");
  pintar();
}

function mensaje(texto) {
  document.getElementById("error-editor-problemas").textContent = texto;
}

function aceptarArrastre(el, alSoltar, clase) {
  const entra = (ev) => {
    if (!ev.dataTransfer.types.includes(TIPO_ARRASTRE)) return;
    ev.preventDefault();
    ev.stopPropagation();
    el.classList.add(clase);
  };
  el.addEventListener("dragenter", entra);
  el.addEventListener("dragover", entra);
  el.addEventListener("dragleave", (ev) => {
    if (!el.contains(ev.relatedTarget)) el.classList.remove(clase);
  });
  el.addEventListener("drop", (ev) => {
    const item = ev.dataTransfer.getData(TIPO_ARRASTRE);
    el.classList.remove(clase);
    if (!item) return;
    ev.preventDefault();
    ev.stopPropagation();
    cambiar(() => alSoltar(item));
  });
}

function pastilla(item, fila) {
  const nombres = actual.nombres.find((n) => n[0] === item);
  const p = document.createElement("span");
  p.className = "pastilla-problema quitable pastilla-editor";
  p.dataset.item = item;
  p.draggable = true;
  p.tabIndex = 0;
  p.setAttribute("role", "button");
  p.setAttribute("aria-label", `${nombres.map(nombreProblema).join(" o ")}. Alt y flechas: a otra fila; Suprimir: quitar`);
  nombres.forEach((nombre, k) => {
    if (k) {
      const barra = document.createElement("span");
      barra.className = "barra-nombres";
      barra.textContent = "/";
      p.append(barra);
    }
    const texto = document.createElement("span");
    texto.textContent = k ? nombre : nombreProblema(nombre);
    const x = document.createElement("button");
    x.type = "button";
    x.className = "quitar-pastilla";
    x.innerHTML = icono("cerrar", "");
    x.title = nombres.length > 1 ? `Separar «${nombre}» en un problema suyo` : `Quitar ${nombreProblema(nombre)}`;
    x.setAttribute("aria-label", x.title);
    x.tabIndex = -1;
    x.addEventListener("click", (ev) => {
      ev.stopPropagation();
      cambiar(() => (nombres.length > 1 ? separarNombre(item, nombre) : quitar(item)));
    });
    p.append(texto, x);
  });
  p.addEventListener("dragstart", (ev) => {
    ev.dataTransfer.setData(TIPO_ARRASTRE, item);
    ev.dataTransfer.effectAllowed = "move";
  });
  p.addEventListener("keydown", (ev) => {
    if (ev.key === "Delete" || ev.key === "Backspace") {
      ev.preventDefault();
      cambiar(() => quitar(item));
      enfocar(null);
    } else if (ev.altKey && (ev.key === "ArrowUp" || ev.key === "ArrowDown")) {
      ev.preventDefault();
      const otra = fila + (ev.key === "ArrowUp" ? -1 : 1);
      cambiar(() => (otra >= actual.archivos.length ? aParte(item) : otra >= 0 && moverAFila(item, otra)));
      enfocar(item);
    }
  });
  aceptarArrastre(p, (arrastrado) => comoOtroNombre(arrastrado, item), "soltar-encima");
  return p;
}

function enfocar(item) {
  const el = item && document.querySelector(`#filas-editor-problemas .pastilla-editor[data-item="${CSS.escape(item)}"]`);
  (el || document.getElementById("input-hasta-problema")).focus();
}

function fila(etiqueta, contenido, clase = "") {
  const f = document.createElement("div");
  f.className = `fila-editor-problemas ${clase}`.trim();
  const nombre = document.createElement("span");
  nombre.className = "archivo-editor-problemas";
  nombre.textContent = etiqueta;
  const pastillas = document.createElement("div");
  pastillas.className = "pastillas-editor-problemas";
  pastillas.append(...contenido);
  f.append(nombre, pastillas);
  return f;
}

function pintar() {
  const filas = [
    fila("…-enunciado.pdf", [textoTenue("La portada y lo impreso (Aurora lo reconoce)")], "fila-enunciado"),
    ...actual.archivos.map((archivo, k) => {
      const f = fila(`…-${sufijo(archivo)}.pdf`, archivo.map((item) => pastilla(item, k)));
      f.dataset.fila = k;
      aceptarArrastre(f, (item) => moverAFila(item, k), "soltar-en-fila");
      return f;
    }),
  ];
  const nueva = document.createElement("div");
  nueva.className = "fila-editor-nueva";
  nueva.textContent = actual.archivos.length
    ? "Suelta aquí una pastilla para que vaya en un PDF suyo"
    : actual.vacioPermitido
      ? "Sin problemas: Aurora buscará los números en las casillas. Añádelos arriba para elegir otros nombres o juntarlos."
      : "Añade los problemas arriba.";
  aceptarArrastre(nueva, aParte, "soltar-en-fila");
  document.getElementById("filas-editor-problemas").replaceChildren(...filas, nueva);
  document.getElementById("btn-aceptar-editor-problemas").disabled = !actual.archivos.length && !actual.vacioPermitido;
}

function textoTenue(texto) {
  const s = document.createElement("span");
  s.className = "nota-ayuda";
  s.textContent = texto;
  return s;
}

// ---------------------------------------------------------------------------
// Opening, adding, closing
// ---------------------------------------------------------------------------

// `conjunto`: the problems to start from (null: none); `hasta`: the
// largest number read in the boxes («Usar estos»: 1 to it), if known;
// `alAceptar(conjunto)`: what to do with them (may throw: its message shows).
export function abrirEditorProblemas({ conjunto, hasta = null, vacioPermitido = false, alAceptar }) {
  actual = {
    nombres: (conjunto?.nombres ?? []).map((n) => [...n]),
    archivos: (conjunto?.archivos ?? []).map((a) => [...a]),
    alAceptar,
    vacioPermitido,
  };
  ordenar();
  const leido = document.getElementById("leido-editor-problemas");
  leido.classList.toggle("oculto", !hasta);
  document.getElementById("texto-leido-editor-problemas").textContent = hasta
    ? `Leído en las casillas de unas hojas: del 1 al ${hasta}.`
    : "";
  document.getElementById("btn-usar-leidos").onclick = () =>
    cambiar(() => {
      actual.nombres = [];
      actual.archivos = [];
      anadirNumeros(hasta);
    });
  document.getElementById("input-hasta-problema").value = String(hasta || 5);
  cerrarNombre();
  mensaje("");
  pintar();
  document.getElementById("dialogo-problemas").showModal();
}

function anadirConNombre() {
  const entrada = document.getElementById("input-nombre-problema");
  const nombre = entrada.value.trim();
  if (!nombre) return cerrarNombre();
  if (!NOMBRE.test(nombre)) return mensaje(`«${nombre}» no es un problema: usa un número o una palabra.`);
  if (existe(nombre)) return mensaje(`«${nombre}» ya está.`);
  if (actual.nombres.length >= MAXIMO) return mensaje(`Como mucho, ${MAXIMO} problemas.`);
  cambiar(() => anadir(/^\d+$/.test(nombre) ? String(Number(nombre)) : nombre));
  entrada.value = "";
  entrada.focus();
}

function cerrarNombre() {
  document.getElementById("campo-nombre-problema").classList.add("oculto");
  document.getElementById("btn-problema-con-nombre").classList.remove("oculto");
}

async function aceptar() {
  try {
    await actual.alAceptar(actual.nombres.length ? { nombres: actual.nombres, archivos: actual.archivos } : null);
    document.getElementById("dialogo-problemas").close();
  } catch (error) {
    mensaje(error.message);
  }
}

export function configurarEditorProblemas() {
  document.getElementById("btn-anadir-hasta").addEventListener("click", () => {
    const n = Number(document.getElementById("input-hasta-problema").value);
    if (!Number.isInteger(n) || n < 1 || n > MAXIMO) return mensaje(`Del 1 al ${MAXIMO}.`);
    cambiar(() => anadirNumeros(n));
  });
  document.getElementById("input-hasta-problema").addEventListener("keydown", (ev) => {
    if (ev.key === "Enter") {
      ev.preventDefault();
      document.getElementById("btn-anadir-hasta").click();
    }
  });
  document.getElementById("btn-problema-con-nombre").addEventListener("click", () => {
    document.getElementById("btn-problema-con-nombre").classList.add("oculto");
    document.getElementById("campo-nombre-problema").classList.remove("oculto");
    document.getElementById("input-nombre-problema").focus();
  });
  document.getElementById("input-nombre-problema").addEventListener("keydown", (ev) => {
    if (ev.key === "Enter") {
      ev.preventDefault();
      anadirConNombre();
    } else if (ev.key === "Escape") {
      ev.preventDefault();
      cerrarNombre();
    }
  });
  document.getElementById("btn-anadir-nombre").addEventListener("click", anadirConNombre);
  document.getElementById("btn-aceptar-editor-problemas").addEventListener("click", aceptar);
  document.getElementById("btn-cancelar-editor-problemas").addEventListener("click", () =>
    document.getElementById("dialogo-problemas").close(),
  );
}

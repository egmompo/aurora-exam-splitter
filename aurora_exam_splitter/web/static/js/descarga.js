// Exportar: how the download is arranged -- the levels as chips joined by
// «›» switches, the «Sin usar» box, the tree of what will be made and its
// two notices (Moodle, how many ZIPs and how big). The server lays it all
// out (POST /api/vista-descarga, web/exportacion.py: the same layout the
// export writes), so this module only draws it and sends the user's changes.
// The arrangement lasts for the run: kept for the next group, gone when the
// app starts again.

import { estado, llamarApi } from "./estado.js";
import { conExplicacion } from "./explicaciones.js";
import { textoConIcono } from "./iconos.js";

let alCambiar = () => {};

// "grupo", "grupo y modelo", "grupo, modelo y estudiante".
function enumerar(palabras) {
  return palabras.length > 1 ? `${palabras.slice(0, -1).join(", ")} y ${palabras.at(-1)}` : palabras[0] ?? "";
}

function titulo(nivel) {
  return estado.vistaDescarga.niveles[nivel]?.titulo ?? nivel;
}

// What a switch does: one ZIP, or one per everything on its left.
function textoCorte(k) {
  const orden = estado.vistaDescarga.estructura.orden;
  return k === 0 ? "un solo ZIP" : `un ZIP por cada ${enumerar(orden.slice(0, k).map((n) => titulo(n).toLowerCase()))}`;
}

function megas(bytes) {
  const mb = bytes / 1e6;
  return `${mb < 10 ? mb.toFixed(1).replace(".", ",") : Math.round(mb)} MB`;
}

// "unos 3,9 MB", or "menos de 1 MB".
function aproximado(bytes) {
  return bytes < 1e6 ? "menos de 1 MB" : `unos ${megas(bytes)}`;
}

// The arrangement the screen shows, as the server sent it back.
function actual() {
  const { orden, sin_usar: sinUsar, corte } = estado.vistaDescarga.estructura;
  return { orden: [...orden], sin_usar: [...sinUsar], corte };
}

// A change: the server lays it out again; the screen follows.
async function cambiar(nueva) {
  estado.estructura = nueva;
  await cargarVista();
  alCambiar();
}

async function cargarVista() {
  const resultado = await llamarApi("/api/vista-descarga", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ estructura: estado.estructura }),
  });
  estado.vistaDescarga = resultado;
  estado.estructura = resultado.estructura; // as made valid for this run
  dibujar();
}

// `nivel` to position `i` of the levels used (from «Sin usar» or another place).
function moverA(nivel, i) {
  const e = actual();
  const desde = e.orden.indexOf(nivel);
  e.sin_usar = e.sin_usar.filter((n) => n !== nivel);
  if (desde >= 0) {
    e.orden.splice(desde, 1);
    if (desde < i) i -= 1;
  }
  e.orden.splice(Math.max(0, Math.min(i, e.orden.length)), 0, nivel);
  return cambiar(e);
}

function aSinUsar(nivel) {
  const e = actual();
  e.orden = e.orden.filter((n) => n !== nivel);
  if (!e.sin_usar.includes(nivel)) e.sin_usar.push(nivel);
  return cambiar(e); // the server keeps the ZIP point within the levels left
}

function ficha(nivel, enUso) {
  const { titulo: nombre, n } = estado.vistaDescarga.niveles[nivel];
  const el = document.createElement("span");
  el.className = "ficha-nivel";
  el.dataset.nivel = nivel;
  el.draggable = true;
  el.tabIndex = 0;
  el.textContent = nombre;
  if (enUso && n != null) {
    const cuenta = document.createElement("span");
    cuenta.className = "cuenta-nivel";
    cuenta.textContent = ` · ${n}`;
    el.append(cuenta);
  }
  el.setAttribute(
    "aria-label",
    enUso
      ? `${nombre}: ${n} carpeta${n === 1 ? "" : "s"}. Flechas para moverla, Suprimir para no usarla.`
      : `${nombre}, sin usar. Intro para usarla.`,
  );
  el.addEventListener("dragstart", (ev) => {
    estado.nivelArrastrado = nivel;
    ev.dataTransfer.effectAllowed = "move";
    ev.dataTransfer.setData("text/plain", nivel);
  });
  el.addEventListener("dragend", () => (estado.nivelArrastrado = null));
  el.addEventListener("keydown", (ev) => {
    const orden = estado.vistaDescarga.estructura.orden;
    const i = orden.indexOf(nivel);
    let accion = null;
    if (enUso && ev.key === "ArrowLeft" && i > 0) accion = () => moverA(nivel, i - 1);
    else if (enUso && ev.key === "ArrowRight" && i < orden.length - 1) accion = () => moverA(nivel, i + 2);
    else if (enUso && (ev.key === "Delete" || ev.key === "Backspace")) accion = () => aSinUsar(nivel);
    else if (!enUso && (ev.key === "Enter" || ev.key === " ")) accion = () => moverA(nivel, orden.length);
    if (!accion) return;
    ev.preventDefault();
    accion().then(() => document.querySelector(`.ficha-nivel[data-nivel="${nivel}"]`)?.focus());
  });
  return el;
}

// The «›» before level number k: on, it reads «un ZIP por cada…» under it.
function interruptor(k) {
  const encendido = estado.vistaDescarga.estructura.corte === k;
  const boton = document.createElement("button");
  boton.type = "button";
  boton.className = "interruptor-zip" + (encendido ? " encendido" : "");
  boton.setAttribute("aria-pressed", String(encendido));
  boton.setAttribute("aria-label", textoCorte(k));
  boton.title = textoCorte(k);
  boton.innerHTML = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="m9 6 6 6-6 6"/></svg>';
  const etiqueta = document.createElement("span");
  etiqueta.className = "etiqueta-interruptor";
  etiqueta.textContent = textoCorte(k);
  boton.append(etiqueta);
  boton.addEventListener("click", () => {
    if (encendido) return;
    const e = actual();
    e.corte = k;
    cambiar(e);
  });
  return boton;
}

// Where a drop over the row lands: before the first chip whose middle is
// right of the pointer.
function posicionEnFila(x) {
  const fichas = [...document.querySelectorAll("#fila-niveles .ficha-nivel")];
  const i = fichas.findIndex((f) => {
    const r = f.getBoundingClientRect();
    return x < r.left + r.width / 2;
  });
  return i < 0 ? fichas.length : i;
}

// Firefox only accepts a drop where the drag was accepted on entering:
// both dragenter and dragover are cancelled.
function aceptarArrastre(zona, alSoltar) {
  const acepta = (ev) => {
    if (!estado.nivelArrastrado) return;
    ev.preventDefault();
    ev.dataTransfer.dropEffect = "move";
    zona.classList.add("arrastrando-encima");
  };
  zona.addEventListener("dragenter", acepta);
  zona.addEventListener("dragover", acepta);
  zona.addEventListener("dragleave", (ev) => {
    if (!zona.contains(ev.relatedTarget)) zona.classList.remove("arrastrando-encima");
  });
  zona.addEventListener("drop", (ev) => {
    ev.preventDefault();
    zona.classList.remove("arrastrando-encima");
    const nivel = estado.nivelArrastrado;
    estado.nivelArrastrado = null;
    if (nivel) alSoltar(nivel, ev);
  });
}

function dibujarFichas() {
  const { orden, sin_usar: sinUsar } = estado.vistaDescarga.estructura;
  const hayNiveles = orden.length + sinUsar.length > 0;
  document.getElementById("editor-niveles").classList.toggle("oculto", !hayNiveles);
  const inicial = document.getElementById("btn-estructura-inicial");
  inicial.classList.toggle("oculto", !hayNiveles);
  inicial.disabled = estado.vistaDescarga.por_defecto; // nothing to put back
  const fila = document.getElementById("fila-niveles");
  const piezas = [];
  // A «›» before each level (the leftmost: one ZIP) and one after the
  // last, then what each PDF is called (the server's corte_maximo and
  // patron_archivo, web/exportacion.py).
  orden.forEach((nivel, k) => piezas.push(interruptor(k), ficha(nivel, true)));
  if (orden.length > 0) piezas.push(interruptor(orden.length));
  const patron = document.createElement("span");
  patron.className = "patron-archivo";
  patron.textContent = estado.vistaDescarga.patron_archivo;
  patron.title = "El nombre de cada PDF";
  piezas.push(patron);
  fila.replaceChildren(...piezas);
  const caja = document.getElementById("sin-usar");
  caja.replaceChildren(...sinUsar.map((n) => ficha(n, false)));
  if (sinUsar.length === 0) {
    const vacia = document.createElement("span");
    vacia.className = "nota-ayuda";
    vacia.textContent = "Arrastra aquí una ficha para no separar por ella";
    caja.append(vacia);
  }
}

// A level with more than VISIBLES items: the first ones, then «··· y N
// más» that shows the rest when clicked.
const VISIBLES = 3;

function hijosVisibles(hijos, crear) {
  if (hijos.length <= VISIBLES + 1) return hijos.map(crear);
  const mas = document.createElement("li");
  mas.className = "mas-arbol";
  const boton = document.createElement("button");
  boton.type = "button";
  boton.className = "btn-enlace";
  const resto = hijos.length - VISIBLES;
  boton.textContent = `··· y ${resto} más`;
  boton.setAttribute("aria-label", `Mostrar ${resto} más`);
  boton.addEventListener("click", () => mas.replaceWith(...hijos.slice(VISIBLES).map((h, i) => crear(h, VISIBLES + i))));
  mas.append(boton);
  return [...hijos.slice(0, VISIBLES).map(crear), mas];
}

// A folder of the tree: open along the first path, so one example shows
// whole; the rest folded.
function nodo(n, abierto) {
  if (!n.hijos) {
    const hoja = document.createElement("li");
    hoja.className = "archivo-arbol";
    hoja.textContent = n.nombre;
    return hoja;
  }
  const li = document.createElement("li");
  const carpeta = document.createElement("details");
  carpeta.open = abierto;
  const resumen = document.createElement("summary");
  resumen.textContent = n.nombre;
  const cuenta = document.createElement("span");
  cuenta.className = "cuenta-arbol";
  cuenta.textContent = ` · ${n.n} PDF`;
  resumen.append(cuenta);
  const lista = document.createElement("ul");
  lista.append(...hijosVisibles(n.hijos, (h, i) => nodo(h, abierto && i === 0)));
  carpeta.append(resumen, lista);
  li.append(carpeta);
  return li;
}

function dibujarArbol() {
  const arbol = document.getElementById("arbol-descarga");
  arbol.replaceChildren(
    ...hijosVisibles(estado.vistaDescarga.zips, (z, i) => {
      const zip = nodo({ nombre: z.nombre, n: z.archivos, hijos: z.arbol }, i === 0);
      zip.classList.add("zip-arbol");
      zip.querySelector("summary .cuenta-arbol").textContent = ` · ${z.archivos} PDF · ${aproximado(z.tamano)}`;
      return zip;
    }),
  );
  const especiales = estado.vistaDescarga.especiales;
  if (especiales) {
    const zip = nodo({ nombre: especiales.nombre, n: especiales.archivos, hijos: especiales.arbol }, false);
    zip.classList.add("zip-arbol", "zip-especiales");
    zip.querySelector("summary .cuenta-arbol").textContent =
      ` · ${especiales.archivos} PDF · aparte, casos especiales`;
    arbol.append(zip);
  }
  const lista = document.createElement("ul");
  lista.append(...arbol.children);
  arbol.replaceChildren(lista);
}

function botonEstudianteAlFinal(texto) {
  const boton = document.createElement("button");
  boton.type = "button";
  boton.className = "btn-enlace";
  boton.textContent = texto;
  boton.addEventListener("click", () => moverA("estudiante", estado.vistaDescarga.estructura.orden.length));
  return boton;
}

function dibujarAvisos() {
  const { zips, moodle } = estado.vistaDescarga;
  const varios = zips.length > 1;
  const avisoMoodle = document.getElementById("aviso-moodle");
  avisoMoodle.className = "aviso-descarga";
  if (moodle === "lista") {
    avisoMoodle.classList.add("bien");
    textoConIcono(avisoMoodle, `Estructura válida para la retroalimentación de Moodle${varios ? " (cada ZIP por separado)" : ""}`, "hecho");
    conExplicacion(avisoMoodle, "descarga-moodle");
  } else if (moodle === "lista-con-carpetas") {
    // Moodle keeps what's below the student's folder as folders of the
    // feedback: it imports, each student sees the PDF one folder down.
    avisoMoodle.classList.add("revisar");
    const debajo = estado.vistaDescarga.debajo_del_estudiante.map((t) => t.toLowerCase());
    textoConIcono(
      avisoMoodle,
      `Estructura válida para la retroalimentación de Moodle, pero cada estudiante verá su PDF dentro de una carpeta de ${enumerar(debajo)}. Mejor con «Estudiante» al final.`,
      "alumno",
    );
    avisoMoodle.append(" ", botonEstudianteAlFinal("Poner «Estudiante» al final"));
    conExplicacion(avisoMoodle, "descarga-debajo-del-estudiante");
  } else if (moodle === "sin-estudiante") {
    avisoMoodle.classList.add("revisar");
    textoConIcono(avisoMoodle, "Estructura no válida para la retroalimentación de Moodle: falta una carpeta por estudiante.", "alumno");
    avisoMoodle.append(" ", botonEstudianteAlFinal("Volver a poner «Estudiante» al final"));
    conExplicacion(avisoMoodle, "descarga-sin-estudiante");
  } else {
    avisoMoodle.classList.add("info-simple");
    textoConIcono(avisoMoodle, "Sin la tabla de la tarea, la estructura no vale para la retroalimentación de Moodle", "idMoodle");
    conExplicacion(avisoMoodle, "descarga-sin-tabla");
  }

  const tamanos = zips.map((z) => z.tamano);
  const menor = Math.min(...tamanos);
  const mayor = Math.max(...tamanos);
  const avisoTamano = document.getElementById("aviso-tamano");
  // More ZIPs than the run's groups or models (whichever is more): more
  // than anyone usually wants to download and upload one by one.
  const habituales = estado.vistaDescarga.zips_habituales;
  const demasiados = zips.length > habituales.n;
  avisoTamano.className = "aviso-descarga " + (demasiados ? "revisar" : "info-simple");
  textoConIcono(
    avisoTamano,
    !varios
      ? `1 ZIP, de ${aproximado(mayor)}`
      : mayor < 1e6 || megas(menor) === megas(mayor)
      ? `${zips.length} ZIP, de ${aproximado(mayor)} cada uno`
      : menor < 1e6
      ? `${zips.length} ZIP, de hasta ${megas(mayor)} cada uno`
      : `${zips.length} ZIP, de entre ${megas(menor).replace(" MB", "")} y ${megas(mayor)} cada uno`,
    "examen",
  );
  if (demasiados) {
    avisoTamano.append(
      habituales.nivel
        ? `. Son más de lo habitual: como mucho, uno por ${habituales.nivel.toLowerCase()} (${habituales.n}).`
        : ". Son más de lo habitual: normalmente basta con uno.",
    );
  }
  conExplicacion(avisoTamano, demasiados ? "descarga-muchos-zip" : "descarga-tamano");
}

function dibujar() {
  dibujarFichas();
  dibujarArbol();
  dibujarAvisos();
}

// The screen as the arrangement is now (the default the first time; the
// one left last, for the next group).
export async function prepararDescarga() {
  await cargarVista();
}

// How many main ZIPs the arrangement makes.
export function numeroDeZips() {
  return estado.vistaDescarga?.zips.length ?? 1;
}

// Once: the drop zones and «Como al principio». `cambio` runs after every
// change (confirmar.js: ZIPs already made no longer match it).
export function configurarDescarga(cambio) {
  alCambiar = cambio;
  aceptarArrastre(document.getElementById("fila-niveles"), (nivel, ev) => moverA(nivel, posicionEnFila(ev.clientX)));
  aceptarArrastre(document.getElementById("sin-usar"), (nivel) => aSinUsar(nivel));
  document.getElementById("btn-estructura-inicial").addEventListener("click", () => cambiar(null));
}

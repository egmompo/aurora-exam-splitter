// Step 4's student search: type part of a name (or an ID), pick a student,
// and the screen jumps to the exam that student is assigned to. Built for
// corrections: after changing a few names, find where someone ended up.

import { destellarTarjeta, nombreDe } from "./asignacion.js";
import { desplazarHasta } from "./avisos.js";
import { estado, mayusculaInicial, normalizar, referenciaPagina } from "./estado.js";
import { icono } from "./iconos.js";
import { mostrarTarjeta } from "./solo-dudoso.js";

const MAXIMO_RESULTADOS = 8;

let resultados = []; // [{alumno, pagina|null}] currently listed
let activo = -1; // keyboard-highlighted row

// Every word typed must appear somewhere in the name or the ID, in any
// order ("perez ana" finds "Ana Pérez").
function buscar(consulta) {
  const palabras = normalizar(consulta).split(/\s+/).filter(Boolean);
  if (palabras.length === 0) return [];
  const paginaDe = new Map(estado.plan.examenes.map((e) => [e.alumno.id_alumno, e.pagina_inicio]));
  return estado.plan.alumnos
    .map((alumno) => ({ alumno, nombre: nombreDe(alumno) }))
    .filter(({ alumno, nombre }) => {
      const texto = normalizar(`${nombre} ${alumno.id_alumno}`);
      return palabras.every((p) => texto.includes(p));
    })
    .sort((a, b) => a.nombre.localeCompare(b.nombre, "es"))
    .slice(0, MAXIMO_RESULTADOS)
    .map(({ alumno, nombre }) => ({ alumno, nombre, pagina: paginaDe.get(alumno.id_alumno) ?? null }));
}

function lista() {
  return document.getElementById("lista-buscar-alumno");
}

function entrada() {
  return document.getElementById("input-buscar-alumno");
}

function cerrarLista() {
  lista().classList.add("oculto");
  entrada().setAttribute("aria-expanded", "false");
  entrada().removeAttribute("aria-activedescendant");
  resultados = [];
  activo = -1;
}

function pintarLista() {
  const ul = lista();
  ul.innerHTML = "";
  if (resultados.length === 0) {
    const vacio = document.createElement("li");
    vacio.className = "sin-resultados";
    vacio.textContent = "Ningún estudiante coincide";
    ul.appendChild(vacio);
  }
  resultados.forEach((r, i) => {
    const li = document.createElement("li");
    li.id = `resultado-buscar-${i}`;
    li.setAttribute("role", "option");
    li.className = r.pagina === null ? "sin-examen" : "";
    if (i === activo) li.classList.add("activo");
    li.setAttribute("aria-selected", String(i === activo));
    const nombre = document.createElement("span");
    nombre.textContent = r.nombre;
    const donde = document.createElement("span");
    donde.className = "donde";
    donde.textContent = r.pagina === null ? "Sin examen" : mayusculaInicial(referenciaPagina(r.pagina));
    li.append(nombre, donde);
    // mousedown, not click: a click would blur the input first, closing the list.
    li.addEventListener("mousedown", (ev) => {
      ev.preventDefault();
      elegir(i);
    });
    ul.appendChild(li);
  });
  ul.classList.remove("oculto");
  entrada().setAttribute("aria-expanded", "true");
  if (activo >= 0) entrada().setAttribute("aria-activedescendant", `resultado-buscar-${activo}`);
  else entrada().removeAttribute("aria-activedescendant");
}

function actualizar() {
  const consulta = entrada().value;
  if (!estado.plan || consulta.trim() === "") {
    cerrarLista();
    return;
  }
  resultados = buscar(consulta);
  activo = resultados.findIndex((r) => r.pagina !== null);
  pintarLista();
}

// Jump to the student's exam. A student without one stays listed, greyed
// out, so "where did they go?" still gets an answer.
function elegir(i) {
  const r = resultados[i];
  if (!r || r.pagina === null) return;
  const tarjeta = document.querySelector(`#asignaciones .miniatura[data-pagina="${r.pagina}"]`);
  if (!tarjeta) return;
  // Hidden by the review modes' filter: shown from now on, then jumped to.
  if (tarjeta.classList.contains("oculto")) {
    mostrarTarjeta("asignaciones", tarjeta, tarjeta.dataset.pagina);
    document.getElementById("barra-zona-nombre").classList.remove("oculto");
  }
  entrada().value = "";
  cerrarLista();
  entrada().blur();
  desplazarHasta(tarjeta);
  destellarTarjeta(r.pagina, "destello");
}

function mover(paso) {
  if (resultados.length === 0) return;
  const elegibles = resultados.map((r, i) => (r.pagina === null ? -1 : i)).filter((i) => i >= 0);
  if (elegibles.length === 0) return;
  const posicion = elegibles.indexOf(activo);
  const siguiente = posicion < 0 ? (paso > 0 ? 0 : elegibles.length - 1) : (posicion + paso + elegibles.length) % elegibles.length;
  activo = elegibles[siguiente];
  pintarLista();
}

export function configurarBuscadorAlumno() {
  document.getElementById("icono-buscar-alumno").innerHTML = icono("buscar");
  const input = entrada();
  input.addEventListener("input", actualizar);
  input.addEventListener("focus", actualizar);
  input.addEventListener("blur", cerrarLista);
  input.addEventListener("keydown", (ev) => {
    if (ev.key === "ArrowDown") {
      ev.preventDefault();
      mover(1);
    } else if (ev.key === "ArrowUp") {
      ev.preventDefault();
      mover(-1);
    } else if (ev.key === "Enter") {
      ev.preventDefault();
      elegir(activo);
    } else if (ev.key === "Escape") {
      input.value = "";
      cerrarLista();
    }
  });
}

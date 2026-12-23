// Step 4 -- matching students to exams: cards, the "Asignar a…" box, reassignment with undo and flash.

import { actualizarHud, renderizarAvisos } from "./avisos.js";
import { mostrarDeshacer } from "./deshacer.js";
import {
  botonConfirmar,
  capitalizarNombre,
  estado,
  filaConConfirmar,
  fijarClases,
  fijarContenido,
  llamarApi,
  mayusculaInicial,
  normalizar,
  reconciliar,
  referenciaPagina,
} from "./estado.js";
import { conExplicacion } from "./explicaciones.js";
import { icono, textoConIcono } from "./iconos.js";
import { filtrarSoloDudoso } from "./solo-dudoso.js";
import {
  actualizarBarraZona,
  actualizarZonasVacias,
  construirVistaEncabezado,
  recorteLateral,
} from "./zona-nombre.js";
import { avisar } from "./dialogo.js";
import { abrirVisor } from "./visor.js";
import { ASIGNACION } from "./selectores.js";

// ---------------------------------------------------------------------------
// Paso 4: asignar alumnos a cada examen (nombre escrito vs. alumno asignado)
// ---------------------------------------------------------------------------

// A flagged card on this screen: what its HUD counts (and what the review
// modes keep, solo-dudoso.js).
export const MARCADA_ASIGNACION = ".sin-estudiante, .sin-moodle, .nombre-dudoso, .zona-vacia";

// Who the exam is assigned to, as plain text (the dropdown went) -- "Sin estudiante" when nobody.
function construirAsignado(examen) {
  const linea = document.createElement("p");
  linea.className = "alumno-asignado" + (examen ? "" : " vacio");
  if (!examen) {
    textoConIcono(linea, "Sin estudiante", "alumno"); // red: a problem
    conExplicacion(linea, "sin-estudiante");
    return linea;
  }
  // The student's icon first: the name is Aurora's choice, not the scan's.
  linea.innerHTML = `<span class="icono-asignado" aria-hidden="true">${icono("alumno", "")}</span>`;
  linea.append(nombreDe(examen.alumno));
  if (examen.grupo) {
    // Its class group, next to the name, not bold.
    const grupo = document.createElement("span");
    grupo.className = "grupo-asignado";
    grupo.textContent = ` · ${examen.grupo}`;
    linea.appendChild(grupo);
  }
  return linea;
}

const MAXIMO_EN_LISTA = 50;

// "Asignar a…": one box instead of the dropdown, like a search engine's.
// Focused empty, it lists what the dropdown led
// with: this exam's best readings ("Sugeridos", with their probability),
// then the students on no exam ("Sin asignar"), and "Dejar sin
// estudiante". Typed into, it searches every student -- every word in the
// name or ID, any order, without accents -- suggested ones first.
// Students on a DIFFERENT exam (worked out when the list opens: the box
// outlives other cards' changes): picking one "steals" them
// (SplitPlan.set_assignment), so they're red, "ya en otro examen", before
// the click. A click or Enter (arrows to move) assigns.
function construirAsignador(pagina, examen) {
  const caja = document.createElement("div");
  caja.className = "buscar-en-tarjeta";
  const entrada = document.createElement("input");
  entrada.type = "search";
  entrada.placeholder = examen ? "Asignar a otro estudiante…" : "Asignar a…";
  entrada.autocomplete = "off";
  entrada.spellcheck = false;
  entrada.setAttribute("role", "combobox");
  entrada.setAttribute("aria-expanded", "false");
  entrada.setAttribute("aria-label", `Asignar un estudiante al examen de la ${referenciaPagina(pagina)}`);
  const lista = document.createElement("ul");
  lista.className = "lista-buscar oculto";
  lista.setAttribute("role", "listbox");
  // Reached with the arrows from the box, never with Tab (Firefox stops on
  // a scrolling list, even an empty, hidden one).
  lista.tabIndex = -1;
  let elegibles = []; // [{id (null: no student), li}] in list order
  let activo = -1;
  let idsAsignadosEnOtroExamen = new Set();

  const actual = examen?.alumno.id_alumno ?? null;
  const sugeridos = estado.plan.sugeridos?.[pagina] || [];
  const probabilidades = estado.plan.probabilidades?.[pagina] || {};
  const porId = new Map(estado.plan.alumnos.map((alumno) => [alumno.id_alumno, alumno]));

  const titulo = (texto) => {
    const li = document.createElement("li");
    li.className = "titulo-lista";
    li.textContent = texto;
    return li;
  };
  const opcion = (id, texto, extra = "") => {
    const li = document.createElement("li");
    li.setAttribute("role", "option");
    const ocupado = id !== null && idsAsignadosEnOtroExamen.has(id);
    if (ocupado) li.classList.add("opcion-asignada");
    const nombre = document.createElement("span");
    nombre.textContent = texto;
    const donde = document.createElement("span");
    donde.className = "donde";
    donde.textContent = [extra, ocupado ? "ya en otro examen" : ""].filter(Boolean).join(" · ");
    li.append(nombre, donde);
    // mousedown, not click: the box's blur would hide the list first.
    li.addEventListener("mousedown", (ev) => {
      ev.preventDefault();
      reasignarAlumno(pagina, id);
    });
    elegibles.push({ id, li });
    return li;
  };
  const aviso = (texto) => {
    const li = document.createElement("li");
    li.className = "sin-resultados";
    li.textContent = texto;
    return li;
  };
  const alumnoOpcion = (id) => {
    const p = probabilidades[id];
    return opcion(id, nombreDe(porId.get(id)), p === undefined || p === null ? "" : porcentaje(p));
  };

  const marcarActivo = () => {
    elegibles.forEach(({ li }, i) => li.classList.toggle("activo", i === activo));
    elegibles[activo]?.li.scrollIntoView({ block: "nearest" });
  };
  const pintar = () => {
    elegibles = [];
    idsAsignadosEnOtroExamen = new Set(
      estado.plan.examenes.filter((e) => e.pagina_inicio !== pagina).map((e) => e.alumno.id_alumno),
    );
    const filas = [];
    const palabras = normalizar(entrada.value).split(/\s+/).filter(Boolean);
    const otro = (id) => id !== actual && porId.has(id);
    if (palabras.length === 0) {
      const suyos = sugeridos.filter(otro);
      const libres = estado.plan.alumnos
        .filter((a) => otro(a.id_alumno) && !idsAsignadosEnOtroExamen.has(a.id_alumno) && !suyos.includes(a.id_alumno))
        .sort((a, b) => nombreDe(a).localeCompare(nombreDe(b), "es"));
      if (suyos.length) filas.push(titulo("Sugeridos (lectura del nombre)"), ...suyos.map(alumnoOpcion));
      if (libres.length) {
        filas.push(titulo("Sin asignar"), ...libres.slice(0, MAXIMO_EN_LISTA).map((a) => alumnoOpcion(a.id_alumno)));
        if (libres.length > MAXIMO_EN_LISTA) filas.push(aviso(`y ${libres.length - MAXIMO_EN_LISTA} más: escribe para buscar`));
      }
      if (actual) filas.push(titulo("Otro"), opcion(null, "Dejar sin estudiante"));
    } else {
      const coincide = (a) => palabras.every((p) => normalizar(`${nombreDe(a)} ${a.id_alumno}`).includes(p));
      const orden = (a) => (sugeridos.includes(a.id_alumno) ? 0 : idsAsignadosEnOtroExamen.has(a.id_alumno) ? 2 : 1);
      const encontrados = estado.plan.alumnos
        .filter((a) => otro(a.id_alumno) && coincide(a))
        .sort((a, b) => orden(a) - orden(b) || nombreDe(a).localeCompare(nombreDe(b), "es"))
        .slice(0, MAXIMO_EN_LISTA);
      filas.push(...encontrados.map((a) => alumnoOpcion(a.id_alumno)));
      if (encontrados.length === 0) filas.push(aviso("Ningún estudiante coincide"));
    }
    lista.replaceChildren(...filas);
    activo = palabras.length && elegibles.length ? 0 : -1;
    marcarActivo();
    lista.classList.remove("oculto");
    entrada.setAttribute("aria-expanded", "true");
  };
  const cerrar = () => {
    lista.classList.add("oculto");
    entrada.setAttribute("aria-expanded", "false");
  };

  entrada.addEventListener("focus", pintar);
  entrada.addEventListener("input", pintar);
  entrada.addEventListener("keydown", (ev) => {
    if (ev.key === "ArrowDown" || ev.key === "ArrowUp") {
      ev.preventDefault();
      if (lista.classList.contains("oculto")) pintar();
      if (elegibles.length) {
        const paso = ev.key === "ArrowDown" ? 1 : -1;
        activo = activo < 0 ? (paso > 0 ? 0 : elegibles.length - 1) : (activo + paso + elegibles.length) % elegibles.length;
        marcarActivo();
      }
    } else if (ev.key === "Enter" && elegibles[activo]) {
      ev.preventDefault();
      reasignarAlumno(pagina, elegibles[activo].id);
    } else if (ev.key === "Escape") {
      entrada.value = "";
      cerrar();
      entrada.blur();
    }
  });
  entrada.addEventListener("blur", cerrar);
  caja.append(entrada, lista);
  return caja;
}

async function reasignarAlumno(pagina, idAlumno) {
  // The exam the picked student is taken from (if any), to flash it and
  // say what happened to it.
  const robadoDe = idAlumno
    ? estado.plan.examenes.find((e) => e.alumno.id_alumno === idAlumno && e.pagina_inicio !== pagina)?.pagina_inicio
    : undefined;
  let numero;
  try {
    numero = await enviarReasignacion(pagina, idAlumno);
  } catch (error) {
    avisar(error.message);
    renderizarAsignacion();
    return;
  }
  renderizarAsignacion();
  destellarTarjeta(pagina, "destello");
  // The exam the student was taken from gets its best free
  // reading instead of none (SplitPlan.set_assignment), doubtful unless
  // the reading is confident in it.
  const reemplazo =
    robadoDe !== undefined
      ? estado.plan.examenes.find((e) => e.pagina_inicio === robadoDe)?.alumno.id_alumno || null
      : null;
  if (robadoDe !== undefined) destellarTarjeta(robadoDe, reemplazo ? "destello" : "destello-error");

  let texto = idAlumno
    ? `${nombreAlumno(idAlumno)} asignado al examen de la ${referenciaPagina(pagina)}.`
    : `El examen de la ${referenciaPagina(pagina)} queda sin estudiante.`;
  if (robadoDe !== undefined) {
    texto += reemplazo
      ? ` El examen de la ${referenciaPagina(robadoDe)} pasa a ${nombreAlumno(reemplazo)}: confírmalo.`
      : ` El examen de la ${referenciaPagina(robadoDe)} queda sin estudiante.`;
  }
  // Undone by the server's copy of the state before it: both exams' students
  // and doubts as they were.
  mostrarDeshacer(texto, numero, renderizarAsignacion);
}

async function enviarReasignacion(pagina, idAlumno) {
  const respuesta = await llamarApi("/api/plan/reasignar", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ pagina, id_alumno: idAlumno || null }),
  });
  estado.plan = respuesta.plan;
  return respuesta.deshacer; // the change's number, for undo
}

// Brief flash on an assign-screen card (no scrolling): see reasignarAlumno.
export function destellarTarjeta(pagina, clase) {
  const tarjeta = document.querySelector(`#asignaciones .miniatura[data-pagina="${pagina}"]`);
  if (!tarjeta) return;
  tarjeta.classList.remove(clase);
  void tarjeta.offsetWidth; // restart the animation if it's still running
  tarjeta.classList.add(clase);
  tarjeta.addEventListener("animationend", () => tarjeta.classList.remove(clase), { once: true });
}

// "92 %" (Spanish spacing); "<1 %" rather than a misleading "0 %".
function porcentaje(p) {
  const valor = Math.round(p * 100);
  return valor < 1 ? "<1 %" : `${valor} %`;
}

// "Nombre Apellidos": Moodle's full name, all in `nombre`.
// Display only (exported folders keep Moodle's own text).
export function nombreDe(alumno) {
  return capitalizarNombre(alumno.nombre);
}

function nombreAlumno(idAlumno) {
  const alumno = estado.plan.alumnos.find((a) => a.id_alumno === idAlumno);
  return alumno ? nombreDe(alumno) : "";
}

// "Confirm this one": keeps the proposed student and clears the doubt --
// undoable too: the doubt comes back.
async function confirmarAlumno(pagina, idAlumno) {
  try {
    const numero = await enviarReasignacion(pagina, idAlumno);
    mostrarDeshacer(`${nombreAlumno(idAlumno)} confirmado en el examen de la ${referenciaPagina(pagina)}.`, numero,
      renderizarAsignacion);
  } catch (error) {
    avisar(error.message);
  }
  renderizarAsignacion();
  destellarTarjeta(pagina, "destello");
}

export function renderizarAsignacion() {
  actualizarBarraZona();
  actualizarZonasVacias();
  const recorte = recorteLateral();
  // Same underlying warnings as the splits screen, rendered again into
  // this screen's own container (see renderizarAvisos' comment) -- the
  // missing Moodle ids matter most right here, while you're already
  // looking at names.
  renderizarAvisos(estado.plan.avisos, "avisos-asignacion");

  const examenPorPagina = {};
  estado.plan.examenes.forEach((examen) => {
    examenPorPagina[examen.pagina_inicio] = examen;
  });

  // The cards stay; each part is rebuilt only when what it shows changed
  // (reconciliar, fijarContenido: a click used to rebuild every card).
  const contenedor = document.getElementById("asignaciones");
  reconciliar(contenedor, estado.plan.boundaries, crearTarjetaAsignacion, (tarjeta, pagina) =>
    actualizarTarjetaAsignacion(tarjeta, pagina, examenPorPagina[pagina] || null, recorte),
  );
  const visibles = filtrarSoloDudoso("asignaciones", {
    tarjetas: contenedor.children,
    marcada: (t) => t.matches(MARCADA_ASIGNACION),
    clave: (t) => t.dataset.pagina,
    idNota: "nota-dudoso-asignacion",
    alCambiar: renderizarAsignacion,
  });
  // The name zone and header height act on the cards: with every card
  // hidden (the review modes' filter with nothing to review) they'd act on nothing.
  // The search stays: it can bring back one.
  document.getElementById("barra-zona-nombre").classList.toggle("oculto", visibles === 0);
  actualizarHudAsignacion();
}

function crearTarjetaAsignacion() {
  const tarjeta = document.createElement("div");
  for (const clase of ["marco-tarjeta", "cuerpo-tarjeta", "hueco-asignador"]) {
    const parte = document.createElement("div");
    parte.className = clase;
    tarjeta.appendChild(parte);
  }
  return tarjeta;
}

// The exam's pages that can carry a name (its odd, front pages: the cover
// and the answer sheets' fronts), for the card's ‹ ›; and all its pages,
// for "Ver el examen".
function paginasDelExamen(pagina) {
  const n = estado.plan.cortes?.[pagina]?.num_paginas ?? 1;
  return Array.from({ length: n }, (_, i) => pagina + i);
}

function frentesDelExamen(pagina) {
  return paginasDelExamen(pagina).filter((p) => p % 2 === 0);
}

// The page a card shows: the one the user stepped to, else -- when the
// cover's name zone is empty (measured from the ink) -- where the name
// was read best (a name written only on an answer sheet), else the cover. Not by comparing scores: a cover's
// handwriting often reads worse than the sheets' even when the name is
// plainly there (01), and a doubtful pick's best page may hold someone
// else's name.
function paginaPorDefecto(pagina, examen) {
  const leida = examen?.pagina_nombre;
  if (leida === null || leida === undefined || leida === pagina) return pagina;
  return estado.zonasVacias.has(pagina) ? leida : pagina;
}

function paginaMostrada(pagina, examen) {
  if (estado.dibujandoZona) return pagina; // the zone is drawn on covers
  const elegida = estado.paginaVista.get(pagina);
  return elegida !== undefined && frentesDelExamen(pagina).includes(elegida) ? elegida : paginaPorDefecto(pagina, examen);
}

function actualizarTarjetaAsignacion(tarjeta, pagina, examen, recorte) {
  const sinEstudiante = !examen;
  // A Moodle id can only be missing when going to Moodle (the assignment's table).
  const sinMoodle = Boolean(examen) && examen.id_moodle === null && estado.plan.salida === "moodle";
  const dudoso = Boolean(examen?.dudoso);
  // Amber while nothing's written in the cover's name zone -- even if the
  // user zoomed in anyway, or is looking at another page.
  const zonaVacia = Boolean(estado.zonaNombre) && !estado.dibujandoZona && estado.zonasVacias.has(pagina);
  fijarClases(
    tarjeta,
    "miniatura" +
      (sinEstudiante ? " sin-estudiante" : "") +
      (sinMoodle ? " sin-moodle" : "") +
      (dudoso ? " nombre-dudoso" : "") +
      (zonaVacia ? " zona-vacia" : ""),
  );
  tarjeta.dataset.pagina = pagina;
  const mostrada = paginaMostrada(pagina, examen);

  const [marco, cuerpo, hueco] = tarjeta.children;
  fijarContenido(
    marco,
    JSON.stringify([estado.zonaNombre, estado.altoCabeceraPedido, recorte, estado.dibujandoZona, mostrada,
      zonaVacia, estado.modoTarjeta.get(pagina), examen?.marcas?.[mostrada]]),
    () => [vistaConNavegacion(pagina, examen, recorte, mostrada)],
  );
  fijarContenido(
    cuerpo,
    JSON.stringify([examen, sinMoodle, mostrada, paginaPorDefecto(pagina, examen), estado.plan.salida]),
    () => contenidoTarjeta(pagina, examen, sinMoodle, mostrada),
  );
  fijarContenido(
    hueco,
    JSON.stringify([examen?.alumno.id_alumno ?? null, estado.plan.sugeridos?.[pagina], estado.plan.probabilidades?.[pagina]]),
    () => [construirAsignador(pagina, examen)],
  );
}

// The header frame, with ‹ › over it to step through the exam's front
// pages (a name written only on an answer
// sheet couldn't be seen), the page shown when it isn't the cover, and a
// button opening the whole exam large.
function vistaConNavegacion(pagina, examen, recorte, mostrada) {
  const vista = construirVistaEncabezado(pagina, recorte, mostrada, examen?.marcas?.[mostrada] ?? {});
  if (estado.dibujandoZona) return vista;
  const frentes = frentesDelExamen(pagina);
  const i = frentes.indexOf(mostrada);
  const boton = (clase, nombreIcono, titulo, accion, activo = true) => {
    const b = document.createElement("button");
    b.type = "button";
    b.className = `btn-vista ${clase}`;
    b.innerHTML = icono(nombreIcono, "");
    b.title = titulo;
    b.setAttribute("aria-label", titulo);
    b.disabled = !activo;
    b.addEventListener("click", accion);
    vista.appendChild(b);
  };
  const ir = (paso) => () => {
    estado.paginaVista.set(pagina, frentes[i + paso]);
    renderizarAsignacion();
  };
  if (frentes.length > 1) {
    boton("ir-anterior", "anterior", "Página anterior del examen", ir(-1), i > 0);
    boton("ir-siguiente", "siguiente", "Página siguiente del examen", ir(1), i < frentes.length - 1);
  }
  boton("ver-examen", "examen", "Ver el examen entero, ampliado", () =>
    abrirVisor({
      paginas: paginasDelExamen(pagina),
      pagina: mostrada,
      sufijo: (k, todas) => `(${k + 1} de ${todas.length} del examen)`,
    }),
  );
  if (mostrada !== pagina) {
    const rotulo = document.createElement("span");
    rotulo.className = "rotulo-pagina";
    rotulo.textContent = mayusculaInicial(referenciaPagina(mostrada));
    vista.appendChild(rotulo);
  }
  return vista;
}

function contenidoTarjeta(pagina, examen, sinMoodle, mostrada) {
  const partes = [];
  // The student's name, large, with its group, on the left; on the same
  // row, to the right, the cover's page in its own file and the model:
  // the page reference finds the exam outside
  // the app too.
  const fila = document.createElement("div");
  fila.className = "fila-asignado";
  const datos = document.createElement("p");
  datos.className = "datos-examen";
  datos.textContent = mayusculaInicial(referenciaPagina(pagina)) + (examen?.modelo ? ` · ${examen.modelo}` : "");
  fila.append(construirAsignado(examen), datos);
  partes.push(fila);

  // Where the name was read, when it isn't the cover.
  const leida = paginaPorDefecto(pagina, examen);
  if (leida !== pagina) {
    const nota = document.createElement("p");
    nota.className = "nota-leido";
    nota.textContent =
      mostrada === leida
        ? `Nombre leído en esta página, no en la portada.`
        : `Nombre leído en la ${referenciaPagina(leida)}, no en la portada.`;
    partes.push(nota);
  }

  if (sinMoodle) {
    const avisoMoodle = document.createElement("p");
    avisoMoodle.className = "stat error";
    textoConIcono(avisoMoodle, "Sin ID en la tarea", "idMoodle");
    conExplicacion(avisoMoodle, "sin-moodle");
    partes.push(avisoMoodle);
  }

  if (examen?.dudoso && !sinMoodle) {
    // Amber, "take a look": the reading may well be right.
    const aviso = document.createElement("p");
    aviso.className = "stat atipico";
    // The reason, and how likely the pick is, in sight: a tooltip with it
    // was confused with the ⓘ's box (its ⓘ explains what the number means).
    const conProbabilidad = examen.probabilidad !== null && examen.probabilidad !== undefined;
    if (examen.grupo_escrito_distinto) {
      // The group written isn't its student's: the names may still be
      // right (students get their group wrong), so the reason, not a %.
      textoConIcono(aviso, `Grupo escrito distinto (${examen.grupo_escrito_distinto})`, "alumno");
      conExplicacion(aviso, "grupo-escrito-distinto");
    } else if (examen.por_descarte) {
      // Likely only because everyone else is taken: its percentage would
      // contradict the amber, so the reason instead.
      textoConIcono(aviso, "Asignado por descarte", "alumno");
      conExplicacion(aviso, "nombre-por-descarte");
    } else {
      textoConIcono(aviso, conProbabilidad ? `Nombre poco seguro (${porcentaje(examen.probabilidad)})` : "Nombre poco seguro", "alumno");
      conExplicacion(aviso, "nombre-dudoso");
    }
    const confirmar = botonConfirmar(`Es ${nombreDe(examen.alumno)}: quitar la duda`, () =>
      confirmarAlumno(pagina, examen.alumno.id_alumno),
    );
    partes.push(filaConConfirmar(aviso, confirmar));
  }
  return partes;
}

// HUD for the assign screen. Each card counts in one row only, most severe
// first (a blank-zone card that also lacks a student counts as "sin estudiante").
function actualizarHudAsignacion() {
  const sel = {
    sinAlumno: ASIGNACION.sinEstudiante,
    sinMoodle: ASIGNACION.sinMoodle,
    dudoso: ASIGNACION.nombreDudoso,
    zonaVacia: "#asignaciones .miniatura.zona-vacia:not(.sin-estudiante):not(.sin-moodle):not(.nombre-dudoso)",
  };
  const contar = (selector) => document.querySelectorAll(selector).length;
  // The count, like the other screens' HUDs: exams with a student, of all.
  const total = estado.plan.boundaries.length;
  const asignados = estado.plan.examenes.length;
  actualizarHud({
    contador: { compacto: `${asignados} de ${total}`, texto: `Asignados: ${asignados} de ${total}`, coincide: null },
    filas: [
      {
        tipo: "error",
        numero: contar(sel.sinAlumno),
        texto: "sin estudiante",
        selector: sel.sinAlumno,
        titulo: "Exámenes sin estudiante asignado: irán al ZIP de casos especiales.",
      },
      {
        tipo: "error",
        numero: contar(sel.sinMoodle),
        texto: "sin ID en la tarea",
        selector: sel.sinMoodle,
        titulo: "Estudiantes sin ID en la tarea: su examen irá al ZIP de casos especiales.",
      },
      {
        tipo: "aviso",
        numero: contar(sel.dudoso),
        texto: "con nombre poco seguro",
        selector: sel.dudoso,
        titulo: "La lectura del nombre no es segura: si es este estudiante, «Confirmar»; si no, elige otro.",
      },
      {
        tipo: "aviso",
        numero: contar(sel.zonaVacia),
        texto: "sin nombre en la zona",
        selector: sel.zonaVacia,
        titulo: "No se ve nada escrito en la zona del nombre: comprueba la cabecera completa.",
      },
    ],
  });
}

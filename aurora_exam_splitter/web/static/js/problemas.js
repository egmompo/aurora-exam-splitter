// The problems step (splitting by problem, asked for on the upload
// screen): a row per exam, a card per answer sheet -- the top of its page
// (the «Problema» box and the answer's first lines), the problem(s) as blue
// pills inside it, like the splits screen's «Corte» --, changed with each
// card's «Asignar a…» box, as on the students screen (the cards aren't
// clickable). Above, the statement's pages, each with where it goes
// («Enunciado», or a problem of the list: a test printed in the
// statement). The server decides everything (GET /api/problemas,
// web/aplicacion/problemas.py); this draws it.

import { actualizarHud } from "./avisos.js";
import { mostrarDeshacer } from "./deshacer.js";
import { avisar } from "./dialogo.js";
import {
  botonConfirmar,
  capitalizarNombre,
  estado,
  filaConConfirmar,
  fijarClases,
  fijarContenido,
  hacerPulsable,
  llamarApi,
  mayusculaInicial,
  normalizar,
  reconciliar,
  referenciaPagina,
} from "./estado.js";
import { conExplicacion } from "./explicaciones.js";
import { icono, textoConIcono } from "./iconos.js";
import { PROBLEMAS } from "./selectores.js";
import { filtrarSoloDudoso } from "./solo-dudoso.js";
import { abrirVisor, repintarVisor } from "./visor.js";

const ENUNCIADO = "Enunciado";
const OTROS = "Otros"; // drafts and anything that isn't a problem's: «-otros.pdf»

// A flagged sheet: what the HUD counts and the review modes keep; an
// exam's row with one (the review modes' skip looks at the rows).
const MARCADA_PROBLEMAS = ".problema-sin-asignar, .problema-distintos, .problema-poco-seguro, .problema-dos";
export const MARCADA_FILA_PROBLEMAS = ".con-aviso";

const CLASE_DUDA = {
  "sin problema": "problema-sin-asignar",
  distintos: "problema-distintos",
  "poco seguro": "problema-poco-seguro",
  "dos problemas": "problema-dos",
};

// How a problem reads on a pill and in the lists: «Problema 3», a word as typed.
function nombreProblema(item) {
  if (item === OTROS) return "Otras hojas";
  return /^\d+$/.test(item) ? `Problema ${item}` : item;
}

async function pedir(ruta, cuerpo) {
  return llamarApi(ruta, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(cuerpo),
  });
}

export async function cargarProblemas() {
  estado.problemas = await llamarApi("/api/problemas");
}

// The exam's pages, for the magnifier's ‹ ›.
// The exam's pages in the magnifier, without those the cleaning removes.
function paginasDe(inicio) {
  const n = estado.plan.cortes?.[inicio]?.num_paginas ?? 1;
  const quitadas = new Set(estado.problemas?.examenes.find((e) => e.inicio === inicio)?.quitadas ?? []);
  return Array.from({ length: n }, (_, i) => inicio + i).filter((p) => !quitadas.has(p));
}

function alumnoDe(inicio) {
  const examen = estado.plan.examenes.find((e) => e.pagina_inicio === inicio);
  return examen ? capitalizarNombre(examen.alumno.nombre) : null;
}

// ---------------------------------------------------------------------------
// The «Asignar a…» box: a sheet's problem, or a statement page's
// destination. Focused empty it lists «Sugeridos» (the likeliest, with
// their probability), the rest of the list and «Enunciado»; typed into, it
// filters. Choosing replaces; «Añadir otro problema a esta hoja» (or
// Mayús+Intro) adds a second one; a sheet with two starts with «Dejar solo …».
// ---------------------------------------------------------------------------

function construirElector({ etiqueta, marcador, actuales, sugeridos = [], conEnunciado, permiteDos, alElegir, extras = [], alJuntar = null }) {
  const caja = document.createElement("div");
  caja.className = "buscar-en-tarjeta";
  const entrada = document.createElement("input");
  entrada.type = "search";
  entrada.placeholder = marcador;
  entrada.autocomplete = "off";
  entrada.spellcheck = false;
  entrada.setAttribute("role", "combobox");
  entrada.setAttribute("aria-expanded", "false");
  entrada.setAttribute("aria-label", etiqueta);
  const lista = document.createElement("ul");
  lista.className = "lista-buscar oculto";
  lista.setAttribute("role", "listbox");
  lista.tabIndex = -1;
  let elegibles = []; // [{eleccion: [items], li}]
  let activo = -1;
  let anadiendo = false;

  const titulo = (texto) => {
    const li = document.createElement("li");
    li.className = "titulo-lista";
    li.textContent = texto;
    return li;
  };
  const opcion = (texto, eleccion, extra = "") => {
    const li = document.createElement("li");
    li.setAttribute("role", "option");
    const nombre = document.createElement("span");
    nombre.textContent = texto;
    const donde = document.createElement("span");
    donde.className = "donde";
    donde.textContent = extra;
    li.append(nombre, donde);
    li.addEventListener("mousedown", (ev) => {
      ev.preventDefault();
      elegir(eleccion);
    });
    elegibles.push({ eleccion, li });
    return li;
  };
  const elegir = (eleccion) => {
    entrada.value = "";
    cerrar();
    if (eleccion === "juntar") {
      alJuntar?.();
      return;
    }
    if (eleccion === "anadir") {
      anadiendo = true;
      entrada.placeholder = "Añadir otro problema…";
      entrada.focus();
      pintar();
      return;
    }
    const final = anadiendo && actuales.length === 1 && !eleccion.includes(actuales[0]) ? [actuales[0], ...eleccion] : eleccion;
    anadiendo = false;
    alElegir(final);
  };
  const pintar = () => {
    elegibles = [];
    const filas = [];
    const palabras = normalizar(entrada.value).split(/\s+/).filter(Boolean);
    const lista_ = estado.problemas.lista;
    const porcentajes = new Map(sugeridos);
    const coincide = (item) => palabras.every((p) => normalizar(nombreProblema(item)).includes(p));
    const otros = lista_.filter((item) => !actuales.includes(item) || anadiendo);
    if (palabras.length === 0) {
      if (permiteDos && actuales.length === 2 && !anadiendo) {
        filas.push(titulo("Esta hoja tiene dos"), ...actuales.map((x) => opcion(`Dejar solo ${nombreProblema(x)}`, [x])));
      }
      const suyos = sugeridos.map(([x]) => x).filter((x) => otros.includes(x) && !(anadiendo && actuales.includes(x)));
      if (suyos.length && !anadiendo) filas.push(titulo("Sugeridos"), ...suyos.map((x) => opcion(nombreProblema(x), [x], `${porcentajes.get(x)} %`)));
      const resto = otros.filter((x) => (anadiendo ? !actuales.includes(x) : !suyos.includes(x)));
      if (resto.length) filas.push(titulo(anadiendo ? "Añadir" : "Otros"), ...resto.map((x) => opcion(nombreProblema(x), [x])));
      if (conEnunciado && !anadiendo) {
        const otras = [];
        if (!actuales.includes(ENUNCIADO)) otras.push(opcion(ENUNCIADO, [ENUNCIADO]));
        if (permiteDos && !actuales.includes(OTROS)) otras.push(opcion("Otras hojas (borrador…)", [OTROS]));
        if (otras.length) filas.push(titulo("No es una respuesta"), ...otras);
      }
      if (permiteDos && !anadiendo && actuales.length === 1 && actuales[0] !== ENUNCIADO && actuales[0] !== OTROS) {
        filas.push(titulo("Dos problemas"), opcion("Añadir otro problema a esta hoja", "anadir"));
      }
      if (extras.length && !anadiendo) filas.push(titulo("Volver"), ...extras.map((x) => opcion(x.texto, x.eleccion)));
    } else {
      const encontrados = [...lista_, ...(conEnunciado && !anadiendo ? [ENUNCIADO, ...(permiteDos ? [OTROS] : [])] : [])].filter(
        (x) => coincide(x) && !(anadiendo && actuales.includes(x)),
      );
      filas.push(...encontrados.map((x) => opcion(nombreProblema(x), [x], porcentajes.has(x) ? `${porcentajes.get(x)} %` : "")));
      if (encontrados.length === 0) {
        const li = document.createElement("li");
        li.className = "sin-resultados";
        li.textContent = "Ninguno coincide";
        filas.push(li);
      }
    }
    lista.replaceChildren(...filas);
    activo = palabras.length && elegibles.length ? 0 : -1;
    marcarActivo();
    lista.classList.remove("oculto");
    entrada.setAttribute("aria-expanded", "true");
  };
  const marcarActivo = () => {
    elegibles.forEach(({ li }, i) => li.classList.toggle("activo", i === activo));
    elegibles[activo]?.li.scrollIntoView({ block: "nearest" });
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
      const { eleccion } = elegibles[activo];
      const sola = (x) => x === ENUNCIADO || x === OTROS; // never one of two
      if (ev.shiftKey && permiteDos && Array.isArray(eleccion) && actuales.length === 1 && !sola(eleccion[0])
          && !sola(actuales[0]) && !actuales.includes(eleccion[0])) {
        anadiendo = true;
      }
      elegir(eleccion);
    } else if (ev.key === "Escape") {
      entrada.value = "";
      anadiendo = false;
      entrada.placeholder = marcador;
      cerrar();
      entrada.blur();
    }
  });
  entrada.addEventListener("blur", () => {
    cerrar();
    anadiendo = false;
    entrada.placeholder = marcador;
  });
  caja.append(entrada, lista);
  return caja;
}

// ---------------------------------------------------------------------------
// Changes
// ---------------------------------------------------------------------------

function texto(eleccion) {
  return eleccion.map(nombreProblema).join(" y ");
}

async function elegirProblemas(pagina, eleccion) {
  try {
    const respuesta = await pedir("/api/problemas/elegir", { pagina, problemas: eleccion });
    estado.problemas = respuesta;
    const que = eleccion.length ? `: ${texto(eleccion)}` : pagina % 2 ? ", mismo problema que la página anterior" : ", sin problema";
    mostrarDeshacer(`${mayusculaInicial(referenciaPagina(pagina))}${que}.`, respuesta.deshacer, recargar);
  } catch (error) {
    avisar(error.message);
  }
  renderizarProblemas();
  repintarVisor();
}

// The × on a sheet's pill: that problem off the sheet (none left: «Sin problema»).
function quitarProblema(hoja, item) {
  elegirProblemas(hoja.pagina, hoja.problemas.filter((x) => x !== item));
}

// A row's pill dropped on a sheet: that problem added (a sheet holds two at
// most; «Enunciado», «Otras hojas» or nothing are replaced).
function anadirProblema(hoja, item) {
  const actuales = hoja.problemas.filter((x) => x !== ENUNCIADO && x !== OTROS);
  if (actuales.includes(item)) return;
  if (actuales.length >= 2) {
    avisar("Una hoja tiene como mucho dos problemas: quita uno con su ×.");
    return;
  }
  elegirProblemas(hoja.pagina, [...actuales, item]);
}

// A back: its own problem(s), dropped or chosen (two at most); none: it
// follows its front again.
function anadirAReverso(reverso, item) {
  const actuales = reverso.propio ? reverso.problemas.filter((x) => x !== OTROS) : [];
  if (actuales.includes(item)) return;
  if (actuales.length >= 2) {
    avisar("Un reverso tiene como mucho dos problemas: quita uno con su ×.");
    return;
  }
  elegirProblemas(reverso.pagina, [...actuales, item]);
}

const TIPO_ARRASTRE = "application/x-aurora-problema";

async function confirmarHoja(pagina, actuales) {
  try {
    const respuesta = await pedir("/api/problemas/confirmar", { pagina });
    estado.problemas = respuesta;
    mostrarDeshacer(`${mayusculaInicial(referenciaPagina(pagina))}: ${texto(actuales)}, confirmado.`, respuesta.deshacer, recargar);
  } catch (error) {
    avisar(error.message);
  }
  renderizarProblemas();
}

async function destinoEnunciado(clase, nombre, destino) {
  try {
    const respuesta = await pedir("/api/problemas/enunciado", { clase, destino });
    estado.problemas = respuesta;
    mostrarDeshacer(`«${nombre}» va a ${destino === ENUNCIADO ? "el enunciado" : nombreProblema(destino)}.`, respuesta.deshacer, recargar);
  } catch (error) {
    avisar(error.message);
  }
  renderizarProblemas();
}

// «Separar esta página» (from the magnifier): a back or a statement sheet
// shown as a card of its own, to give it a problem; «Juntar con su hoja»
// hides it again (its own problem, if any, dropped first).
async function separarPagina(pagina, separar) {
  try {
    const examen = estado.problemas.examenes.find((e) => [...e.reversos, ...e.enunciado].some((x) => x.pagina === pagina));
    const propio = examen && [...examen.reversos, ...examen.enunciado].find((x) => x.pagina === pagina)?.propio;
    if (!separar && propio) await pedir("/api/problemas/elegir", { pagina, problemas: [] });
    const respuesta = await pedir("/api/problemas/separar", { pagina, separar });
    estado.problemas = respuesta;
    const que = separar ? "separada: ya puedes asignarle un problema" : "junto a su hoja otra vez";
    mostrarDeshacer(`${mayusculaInicial(referenciaPagina(pagina))} ${que}.`, respuesta.deshacer, recargar);
  } catch (error) {
    avisar(error.message);
  }
  renderizarProblemas();
  repintarVisor();
}

// After an undo: the server's state back, drawn again.
async function recargar() {
  await cargarProblemas();
  renderizarProblemas();
}

// «Cambiar» the list: the field opens in place; «Aceptar» proposes again.
function abrirCambioDeLista() {
  const editor = document.getElementById("editor-lista-problemas");
  const entrada = document.getElementById("input-lista-problemas");
  entrada.value = estado.problemas.lista_dada ? estado.problemas.lista.join(", ") : "";
  document.getElementById("error-lista-problemas").textContent = "";
  editor.classList.remove("oculto");
  document.getElementById("btn-cambiar-lista").classList.add("oculto");
  entrada.focus();
}

function cerrarCambioDeLista() {
  document.getElementById("editor-lista-problemas").classList.add("oculto");
  document.getElementById("btn-cambiar-lista").classList.remove("oculto");
}

async function aceptarCambioDeLista() {
  try {
    estado.problemas = await pedir("/api/problemas/lista", { texto: document.getElementById("input-lista-problemas").value });
    cerrarCambioDeLista();
    renderizarProblemas();
  } catch (error) {
    document.getElementById("error-lista-problemas").textContent = error.message;
  }
}

export function configurarProblemasPaso() {
  document.getElementById("btn-cambiar-lista").addEventListener("click", abrirCambioDeLista);
  document.getElementById("btn-cancelar-lista").addEventListener("click", cerrarCambioDeLista);
  document.getElementById("btn-aceptar-lista").addEventListener("click", aceptarCambioDeLista);
  document.getElementById("input-lista-problemas").addEventListener("keydown", (ev) => {
    if (ev.key === "Enter") aceptarCambioDeLista();
    if (ev.key === "Escape") cerrarCambioDeLista();
  });
}

// ---------------------------------------------------------------------------
// Drawing
// ---------------------------------------------------------------------------

function pintarLista() {
  const { lista, cuentas } = estado.problemas;
  const total = estado.plan.boundaries.length;
  const contenedor = document.getElementById("lista-problemas");
  contenedor.replaceChildren(
    ...lista.map((item) => {
      const chip = document.createElement("span");
      chip.className = "chip-problema" + (cuentas[item] < total ? " incompleto" : " completo");
      chip.title = `${cuentas[item]} de ${total} exámenes lo tienen`;
      const nombre = document.createElement("strong");
      nombre.textContent = nombreProblema(item);
      const cuantos = document.createElement("span");
      cuantos.textContent = ` ${cuentas[item]} de ${total}`;
      chip.append(nombre, cuantos);
      return chip;
    }),
  );
}

function pintarEnunciado() {
  const clases = estado.problemas.paginas_enunciado;
  const panel = document.getElementById("paginas-enunciado-problemas");
  document.getElementById("plegable-enunciado-problemas").classList.toggle("oculto", clases.length === 0);
  reconciliar(panel, clases.map((c) => c.clase), () => {
    const tarjeta = document.createElement("div");
    tarjeta.className = "miniatura tarjeta-enunciado";
    for (const parte of ["marco-tarjeta", "cuerpo-tarjeta", "hueco-asignador"]) {
      const el = document.createElement("div");
      el.className = parte;
      tarjeta.appendChild(el);
    }
    return tarjeta;
  }, (tarjeta, clave) => {
    const clase = clases.find((c) => c.clase === clave);
    const [marco, cuerpo, hueco] = tarjeta.children;
    fijarContenido(marco, JSON.stringify([clase.pagina_ejemplo, estado.generacion]), () => {
      const img = document.createElement("img");
      img.loading = "lazy";
      img.alt = clase.nombre;
      img.src = `/api/pagina-contraste/${clase.pagina_ejemplo}?dpi=50&v=${estado.generacion}`;
      return [img];
    });
    fijarContenido(cuerpo, JSON.stringify([clase.nombre, clase.num_examenes, clase.destino]), () => {
      const nombre = document.createElement("p");
      nombre.className = "nombre-tipo";
      nombre.textContent = clase.nombre;
      const detalle = document.createElement("p");
      detalle.className = "detalle-tipo";
      detalle.textContent = `En ${clase.num_examenes} ${clase.num_examenes === 1 ? "examen" : "exámenes"} · va a ${clase.destino === ENUNCIADO ? "el enunciado" : nombreProblema(clase.destino)}`;
      return [nombre, detalle];
    });
    fijarContenido(hueco, JSON.stringify([clase.destino, estado.problemas.lista]), () => [
      construirElector({
        etiqueta: `A qué se asigna «${clase.nombre}»`,
        marcador: "Asignar a…",
        actuales: [clase.destino],
        conEnunciado: true,
        permiteDos: false,
        alElegir: ([destino]) => destinoEnunciado(clase.clase, clase.nombre, destino),
      }),
    ]);
  });
}

function crearFila() {
  const fila = document.createElement("section");
  fila.className = "fila-examen-problemas";
  const cabecera = document.createElement("div");
  cabecera.className = "cabecera-examen-problemas";
  const hojas = document.createElement("div");
  hojas.className = "hojas-problemas";
  fila.append(cabecera, hojas);
  return fila;
}

// Where a missing problem most likely starts: the back of the sheet just
// before the next problem of the list this exam has (1 and 3 found, 2
// missing: problem 1's back); none later (the bonus): the last sheet's
// back. A back the cleaning removed: its front. Never a removed page.
function dondeBuscar(examen, item) {
  const lista = estado.problemas.lista;
  const hojas = examen.hojas;
  const inicios = lista
    .slice(lista.indexOf(item) + 1)
    .filter((x) => !examen.faltan.includes(x))
    .map((x) => hojas.find((h) => h.problemas.includes(x))?.pagina)
    .filter((p) => p !== undefined);
  const siguiente = inicios.length ? Math.min(...inicios) : null;
  const antes = siguiente === null ? hojas : hojas.filter((h) => h.pagina < siguiente);
  const hoja = antes[antes.length - 1];
  if (!hoja) {
    // The next problem is on the first sheet: the cover's back, if kept
    const reverso = examen.inicio + 1;
    if (!examen.quitadas.includes(reverso)) return { pagina: reverso, texto: `el reverso de la portada (${referenciaPagina(reverso)})` };
    return { pagina: examen.inicio, texto: referenciaPagina(examen.inicio) };
  }
  const deQue = hoja.problemas.length ? ` de la hoja de ${texto(hoja.problemas)}` : "";
  if (hoja.con_reverso && !hoja.reverso) {
    return { pagina: hoja.pagina + 1, texto: `el reverso${deQue} (${referenciaPagina(hoja.pagina + 1)})` };
  }
  return { pagina: hoja.pagina, texto: `la hoja${deQue} (${referenciaPagina(hoja.pagina)})` };
}

function actualizarFila(fila, inicio) {
  const examen = estado.problemas.examenes.find((e) => e.inicio === inicio);
  fila.dataset.inicio = inicio;
  fijarClases(fila, `fila-examen-problemas${examen.hojas.some((h) => h.duda) ? " con-aviso" : ""}`);
  const [cabecera, hojas] = fila.children;
  const dondeHojas = examen.hojas.map((h) => [h.pagina, h.problemas, h.con_reverso]);
  fijarContenido(cabecera, JSON.stringify([examen.enunciado, examen.faltan, alumnoDe(inicio), estado.problemas.lista, dondeHojas]), () => {
    const titulo = document.createElement("p");
    titulo.className = "titulo-examen-problemas";
    const alumno = alumnoDe(inicio);
    titulo.textContent = `${mayusculaInicial(referenciaPagina(inicio))}${alumno ? ` · ${alumno}` : ""}`;
    // Every problem of the list: found ones blue, missing ones outlined in
    // red; dragged onto a sheet, a pill adds its problem there.
    const pastillas = document.createElement("div");
    pastillas.className = "pastillas-fila";
    pastillas.replaceChildren(
      ...estado.problemas.lista.map((item) => {
        const falta = examen.faltan.includes(item);
        const p = document.createElement("span");
        p.className = "pastilla-problema" + (falta ? " falta" : "");
        p.textContent = nombreProblema(item);
        p.draggable = true;
        p.title = "Arrástralo a una hoja para añadírselo";
        if (falta) {
          // Clicked: the magnifier where it most likely starts
          const donde = dondeBuscar(examen, item);
          p.title = `¿Dónde está? Pulsa para ver ${donde.texto}; o arrástralo a una hoja para añadírselo`;
          p.setAttribute("aria-label", `${nombreProblema(item)}, falta: ver ${donde.texto}`);
          hacerPulsable(p, () => abrirExamen(inicio, dondeBuscar(estado.problemas.examenes.find((e) => e.inicio === inicio), item).pagina));
        }
        p.addEventListener("dragstart", (ev) => {
          ev.dataTransfer.setData(TIPO_ARRASTRE, item);
          ev.dataTransfer.effectAllowed = "copy";
        });
        return p;
      }),
    );
    const partes = [titulo, pastillas];
    const porDestino = new Map();
    examen.enunciado.forEach((e) => porDestino.set(e.destino, (porDestino.get(e.destino) || 0) + 1));
    const resumen = document.createElement("p");
    resumen.className = "resumen-examen-problemas";
    resumen.textContent = [...porDestino].map(([d, n]) => `${d === ENUNCIADO ? "Enunciado" : nombreProblema(d)}: ${n} ${n === 1 ? "hoja" : "hojas"}`).join(" · ");
    if (resumen.textContent) partes.push(resumen);
    return partes;
  });
  // The backs and statement sheets the user separated (from the
  // magnifier) show too, each beside its front: «e»/«h» fronts, «r» backs.
  const reversos = new Map(examen.reversos.map((r) => [r.frente, r]));
  const claves = [];
  examen.enunciado.forEach((e) => {
    if (e.separada) claves.push(`e${e.pagina}`);
    if (reversos.has(e.pagina)) claves.push(`r${e.pagina + 1}`);
  });
  examen.hojas.forEach((h) => {
    claves.push(`h${h.pagina}`);
    if (reversos.has(h.pagina)) claves.push(`r${h.pagina + 1}`);
  });
  reconciliar(hojas, claves, crearTarjeta, (tarjeta, clave) => {
    const pagina = Number(clave.slice(1));
    if (clave[0] === "h") actualizarTarjeta(tarjeta, inicio, examen.hojas.find((h) => h.pagina === pagina));
    else if (clave[0] === "r") actualizarReverso(tarjeta, inicio, examen.reversos.find((r) => r.pagina === pagina));
    else actualizarEnunciadoDelExamen(tarjeta, inicio, examen.enunciado.find((e) => e.pagina === pagina));
  });
}

function crearTarjeta() {
  const tarjeta = document.createElement("div");
  for (const parte of ["marco-tarjeta", "cuerpo-tarjeta", "hueco-asignador"]) {
    const el = document.createElement("div");
    el.className = parte;
    tarjeta.appendChild(el);
  }
  // A row's pill dropped here. Both dragenter and dragover cancelled:
  // Firefox only takes a drop where the drag was accepted on entering.
  const acepta = (ev) => {
    if (!ev.dataTransfer.types.includes(TIPO_ARRASTRE)) return;
    ev.preventDefault();
    ev.dataTransfer.dropEffect = "copy";
    tarjeta.classList.add("arrastre-encima");
  };
  tarjeta.addEventListener("dragenter", acepta);
  tarjeta.addEventListener("dragover", acepta);
  tarjeta.addEventListener("dragleave", (ev) => {
    if (!tarjeta.contains(ev.relatedTarget)) tarjeta.classList.remove("arrastre-encima");
  });
  tarjeta.addEventListener("drop", (ev) => {
    tarjeta.classList.remove("arrastre-encima");
    const item = ev.dataTransfer.getData(TIPO_ARRASTRE);
    if (!item || !tarjeta._soltar) return;
    ev.preventDefault();
    tarjeta._soltar(item);
  });
  return tarjeta;
}

function actualizarTarjeta(tarjeta, inicio, hoja) {
  fijarClases(tarjeta, `miniatura tarjeta-problema${hoja.duda ? ` ${CLASE_DUDA[hoja.duda]}` : ""}`);
  tarjeta.dataset.pagina = hoja.pagina;
  tarjeta._hoja = hoja; // its drop and ×s read the sheet as it is now
  tarjeta._soltar = (item) => anadirProblema(tarjeta._hoja, item);
  const [marco, cuerpo, hueco] = tarjeta.children;
  fijarContenido(marco, JSON.stringify([hoja.pagina, hoja.problemas, estado.generacion]), () => {
    const vista = document.createElement("div");
    vista.className = "marco-miniatura marco-problema";
    const img = document.createElement("img");
    img.loading = "lazy";
    img.alt = `Cabecera de la ${referenciaPagina(hoja.pagina)}`;
    img.src = `/api/encabezado/${hoja.pagina}?alto=0.25&v=${estado.generacion}`;
    reservarAlto(img);
    const pastillas = document.createElement("div");
    pastillas.className = "pastillas-problema";
    pastillas.replaceChildren(
      ...hoja.problemas.map((x) => {
        // The problem, and a × on hover or keyboard focus that takes it off.
        const p = document.createElement("button");
        p.type = "button";
        p.className = "pastilla-problema quitable";
        p.setAttribute("aria-label", `Quitar ${nombreProblema(x)} de esta hoja`);
        const nombre = document.createElement("span");
        nombre.textContent = nombreProblema(x);
        const quitar = document.createElement("span");
        quitar.className = "quitar-pastilla";
        quitar.innerHTML = icono("cerrar", "");
        quitar.title = `Quitar ${nombreProblema(x)} de esta hoja`;
        p.append(nombre, quitar);
        return pastillaQuitable(p, quitar, () => quitarProblema(tarjeta._hoja, x));
      }),
    );
    const lupa = document.createElement("button");
    lupa.type = "button";
    lupa.className = "btn-vista ver-hoja";
    lupa.innerHTML = icono("zoomMas", "");
    lupa.title = `Ver la ${referenciaPagina(hoja.pagina)} ampliada`;
    lupa.setAttribute("aria-label", lupa.title);
    lupa.addEventListener("click", () => abrirExamen(inicio, hoja.pagina));
    vista.append(img, pastillas, lupa);
    return [vista];
  });
  fijarContenido(cuerpo, JSON.stringify([hoja.pagina, hoja.duda, hoja.problemas, hoja.con_reverso, hoja.sugeridos, hoja.reverso]), () => {
    const partes = [];
    const datos = document.createElement("p");
    datos.className = "datos-examen";
    // A back standing in for its front, which the cleaning removed
    datos.textContent = `${mayusculaInicial(referenciaPagina(hoja.pagina))}${hoja.reverso ? " · reverso" : ""}`;
    partes.push(datos);
    if (hoja.duda) {
      const aviso = document.createElement("p");
      aviso.className = "stat atipico";
      const probabilidad = hoja.sugeridos?.[0]?.[1];
      const textoAviso = {
        "sin problema": "Sin problema",
        distintos: "Números distintos",
        "poco seguro": probabilidad !== undefined ? `Problema poco seguro (${probabilidad} %)` : "Problema poco seguro",
        "dos problemas": "Dos problemas en la hoja",
      }[hoja.duda];
      const nombreIcono = { "sin problema": "zonaVacia", distintos: "pagina", "poco seguro": "pagina", "dos problemas": "paginas" }[hoja.duda];
      textoConIcono(aviso, textoAviso, nombreIcono);
      // Its explanation is keyed like its card's class (one line, every key
      // written out: the explanations' check reads them here).
      const clase = CLASE_DUDA[hoja.duda];
      conExplicacion(aviso, clase === "problema-sin-asignar" ? "problema-sin-asignar" : clase === "problema-distintos" ? "problema-distintos" : clase === "problema-dos" ? "problema-dos" : "problema-poco-seguro");
      // «Confirmar» accepts Aurora's proposal: without one there's nothing to accept.
      if (hoja.problemas.length) {
        const confirmar = botonConfirmar(`Es ${texto(hoja.problemas)}: quitar el aviso`, () => confirmarHoja(hoja.pagina, hoja.problemas));
        partes.push(filaConConfirmar(aviso, confirmar));
      } else {
        partes.push(aviso);
      }
    }
    return partes;
  });
  fijarContenido(hueco, JSON.stringify([hoja.problemas, hoja.sugeridos, estado.problemas.lista]), () => [
    construirElector({
      etiqueta: `Problema de la ${referenciaPagina(hoja.pagina)}`,
      marcador: "Asignar a…",
      actuales: hoja.problemas,
      sugeridos: hoja.sugeridos,
      conEnunciado: true,
      permiteDos: true,
      alElegir: (eleccion) => elegirProblemas(hoja.pagina, eleccion),
    }),
  ]);
}

// The × on a removable pill (on hover or keyboard focus), and the pill as a
// button: Intro, Espacio, Suprimir take it off too.
function pastillaQuitable(boton, quitar, accion) {
  quitar.addEventListener("click", (ev) => {
    ev.stopPropagation();
    accion();
  });
  boton.addEventListener("keydown", (ev) => {
    if (["Enter", " ", "Delete", "Backspace"].includes(ev.key)) {
      ev.preventDefault();
      accion();
    }
  });
  return boton;
}

// A separated back without its own problem: its front's, in grey.
function pastillaHeredada(problemas) {
  const p = pastilla(problemas.length ? texto(problemas) : "Sin problema", { heredada: true });
  p.title = "Mismo problema que la página anterior";
  return p;
}

function pastilla(texto, { quitable = false, alQuitar = null, heredada = false } = {}) {
  if (!quitable) {
    const p = document.createElement("span");
    p.className = "pastilla-problema" + (heredada ? " heredada" : "");
    p.textContent = texto;
    return p;
  }
  const p = document.createElement("button");
  p.type = "button";
  p.className = "pastilla-problema quitable";
  p.setAttribute("aria-label", `Quitar ${texto}`);
  const nombre = document.createElement("span");
  nombre.textContent = texto;
  const quitar = document.createElement("span");
  quitar.className = "quitar-pastilla";
  quitar.innerHTML = icono("cerrar", "");
  quitar.title = `Quitar ${texto}`;
  p.append(nombre, quitar);
  return pastillaQuitable(p, quitar, alQuitar);
}

// What a front goes to, for its back's note: its problems, the statement's
// destination, or «sin problema».
function delFrente(examen, frente) {
  const hoja = examen.hojas.find((h) => h.pagina === frente);
  if (hoja) return hoja.problemas.length ? texto(hoja.problemas) : "sin problema";
  const enunciado = examen.enunciado.find((e) => e.pagina === frente);
  return enunciado ? (enunciado.destino === ENUNCIADO ? "Enunciado" : nombreProblema(enunciado.destino)) : "sin problema";
}

// The magnifier over the whole exam; under its buttons, a back's (or a
// statement sheet's) «Separar esta página» and where it goes.
function abrirExamen(inicio, pagina) {
  abrirVisor({
    paginas: paginasDe(inicio),
    pagina,
    sufijo: (k, todas) => `(${k + 1} de ${todas.length} del examen)`,
    // On a back or a statement sheet: «Separar esta página» to give it a
    // problem of its own (its card then shows beside its sheet), or, once
    // separated, where it goes and «Juntar con su hoja».
    pie: (p) => {
      const examen = estado.problemas.examenes.find((e) => e.inicio === inicio);
      const esReverso = (p - inicio) % 2 === 1;
      const delEnunciado = examen.enunciado.find((x) => x.pagina === p);
      // (a back standing in for its removed front is a sheet: its card has the box)
      if ((!esReverso && !delEnunciado) || examen.hojas.some((h) => h.pagina === p)) return null;
      const reverso = examen.reversos.find((r) => r.pagina === p);
      const separada = esReverso ? Boolean(reverso) : delEnunciado.separada;
      const caja = document.createElement("div");
      caja.className = "reverso-en-visor";
      const boton = document.createElement("button");
      boton.type = "button";
      boton.className = separada ? "btn-secundario btn-pequeno" : "btn-secundario btn-pequeno btn-separar";
      boton.textContent = separada ? "Juntar con su hoja" : "Separar esta página";
      boton.title = separada
        ? "Que vuelva a ir con su hoja (o, en el enunciado, adonde dice el panel)"
        : "Para asignarle un problema distinto del de su hoja: aparecerá junto a ella";
      boton.addEventListener("click", () => separarPagina(p, !separada));
      caja.append(boton);
      const nota = (textoNota) => {
        const n = document.createElement("span");
        n.className = "nota-visor";
        n.textContent = textoNota;
        return n;
      };
      if (!esReverso) {
        if (!separada) caja.append(nota(`Se asigna a: ${delEnunciado.destino === ENUNCIADO ? "Enunciado" : nombreProblema(delEnunciado.destino)}`));
        return caja;
      }
      const propios = reverso?.propio ? reverso.problemas : [];
      if (separada) {
        caja.append(construirElector({
          etiqueta: "Asignar este reverso a…",
          marcador: propios.length ? `Asignado a: ${texto(propios)}` : "Asignar este reverso a…",
          actuales: propios,
          conEnunciado: false,
          permiteDos: true,
          alElegir: (eleccion) => elegirProblemas(p, eleccion),
          extras: propios.length ? [{ texto: "Mismo problema que la página anterior", eleccion: [] }] : [],
        }));
      }
      if (!propios.length) caja.append(nota(`Mismo problema que la página anterior (${delFrente(examen, p - 1)})`));
      return caja;
    },
  });
}

// A back's card (rows with something missing): the top of the page, «Con
// su hoja» in grey until it's given its own problem.
function actualizarReverso(tarjeta, inicio, reverso) {
  fijarClases(tarjeta, "miniatura tarjeta-reverso");
  tarjeta.dataset.pagina = reverso.pagina;
  tarjeta._reverso = reverso;
  tarjeta._soltar = (item) => anadirAReverso(tarjeta._reverso, item);
  const [marco, cuerpo, hueco] = tarjeta.children;
  fijarContenido(marco, JSON.stringify([reverso, estado.generacion]), () => {
    const vista = imagenConLupa(inicio, reverso.pagina, `${mayusculaInicial(referenciaPagina(reverso.pagina))}, reverso`);
    const pastillas = vista.querySelector(".pastillas-problema");
    pastillas.replaceChildren(
      ...(reverso.propio
        ? reverso.problemas.map((x) =>
            pastilla(nombreProblema(x), {
              quitable: true,
              alQuitar: () => elegirProblemas(reverso.pagina, tarjeta._reverso.problemas.filter((y) => y !== x)),
            }),
          )
        : [pastillaHeredada(reverso.problemas)]),
    );
    return [vista];
  });
  fijarContenido(cuerpo, JSON.stringify([reverso.pagina, reverso.frente]), () => {
    const datos = document.createElement("p");
    datos.className = "datos-examen";
    datos.textContent = `${mayusculaInicial(referenciaPagina(reverso.pagina))} · reverso`;
    return [datos];
  });
  fijarContenido(hueco, JSON.stringify([reverso, estado.problemas.lista]), () => [
    construirElector({
      etiqueta: `Problema de la ${referenciaPagina(reverso.pagina)} (reverso)`,
      marcador: "Asignar este reverso a…",
      actuales: reverso.propio ? reverso.problemas : [],
      conEnunciado: false,
      permiteDos: true,
      alElegir: (eleccion) => elegirProblemas(reverso.pagina, eleccion),
      alJuntar: () => separarPagina(reverso.pagina, false),
      extras: [
        ...(reverso.propio ? [{ texto: "Mismo problema que la página anterior", eleccion: [] }] : []),
        { texto: "Juntar con su hoja (ocultar)", eleccion: "juntar" },
      ],
    }),
  ]);
}

// A statement sheet's card in its exam's row: the panel's destination
// (grey), or this exam's own.
function actualizarEnunciadoDelExamen(tarjeta, inicio, hoja) {
  fijarClases(tarjeta, "miniatura tarjeta-enunciado-examen");
  tarjeta.dataset.pagina = hoja.pagina;
  tarjeta._soltar = (item) => elegirProblemas(hoja.pagina, [item]);
  const [marco, cuerpo, hueco] = tarjeta.children;
  fijarContenido(marco, JSON.stringify([hoja, estado.generacion]), () => {
    const vista = imagenConLupa(inicio, hoja.pagina, `Enunciado, ${referenciaPagina(hoja.pagina)}`);
    vista.querySelector(".pastillas-problema").replaceChildren(
      hoja.propio
        ? pastilla(nombreProblema(hoja.destino), { quitable: true, alQuitar: () => elegirProblemas(hoja.pagina, []) })
        : pastilla(hoja.destino === ENUNCIADO ? "Enunciado" : nombreProblema(hoja.destino), { heredada: true }),
    );
    return [vista];
  });
  fijarContenido(cuerpo, JSON.stringify([hoja.pagina, hoja.propio]), () => {
    const datos = document.createElement("p");
    datos.className = "datos-examen";
    datos.textContent = `Enunciado: ${referenciaPagina(hoja.pagina)}${hoja.propio ? " (solo en este examen)" : ""}`;
    return [datos];
  });
  fijarContenido(hueco, JSON.stringify([hoja, estado.problemas.lista]), () => [
    construirElector({
      etiqueta: `A qué se asigna la ${referenciaPagina(hoja.pagina)} (enunciado) en este examen`,
      marcador: "En este examen se asigna a…",
      actuales: [hoja.destino],
      conEnunciado: true,
      permiteDos: false,
      alElegir: ([destino]) => elegirProblemas(hoja.pagina, [destino]),
      alJuntar: () => separarPagina(hoja.pagina, false),
      extras: [
        ...(hoja.propio ? [{ texto: "Como en los demás exámenes", eleccion: [] }] : []),
        { texto: "Juntar con su hoja (ocultar)", eleccion: "juntar" },
      ],
    }),
  ]);
}

// The top quarter of a page keeps its place before it loads: rows don't
// jump while scrolling (nor under a drag).
function reservarAlto(img) {
  if (estado.tamanoPagina) img.style.aspectRatio = `${estado.tamanoPagina[0]} / ${estado.tamanoPagina[1] * 0.25}`;
}

// The top of a page with its pills' place (bottom right) and the magnifier
// (top left) over the whole exam.
function imagenConLupa(inicio, pagina, alt) {
  const vista = document.createElement("div");
  vista.className = "marco-miniatura marco-problema";
  const img = document.createElement("img");
  img.loading = "lazy";
  img.alt = alt;
  img.src = `/api/encabezado/${pagina}?alto=0.25&v=${estado.generacion}`;
  reservarAlto(img);
  const pastillas = document.createElement("div");
  pastillas.className = "pastillas-problema";
  const lupa = document.createElement("button");
  lupa.type = "button";
  lupa.className = "btn-vista ver-hoja";
  lupa.innerHTML = icono("zoomMas", "");
  lupa.title = `Ver la ${referenciaPagina(pagina)} ampliada`;
  lupa.setAttribute("aria-label", lupa.title);
  lupa.addEventListener("click", () => abrirExamen(inicio, pagina));
  vista.append(img, pastillas, lupa);
  return vista;
}

export function renderizarProblemas() {
  // «Enunciado aparte»: no list to show or change, nor problems per exam
  const aparte = estado.problemas.modo === "enunciado";
  document.querySelector("#paso-problemas .barra-problemas").classList.toggle("oculto", aparte);
  document.getElementById("paso-problemas").classList.toggle("enunciado-aparte", aparte);
  pintarLista();
  pintarEnunciado();
  const contenedor = document.getElementById("problemas-examenes");
  reconciliar(contenedor, estado.problemas.examenes.map((e) => String(e.inicio)), crearFila, (fila, clave) =>
    actualizarFila(fila, Number(clave)),
  );
  filtrarSoloDudoso("problemas-examenes", {
    tarjetas: contenedor.children,
    marcada: (fila) => fila.matches(MARCADA_FILA_PROBLEMAS),
    clave: (fila) => fila.dataset.inicio,
    idNota: "nota-dudoso-problemas",
    alCambiar: renderizarProblemas,
  });
  actualizarHudProblemas();
}

function actualizarHudProblemas() {
  const contar = (selector) => document.querySelectorAll(selector).length;
  const total = document.querySelectorAll("#problemas-examenes .tarjeta-problema").length;
  const conAviso = document.querySelectorAll(`#problemas-examenes .tarjeta-problema:is(${MARCADA_PROBLEMAS})`).length;
  actualizarHud({
    contador: { compacto: `${total - conAviso} de ${total}`, texto: `Hojas sin aviso: ${total - conAviso} de ${total}`, coincide: null },
    filas: [
      { tipo: "aviso", numero: contar(PROBLEMAS.sinProblema), texto: "sin problema", selector: PROBLEMAS.sinProblema,
        titulo: "Hojas sin problema: no se leyó, o lo leído no basta para proponer uno. Elige uno, u «Otras hojas»." },
      { tipo: "aviso", numero: contar(PROBLEMAS.distintos), texto: "con números distintos", selector: PROBLEMAS.distintos,
        titulo: "La casilla y el principio de la respuesta dicen problemas distintos." },
      { tipo: "aviso", numero: contar(PROBLEMAS.pocoSeguro), texto: "poco seguras", selector: PROBLEMAS.pocoSeguro,
        titulo: "El problema leído no es seguro." },
      { tipo: "aviso", numero: contar(PROBLEMAS.dos), texto: "con dos problemas", selector: PROBLEMAS.dos,
        titulo: "La hoja parece tener dos problemas: irá a los dos archivos." },
    ],
  });
}

// Step 5, only when leaving blank pages out (upload screen's options) --
// reviewing the pages proposed for removal. Only blank pages (removed
// unless kept) and doubtful ones (kept unless removed) are shown: keeping
// a page that could go costs nothing, removing one with an answer on it
// loses that answer, so every proposed removal is on screen. Thumbnails
// have their contrast stretched: faint pencil looks blank otherwise.

import { actualizarHud } from "./avisos.js";
import {
  capitalizarNombre,
  conNombres,
  estado,
  fijarClases,
  fijarContenido,
  hacerPulsable,
  llamarApi,
  mayusculaInicial,
  reconciliar,
  referenciaPagina,
} from "./estado.js";
import { conExplicacion } from "./explicaciones.js";
import { icono, textoConIcono } from "./iconos.js";
import { mostrarPaso } from "./pasos.js";
import { filtrarSoloDudoso } from "./solo-dudoso.js";
import { abrirVisor, paginasDelPdf } from "./visor.js";
import { mostrarDeshacer } from "./deshacer.js";

// The folds under the statement's roles, made once and kept (their cards
// too, like every card here: reconciliar): "dudosas" and "limpias".
const pliegues = new Map();
// The user's own open/closed choice per fold (none yet: its default).
const abiertosPorUsuario = new Map();
// Up to this many doubtful pages, their fold starts open.
const DUDOSAS_ABIERTAS_HASTA = 12;
// The answer faces sorted by how much is written, least first (the bulk
// switch's companion, remembered in this browser).
const CLAVE_ORDEN = "aurora-orden-caras";

export async function irAPaginasBlanco() {
  document.getElementById("tipos-enunciado").replaceChildren();
  document.getElementById("mensaje-blancas").textContent = "";
  document.getElementById("cargando-blancas").classList.remove("oculto");
  mostrarPaso("paso-blancas");
  // After a split edit the server measures the pages again (a few seconds).
  await pedir("/api/paginas-blanco");
}

// "Mínima" and "nadie al volante" (main.js): the proposal as it stands --
// surely blank pages removed, doubtful ones kept -- without showing the
// screen.
export async function cargarPaginasBlanco() {
  estado.paginasBlanco = await llamarApi("/api/paginas-blanco");
}

export function noQuitarNinguna() {
  return pedir("/api/paginas-blanco/ninguna", {}, "No se quita ninguna página.");
}

export function restaurarPropuesta() {
  return pedir("/api/paginas-blanco/propuesta", {}, "Propuesta restaurada.");
}

// A change (`cuerpo`) is undoable: `texto` says what it did, in the undo
// notice; undoing puts the server's copy back (ambers included) and
// reloads the review.
async function pedir(ruta, cuerpo, texto) {
  const opciones = cuerpo === undefined
    ? undefined
    : { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(cuerpo) };
  try {
    estado.paginasBlanco = await llamarApi(ruta, opciones);
    renderizar();
    if (texto) mostrarDeshacer(texto, estado.paginasBlanco.deshacer, recargar);
  } catch (error) {
    document.getElementById("mensaje-blancas").textContent = error.message;
  } finally {
    document.getElementById("cargando-blancas").classList.add("oculto");
  }
}

async function recargar() {
  estado.paginasBlanco = await llamarApi("/api/paginas-blanco");
  renderizar();
}

export function configurarBlancas() {
  const orden = document.getElementById("orden-caras");
  aplicarOrdenGuardado();
  orden.addEventListener("change", () => {
    try {
      localStorage.setItem(CLAVE_ORDEN, orden.value);
    } catch {
      // Not remembered: fine.
    }
    if (estado.paginasBlanco) renderizar();
  });
  document.getElementById("btn-dudosas-mantener").addEventListener("click", () => cambiarDudosas(false));
  document.getElementById("btn-dudosas-quitar").addEventListener("click", () => cambiarDudosas(true));
}

// The answer faces still to look at: doubtful and not decided one by one.
function carasDudosas() {
  return estado.paginasBlanco.examenes.flatMap((e) => e.paginas).filter((p) => p.clase === "dudosa" && !p.decidida);
}

// Every doubtful answer face at once: the
// user then fixes the few exceptions. They stay amber -- none was looked
// at (the server's set_pages doesn't decide them).
function cambiarDudosas(quitar) {
  const paginas = carasDudosas().map((p) => p.pagina);
  if (paginas.length) {
    pedir("/api/paginas-blanco/paginas", { paginas, quitar },
      `${paginas.length} ${paginas.length === 1 ? "cara por revisar" : "caras por revisar"}: ${quitar ? "se quitan" : "se mantienen"}.`);
  }
}

// Two separate boxes, each only with its upload option: the statement
// (what to include of each page of the exam) and the answer sheets' blank
// faces.
function renderizar() {
  const datos = estado.paginasBlanco;
  document.getElementById("caja-enunciado").classList.toggle("oculto", !datos.opciones.enunciado);
  document.getElementById("caja-caras").classList.toggle("oculto", !datos.opciones.hojas);
  if (datos.opciones.enunciado) renderizarEnunciado(datos);
  renderizarCaras(datos);
  actualizarHudBlancas(); // the count shows there only
}

// The faces' order (a setting): "mas" (most written first: the ones to
// keep at the top), "menos" (least: the surely blank ones first) or
// "archivo" (page order). Also «Restablecer la configuración».
const ORDENES = ["mas", "menos", "archivo"];

export function aplicarOrdenGuardado() {
  let guardado = null;
  try {
    guardado = localStorage.getItem(CLAVE_ORDEN);
  } catch {
    // Storage unavailable: the factory setting.
  }
  document.getElementById("orden-caras").value = ORDENES.includes(guardado) ? guardado : estado.fabrica.orden_caras;
}

// Every exam's faces in one grid, each card saying whose exam it is (a
// heading per exam left one card per screen row), by page or by how much is written.
function renderizarCaras(datos) {
  const caras = datos.examenes.flatMap((examen) => examen.paginas.map((p) => ({ ...p, examen })));
  const orden = document.getElementById("orden-caras").value;
  if (orden === "mas") caras.sort((a, b) => b.marcas - a.marcas || a.pagina - b.pagina);
  else if (orden === "menos") caras.sort((a, b) => a.marcas - b.marcas || a.pagina - b.pagina);
  const porPagina = new Map(caras.map((c) => [c.pagina, c]));
  const contenedor = document.getElementById("examenes-blancas");
  reconciliar(contenedor, caras.map((c) => c.pagina), crearTarjeta, (el, pagina) => {
    const cara = porPagina.get(pagina);
    actualizarTarjeta(el, cara, { examen: cara.examen });
  });
  document.getElementById("sin-caras").classList.toggle("oculto", caras.length > 0);

  // The bulk switch: its half lit when every face still to look at is set
  // the same way.
  const pendientes = carasDudosas();
  document.getElementById("fila-masivo-caras").classList.toggle("oculto", caras.length === 0);
  const todas = (quitar) => pendientes.length > 0 && pendientes.every((p) => p.quitar === quitar);
  for (const [id, quitar] of [["btn-dudosas-mantener", false], ["btn-dudosas-quitar", true]]) {
    const boton = document.getElementById(id);
    boton.disabled = pendientes.length === 0;
    boton.classList.toggle("activo", todas(quitar));
    boton.setAttribute("aria-pressed", String(todas(quitar)));
  }
  document.getElementById("cuenta-dudosas").textContent = `${pendientes.length} por revisar`;
  // Nothing to review: no bar of greyed-out buttons.
  document.querySelector("#fila-masivo-caras .grupo-herramientas").classList.toggle("oculto", pendientes.length === 0);

  filtrarSoloDudoso("examenes-blancas", {
    tarjetas: contenedor.children,
    marcada: (t) => t.classList.contains("dudosa"),
    clave: (t) => t.dataset.pagina,
    idNota: "nota-dudoso-blancas",
    alCambiar: renderizar,
    textoNada: "Ninguna cara por revisar.",
  });
}

// The statement: the exam's pages by role -- from the originals, or by
// position without them (the cover's back) -- one card each with
// Mantener/Quitar for every exam at once, grouped by model when there are
// several; below, the pages of the roles being removed that are doubtful
// (kept unless removed) or blank (they go), each in a fold.
function renderizarEnunciado(datos) {
  document.getElementById("nota-enunciado").textContent = datos.con_originales
    ? "Cada página se ha reconocido por su original. Elige qué incluir en los PDF de los estudiantes."
    : "Sin los originales del examen, se toma como enunciado el reverso de la portada.";
  document.getElementById("nota-enunciado-anterior").classList.toggle("oculto", !datos.enunciado_como_antes);
  const porId = Object.fromEntries(datos.tipos.map((t) => [t.tipo, t]));
  const grupos = datos.grupos.length ? datos.grupos : [{ modelo: null, tipos: [] }];
  const secciones = grupos.map((grupo, i) => {
    const seccion = document.createElement("section");
    seccion.className = "grupo-roles";
    if (grupos.length > 1) {
      const titulo = document.createElement("h4");
      titulo.textContent = grupo.modelo ?? "Todos los exámenes";
      seccion.appendChild(titulo);
    }
    const fila = document.createElement("div");
    fila.className = "miniaturas-grid";
    if (i === 0 && datos.portada) fila.appendChild(tarjetaRol({ ...datos.portada, tipo: "portada", nombre: "Portada" }, true));
    grupo.tipos.forEach((id) => fila.appendChild(tarjetaRol(porId[id], false)));
    seccion.appendChild(fila);
    return seccion;
  });
  document.getElementById("tipos-enunciado").replaceChildren(...secciones);

  const quitados = datos.tipos.filter((t) => t.quitar);
  const dudosas = quitados.flatMap((t) => t.paginas.filter((p) => p.clase === "dudosa"));
  const limpias = quitados.flatMap((t) => t.paginas.filter((p) => p.clase !== "dudosa"));
  const debajo = document.getElementById("paginas-enunciado");
  const mostrar = [];
  if (dudosas.length) mostrar.push(plegableDudosas(dudosas));
  if (limpias.length) mostrar.push(plegableLimpias(limpias));
  // Kept elements: only re-attached, in this order.
  if (mostrar.length !== debajo.children.length || mostrar.some((el, i) => debajo.children[i] !== el)) {
    debajo.replaceChildren(...mostrar);
  }
}

// A fold made once and kept: its summary, its grid of page cards. Its
// open state: the user's choice, else `abiertoPorDefecto`.
function pliegue(clave) {
  if (!pliegues.has(clave)) {
    const detalles = document.createElement("details");
    detalles.className = "info-colapsable pliegue-paginas";
    const resumen = document.createElement("summary");
    const rejilla = document.createElement("div");
    rejilla.className = "miniaturas-grid";
    detalles.append(resumen, rejilla);
    // Only the user's own toggles are remembered (a summary click), not
    // the default being applied.
    resumen.addEventListener("click", () => abiertosPorUsuario.set(clave, !detalles.open));
    pliegues.set(clave, { detalles, resumen, rejilla });
  }
  return pliegues.get(clave);
}

function abrir(clave, detalles, abiertoPorDefecto) {
  const abierto = abiertosPorUsuario.get(clave) ?? abiertoPorDefecto;
  if (detalles.open !== abierto) detalles.open = abierto;
}

function rellenar(rejilla, paginas, opciones) {
  const porPagina = new Map(paginas.map((p) => [p.pagina, p]));
  reconciliar(rejilla, paginas.map((p) => p.pagina), crearTarjeta, (el, pagina) =>
    actualizarTarjeta(el, porPagina.get(pagina), opciones),
  );
}

// The doubtful pages of the roles being removed, folded like the blank
// ones and looking the same, an amber dot in the title (a long pack couldn't be folded, and the two looked
// different), with the whole pack at once in the title row -- often all
// alike, a stray mark on every cover's back. Their cards need no
// "Dudosa" line: the title says it. Open when short.
function plegableDudosas(dudosas) {
  const { detalles, resumen, rejilla } = pliegue("dudosas");
  detalles.classList.add("aviso");
  const titulo = document.createElement("span");
  titulo.className = "titulo-pliegue";
  const punto = document.createElement("span");
  punto.className = "punto-aviso";
  titulo.append(punto, `Con algo escrito (${dudosas.length}): se mantienen salvo que las quites`);
  const botones = document.createElement("span");
  botones.className = "grupo-botones";
  const paginas = dudosas.map((p) => p.pagina);
  for (const [texto, quitar, clase] of [["Mantener todas", false, "btn-secundario btn-pequeno"],
                                        ["Quitar todas", true, "btn-secundario btn-pequeno btn-peligro"]]) {
    const boton = document.createElement("button");
    boton.type = "button";
    boton.className = clase;
    boton.textContent = texto;
    boton.addEventListener("click", (ev) => {
      ev.preventDefault(); // a button in the summary: not a fold toggle,
      ev.stopPropagation(); // nor a choice of the user's about the fold
      pedir("/api/paginas-blanco/paginas", { paginas, quitar },
        `${paginas.length} ${paginas.length === 1 ? "página" : "páginas"} con algo escrito: ${quitar ? "se quitan" : "se mantienen"}.`);
    });
    botones.appendChild(boton);
  }
  resumen.replaceChildren(titulo, botones);
  abrir("dudosas", detalles, dudosas.length <= DUDOSAS_ABIERTAS_HASTA);
  rellenar(rejilla, dudosas, { sinAviso: true });
  return detalles;
}

function plegableLimpias(limpias) {
  const { detalles, resumen, rejilla } = pliegue("limpias");
  const titulo = document.createElement("span");
  titulo.className = "titulo-pliegue";
  titulo.textContent = `Ver ${limpias.length === 1 ? "la página en blanco que se quita" : `las ${limpias.length} páginas en blanco que se quitan`}`;
  resumen.replaceChildren(titulo);
  abrir("limpias", detalles, false);
  rellenar(rejilla, limpias, {});
  return detalles;
}

// One page role of the statement, for every exam at once: an example page,
// how many exams have it and how many students wrote on it, and the
// Mantener/Quitar switch, like the pages'. The cover's removal takes every
// cover, written or not.
function tarjetaRol(rol, esPortada) {
  const el = document.createElement("div");
  el.className = "miniatura tarjeta-rol";

  const img = document.createElement("img");
  img.loading = "lazy";
  if (estado.tamanoPagina) img.style.aspectRatio = `${estado.tamanoPagina[0]} / ${estado.tamanoPagina[1]}`;
  img.src = `/api/pagina-contraste/${rol.pagina_ejemplo}?dpi=50&v=${estado.generacion}`;
  img.alt = rol.nombre;
  el.appendChild(img);

  el.appendChild(botonLupa(rol.pagina_ejemplo, `Ver un ejemplo de «${rol.nombre}» ampliado`));

  const nombre = document.createElement("p");
  nombre.textContent = rol.nombre;
  el.appendChild(nombre);

  // Two short lines, not one wrapping anywhere.
  const cuenta = document.createElement("p");
  cuenta.className = "nota-ayuda";
  cuenta.textContent = `En ${rol.num_examenes} ${rol.num_examenes === 1 ? "examen" : "exámenes"}`;
  el.appendChild(cuenta);
  if (!esPortada) {
    const escritas = document.createElement("p");
    escritas.className = "nota-ayuda";
    escritas.textContent = `${rol.num_con_marcas} con algo escrito`;
    el.appendChild(escritas);
  }

  // The warning and the switch, at the card's foot (pieTarjeta).
  const pie = pieTarjeta();
  if (!esPortada && !rol.sugerencia_quitar) {
    // Most students wrote here: it may well be an answer page (a test).
    const aviso = document.createElement("p");
    aviso.className = "stat atipico";
    textoConIcono(aviso, "La mayoría escribe aquí", "pagina");
    conExplicacion(aviso, "mayoria-escribe");
    pie.appendChild(aviso);
  }
  if (esPortada && rol.quitar) {
    const nota = document.createElement("p");
    nota.className = "nota-ayuda";
    nota.textContent = "Se quitan todas, con el nombre y la nota del estudiante.";
    pie.appendChild(nota);
  }

  const elegir = (quitar) => {
    if (quitar !== rol.quitar) {
      // Removing a page brings its written-on copies into the doubtful
      // fold: open it (whatever its size or earlier state), or they'd go
      // unseen. The user can fold it again.
      if (quitar) abiertosPorUsuario.set("dudosas", true);
      pedir("/api/paginas-blanco/tipo", { tipo: rol.tipo, quitar },
        `«${rol.nombre}»: ${quitar ? "se quita" : "se mantiene"} en todos los exámenes.`);
    }
  };
  pie.appendChild(interruptor(rol.quitar, rol.nombre, elegir));
  el.appendChild(pie);
  // A click anywhere on the card toggles it, like the pages'.
  el.title = rol.quitar ? "Clic para mantenerla en todos los exámenes" : "Clic para quitarla de todos los exámenes";
  hacerPulsable(el, () => elegir(!rol.quitar));
  return el;
}

// Whose exam a face is: its student (and whether that pick is still
// doubtful, the assign step); without names, its number in the download
// ("Examen 0005", as its numbered PDF).
function textoExamen(examen) {
  if (!conNombres()) {
    const n = estado.plan.boundaries.indexOf(examen.pagina_inicio) + 1;
    return `Examen ${String(n).padStart(4, "0")}`;
  }
  if (!examen.alumno) return "Sin estudiante";
  const dudoso = estado.plan.examenes.some((e) => e.pagina_inicio === examen.pagina_inicio && e.dudoso);
  return `${capitalizarNombre(examen.alumno)}${dudoso ? " (nombre poco seguro)" : ""}`;
}

// One page card, made once per page: its thumbnail, the magnifier, its
// text and its foot (warning + switch), which the updates fill in. Its
// click reads the card's current data (`el._datos`): the card outlives
// many changes.
function crearTarjeta(pagina) {
  const el = document.createElement("div");
  const img = document.createElement("img");
  img.loading = "lazy";
  if (estado.tamanoPagina) img.style.aspectRatio = `${estado.tamanoPagina[0]} / ${estado.tamanoPagina[1]}`;
  img.src = `/api/pagina-contraste/${pagina}?dpi=50&v=${estado.generacion}`;
  img.alt = mayusculaInicial(referenciaPagina(pagina));
  el.appendChild(img);
  el.appendChild(botonLupa(pagina, `Ver la ${referenciaPagina(pagina)} ampliada`));
  const textos = document.createElement("div");
  textos.className = "textos-tarjeta";
  el.appendChild(textos);
  el.appendChild(pieTarjeta());
  // A click anywhere on the card flips its switch, amber or not, as a
  // click changes things on every review screen; a doubtful card's
  // «Confirmar» keeps it as it is (one rule everywhere).
  hacerPulsable(el, () => {
    const { datos } = el._datos;
    elegirPagina(datos.pagina, !datos.quitar);
  });
  return el;
}

function elegirPagina(pagina, quitar) {
  return pedir("/api/paginas-blanco/pagina", { pagina, quitar },
    `${mayusculaInicial(referenciaPagina(pagina))}: ${quitar ? "se quita" : "se mantiene"}.`);
}

function actualizarTarjeta(el, datos, { sinAviso = false, examen = null } = {}) {
  const dudosa = datos.clase === "dudosa" && !datos.decidida;
  el._datos = { datos, dudosa };
  // Grey cards; what happens to the page is the switch's colour -- blue
  // half "Mantener", red half "Quitar" -- so
  // amber (doubtful) and red (problem) cards still stand out.
  fijarClases(el, "miniatura tarjeta-blanca" + (dudosa ? " dudosa" : ""));
  el.dataset.pagina = datos.pagina;
  el.title = datos.quitar ? "Clic para mantenerla" : "Clic para quitarla";
  const [, , textos, pie] = el.children;
  const deQuien = examen ? textoExamen(examen) : null;
  const rotulo = `${mayusculaInicial(referenciaPagina(datos.pagina))} · ${datos.nombre_tipo}`;
  fijarContenido(textos, JSON.stringify([deQuien, rotulo]), () => {
    const partes = [];
    if (deQuien) {
      const linea = document.createElement("p");
      linea.className = "examen-de-pagina";
      linea.textContent = deQuien;
      partes.push(linea);
    }
    const etiqueta = document.createElement("p");
    etiqueta.textContent = rotulo;
    partes.push(etiqueta);
    return partes;
  });
  fijarContenido(pie, JSON.stringify([dudosa && !sinAviso, datos.quitar, dudosa]), () => {
    const partes = [];
    if (dudosa) {
      // «Confirmar»: fine as the switch says -- on the warning's row, after
      // its ⓘ, as on every screen (the fold's cards have no warning line:
      // there it stands alone); above the switch, so the switches of a row
      // stay level. Its click isn't the card's.
      const confirmar = document.createElement("button");
      confirmar.type = "button";
      confirmar.className = "btn-secundario btn-pequeno btn-confirmar-pagina";
      confirmar.textContent = "Confirmar";
      confirmar.title = datos.quitar ? "Está bien quitarla: quitar la duda" : "Está bien mantenerla: quitar la duda";
      confirmar.addEventListener("click", (ev) => {
        ev.stopPropagation();
        elegirPagina(datos.pagina, datos.quitar);
      });
      const fila = document.createElement("div");
      fila.className = "fila-dudoso";
      if (!sinAviso) {
        const aviso = document.createElement("p");
        aviso.className = "stat atipico";
        textoConIcono(aviso, "Tiene algo escrito", "pagina");
        conExplicacion(aviso, "pagina-dudosa");
        fila.appendChild(aviso);
      }
      fila.appendChild(confirmar);
      partes.push(fila);
    }
    partes.push(interruptor(datos.quitar, mayusculaInicial(referenciaPagina(datos.pagina)), (quitar) => {
      if (dudosa || quitar !== datos.quitar) elegirPagina(datos.pagina, quitar); // on a doubtful one, either half decides
    }));
    return partes;
  });
}

// A card's foot: its warning (if any) right above its switch, pushed to
// the bottom of the card (CSS), so a caption that takes two lines on one
// card doesn't leave the switches of a row at different heights.
function pieTarjeta() {
  const pie = document.createElement("div");
  pie.className = "pie-tarjeta";
  return pie;
}

// The magnifier on a card: opens the page large, contrast-stretched (the
// point is to see faint marks), stepping through its neighbours; its
// click isn't the card's.
function botonLupa(pagina, titulo) {
  const lupa = document.createElement("button");
  lupa.type = "button";
  lupa.className = "btn-vista";
  lupa.innerHTML = icono("zoomMas", "");
  lupa.title = titulo;
  lupa.setAttribute("aria-label", titulo);
  lupa.addEventListener("click", (ev) => {
    ev.stopPropagation();
    abrirVisor({ paginas: paginasDelPdf(), pagina, contraste: true, sufijo: () => "(contraste aumentado)" });
  });
  return lupa;
}

// Mantener | Quitar, the same on every card: the chosen half coloured --
// blue to keep, red to remove. `alElegir(quitar)` gets the half clicked
// (the card's own click is the card's business: stopped here).
function interruptor(quitar, nombre, alElegir) {
  const grupo = document.createElement("div");
  grupo.className = "interruptor";
  grupo.setAttribute("role", "group");
  grupo.setAttribute("aria-label", `${nombre}: ¿mantener o quitar?`);
  for (const [texto, valor] of [["Mantener", false], ["Quitar", true]]) {
    const b = document.createElement("button");
    b.type = "button";
    b.textContent = texto;
    b.className = valor ? "lado-quitar" : "lado-mantener";
    const activo = quitar === valor;
    b.classList.toggle("activo", activo);
    b.setAttribute("aria-pressed", String(activo));
    b.addEventListener("click", (ev) => {
      ev.stopPropagation();
      alElegir(valor);
    });
    grupo.appendChild(b);
  }
  return grupo;
}

// HUD: how many pages go, and the doubtful ones not yet looked at (amber,
// click to go to the next one). Nothing here is a problem: no red row.
function actualizarHudBlancas() {
  const n = estado.paginasBlanco.num_quitadas;
  const selDudosas = "#paso-blancas .tarjeta-blanca.dudosa";
  const dudosas = document.querySelectorAll(selDudosas).length;
  actualizarHud({
    contador: {
      compacto: `${n} a quitar`,
      texto: `Se quitan: ${n}`,
      coincide: null, // a count, nothing compared: neutral
      titulo: "Páginas que se quitarán de los PDF.",
    },
    filas: [
      {
        tipo: "aviso",
        numero: dudosas,
        texto: dudosas === 1 ? "página con algo escrito" : "páginas con algo escrito",
        selector: selDudosas,
        titulo: "Tienen algo escrito o marcado, poco: se mantienen salvo que las quites.",
      },
    ],
  });
}

// Step 5 -- generating/downloading the ZIPs, plus quit/start-over guards and the heartbeat.

import { renderizarAsignacion } from "./asignacion.js";
import { desplazarHasta } from "./avisos.js";
import { contarExamenes, conNombres, estado, hayModelos, llamarApi } from "./estado.js";
import { mostrarPaso } from "./pasos.js";
import { vaciarCampo, vaciarEscaneos } from "./subir.js";
import { preguntar } from "./dialogo.js";

// ---------------------------------------------------------------------------
// Paso 5: confirmar (genera las carpetas y el ZIP en un único paso)
// ---------------------------------------------------------------------------

// "C · Modelo A": a main ZIP's label, its group and/or model.
function etiquetaZip(grupo, modelo) {
  return [grupo, modelo].filter(Boolean).join(" · ");
}

// What makes one ZIP: "por grupo y modelo" / "por grupo" / "por modelo".
function criterioZips(porGrupo, porModelo) {
  return porGrupo && porModelo ? "por grupo y modelo" : porGrupo ? "por grupo" : "por modelo";
}

// The main ZIPs (or the single ZIP's folders) about to be made, as the
// server will (web/app.py confirmar): label -> exams, "Sin grupo" and "Sin
// modelo" last. Without names every split counts, numbered; with them,
// the exams with a student (and, for Moodle, a Moodle id) -- the rest are
// special cases. An exam without a model goes to "Sin modelo".
function zipsPrevistos(porGrupo, porModelo) {
  const lotes = new Map(); // label -> {grupo, modelo, n}
  const contar = (grupo, modelo) => {
    const etiqueta = etiquetaZip(grupo, modelo);
    const lote = lotes.get(etiqueta) ?? { grupo, modelo, n: 0 };
    lote.n += 1;
    lotes.set(etiqueta, lote);
  };
  if (!conNombres()) {
    estado.plan.boundaries.forEach((p) =>
      contar(null, porModelo ? estado.plan.modelo_por_corte?.[p] || "Sin modelo" : null),
    );
  } else {
    estado.plan.examenes.forEach((e) => {
      if (exportaAparte(e)) return; // special cases
      contar(porGrupo ? e.grupo || "Sin grupo" : null, porModelo ? e.modelo || "Sin modelo" : null);
    });
  }
  // The server's order: groups by name ("Sin grupo" last), then models in
  // order of first appearance ("Sin modelo" last).
  const orden = (estado.plan.modelos || []).map((m) => m.nombre);
  const posicion = (m) => (m === "Sin modelo" ? Infinity : Math.max(0, orden.indexOf(m)));
  return [...lotes]
    .sort(([, a], [, b]) =>
      (a.grupo === "Sin grupo") - (b.grupo === "Sin grupo") ||
      (a.grupo || "").localeCompare(b.grupo || "", "es") ||
      posicion(a.modelo) - posicion(b.modelo))
    .map(([etiqueta, { n }]) => [etiqueta, n]);
}

// The download options: split by model and/or
// group, and one ZIP per part (each ready for Moodle) or a single ZIP with
// a folder per part (for grading). Remembered in this browser; storage may
// be unavailable (private mode): then the defaults.
const CLAVE_OPCIONES_DESCARGA = "aurora-opciones-descarga";

function opcionesGuardadas() {
  try {
    return JSON.parse(localStorage.getItem(CLAVE_OPCIONES_DESCARGA) || "{}");
  } catch {
    return {};
  }
}

// An exam with a student that still goes to the special cases: no Moodle
// id (only when going to Moodle). (Without a model: the "Sin modelo" ZIP.)
function exportaAparte(examen) {
  return estado.plan.salida === "moodle" && examen.id_moodle === null;
}

// What the confirm screen's options say, counting only what applies:
// models need two models or more, groups the course table's groups.
function opcionesDescarga() {
  const conModelos = hayModelos();
  const hayGrupos = Boolean(estado.plan.con_grupos);
  return {
    hayModelos: conModelos,
    hayGrupos,
    porModelo: conModelos && document.getElementById("check-separar-modelo").checked,
    porGrupo: hayGrupos && document.getElementById("check-separar-grupo").checked,
    // Only Moodle's bulk upload wants a ZIP per part: otherwise always one.
    unZip: estado.plan.salida !== "moodle" || document.getElementById("radio-un-zip").checked,
  };
}

// The options box: only with models or groups, only the rows that apply,
// as last chosen.
function prepararOpcionesDescarga() {
  const { hayModelos, hayGrupos } = opcionesDescarga();
  const guardadas = opcionesGuardadas();
  document.getElementById("opciones-descarga").classList.toggle("oculto", !(hayModelos || hayGrupos));
  document.getElementById("fila-separar-modelo").classList.toggle("oculto", !hayModelos);
  document.getElementById("fila-separar-grupo").classList.toggle("oculto", !hayGrupos);
  const { fabrica } = estado;
  document.getElementById("check-separar-modelo").checked = guardadas.porModelo ?? fabrica.separar_por_modelo;
  document.getElementById("check-separar-grupo").checked = guardadas.porGrupo ?? fabrica.separar_por_grupo;
  const unZip = guardadas.unZip ?? fabrica.un_solo_zip;
  document.getElementById(unZip ? "radio-un-zip" : "radio-varios-zips").checked = true;
}

// A change of option after generating: the ZIPs made no longer match it,
// so they go (server and screen) and the button generates again.
export function configurarOpcionesDescarga() {
  ["check-separar-modelo", "check-separar-grupo", "radio-varios-zips", "radio-un-zip"].forEach((id) => {
    document.getElementById(id).addEventListener("change", async () => {
      const { porModelo, porGrupo, unZip } = opcionesDescarga();
      try {
        localStorage.setItem(CLAVE_OPCIONES_DESCARGA, JSON.stringify({ porModelo, porGrupo, unZip }));
      } catch {
        // Not remembered: fine.
      }
      if (estado.zipGenerado) {
        await limpiarSalidaConfirmada();
        document.getElementById("resumen-confirmar").textContent = "";
        document.getElementById("nota-descargas").classList.add("oculto");
      }
      renderizarResumenConfirmar();
    });
  });
}

// What's about to be generated, from the options: the ZIPs (or the single
// ZIP's folders), the special cases, and the button's label.
function renderizarResumenConfirmar() {
  const { porModelo, porGrupo, unZip } = opcionesDescarga();
  const lotes = porModelo || porGrupo ? zipsPrevistos(porGrupo, porModelo) : [];
  const unSolo = unZip && lotes.length > 1;
  const aMoodle = estado.plan.salida === "moodle";
  // The two formats name what's split: "por
  // cada grupo", "por cada modelo", or "por cada grupo y modelo".
  const cada = porGrupo && porModelo ? "grupo y modelo" : porGrupo ? "grupo" : "modelo";
  document.getElementById("texto-varios-zips").textContent = `Un ZIP por cada ${cada}, listo para subir a Moodle`;
  document.getElementById("texto-un-zip").textContent = `Un único ZIP con una carpeta por cada ${cada}, listo para corregir`;
  document.getElementById("fila-formato-zip").classList.toggle("oculto", lotes.length < 2 || !aMoodle);
  document.getElementById("fila-guia-subir").classList.toggle("oculto", !aMoodle);
  const textoZips = document.getElementById("texto-zips-confirmar");
  if (!aMoodle) {
    // One ZIP of PDFs: numbered, or named after each student.
    const n = lotes.length ? lotes.reduce((suma, [, k]) => suma + k, 0) : zipsPrevistos(false, false)[0]?.[1] ?? 0;
    const fuerte = document.createElement("strong");
    fuerte.textContent = n;
    textoZips.replaceChildren(
      "Se generará un archivo .zip con ",
      fuerte,
      conNombres()
        ? ` PDF, uno por estudiante («Nombre Apellidos_ID.pdf»)`
        : ` ${n === 1 ? "examen numerado" : "exámenes numerados"} (0001.pdf, 0002.pdf…, en el orden del escaneo)`,
    );
    if (lotes.length >= 2) {
      textoZips.append(`, en una carpeta ${criterioZips(porGrupo, porModelo)}: `);
      lotes.forEach(([etiqueta, k], i) => {
        const nombre = document.createElement("strong");
        nombre.textContent = etiqueta;
        textoZips.append(i === 0 ? "" : i === lotes.length - 1 ? " y " : ", ", nombre, ` (${k})`);
      });
    }
    textoZips.append(".");
  } else if (lotes.length >= 2) {
    textoZips.replaceChildren(
      unSolo
        ? `Se generará un solo ZIP con una carpeta ${criterioZips(porGrupo, porModelo)}, para corregir (dentro, cada estudiante conserva su carpeta de Moodle): `
        : `Se generará un ZIP ${criterioZips(porGrupo, porModelo)}, listos para subir a Moodle: `,
    );
    lotes.forEach(([etiqueta, n], i) => {
      const fuerte = document.createElement("strong");
      fuerte.textContent = etiqueta;
      textoZips.append(i === 0 ? "" : i === lotes.length - 1 ? " y " : ", ", fuerte, ` (${n})`);
    });
    textoZips.append(".");
  } else {
    const fuerte = document.createElement("strong");
    const n = estado.plan.examenes.filter((e) => !exportaAparte(e)).length;
    fuerte.textContent = n;
    textoZips.replaceChildren(
      "Se generará un archivo .zip con ", fuerte, n === 1 ? " carpeta lista para subir a Moodle." : " carpetas listas para subir a Moodle.",
    );
  }

  // Last-checkpoint summary of exactly what's about to happen to the
  // silently-droppable cases, from data already in estado.plan.
  // (Without names nothing goes apart: every exam is in the ZIP, numbered.)
  const numSinEstudiante = conNombres() ? estado.plan.boundaries.length - estado.plan.examenes.length : 0;
  const numSinMoodle = aMoodle ? estado.plan.examenes.filter((e) => e.id_moodle === null).length : 0;
  const avisoPrevio = document.getElementById("aviso-casos-especiales-previo");
  const numEspeciales = numSinEstudiante + numSinMoodle;
  if (numEspeciales > 0) {
    const partes = [];
    if (numSinEstudiante > 0) partes.push(`${contarExamenes(numSinEstudiante)} sin estudiante asignado`);
    if (numSinMoodle > 0) partes.push(`${contarExamenes(numSinMoodle)} sin ID de Moodle`);
    const lista = partes.length > 1 ? `${partes.slice(0, -1).join(", ")} y ${partes.at(-1)}` : partes[0];
    avisoPrevio.textContent = `${lista} se exportará${numEspeciales === 1 ? "" : "n"} aparte, en un ZIP de casos especiales.`;
    avisoPrevio.classList.remove("oculto");
  } else {
    avisoPrevio.classList.add("oculto");
  }
  const variosZips = numEspeciales > 0 || (lotes.length >= 2 && !unSolo);
  // Once generated, the result says what was made: the preview ("Se
  // generará…") and the pages to remove would repeat it in another tense.
  document.getElementById("paso-confirmar").classList.toggle("generado", estado.zipGenerado);
  document.getElementById("btn-confirmar").textContent = estado.zipGenerado
    ? (variosZips ? "Descargar los ZIP de nuevo" : "Descargar ZIP de nuevo")
    : (variosZips ? "Generar y descargar los ZIP" : "Generar y descargar ZIP");
}

export function irAConfirmar() {
  prepararOpcionesDescarga();
  const avisoQuitadas = document.getElementById("aviso-paginas-quitadas");
  const quitadas = estado.quitarPaginas ? (estado.paginasBlanco?.num_quitadas ?? 0) : 0;
  // Removing the covers is the one removal of pages with writing on them
  // (the user's explicit choice): said so here, before generating.
  const portadas = estado.quitarPaginas && estado.paginasBlanco?.portada?.quitar
    ? estado.paginasBlanco.portada.num_examenes
    : 0;
  avisoQuitadas.textContent =
    quitadas === 0
      ? "No se quitará ninguna página de los PDF."
      : `Se ${quitadas === 1 ? "quitará 1 página" : `quitarán ${quitadas} páginas`} de los PDF` +
        (portadas > 0 ? `, incluidas las ${portadas} portadas (con el nombre y la nota del estudiante).` : ".");
  avisoQuitadas.classList.toggle("oculto", !estado.quitarPaginas);

  // How the students were matched, and what's still unconfirmed --
  // information (neutral), not a blocker.
  const avisoNombres = document.getElementById("aviso-nombres-previo");
  const dudosos = estado.plan.examenes.filter((e) => e.dudoso).length;
  avisoNombres.textContent =
    `Estudiantes asignados leyendo los nombres escritos en los exámenes.` +
    (dudosos > 0
      ? ` ${dudosos === 1 ? "1 nombre sigue" : `${dudosos} nombres siguen`} por revisar.`
      : " Todos revisados o con lectura segura.");
  if (dudosos > 0) {
    // Straight back to them: the assign step, at the first doubtful exam.
    const revisar = document.createElement("button");
    revisar.type = "button";
    revisar.className = "btn-enlace";
    revisar.textContent = dudosos === 1 ? "Revisarlo" : "Revisarlos";
    revisar.addEventListener("click", irANombresDudosos);
    avisoNombres.append(" ", revisar);
  }
  avisoNombres.classList.toggle("oculto", !conNombres());

  // With a review mode other than "completa", what was accepted without
  // being shown (solo-dudoso.js): information, so it's said here.
  const avisoModo = document.getElementById("aviso-modo-revision");
  const seguros = estado.plan.examenes.filter((e) => !e.dudoso).length;
  const blancasSinVer = estado.quitarPaginas ? ", y las páginas seguro en blanco se quitan sin enseñarlas" : "";
  const modo = estado.modoRevision;
  avisoModo.textContent =
    modo === "ninguna"
      ? `Sin revisión («nadie al volante»): los cortes${conNombres() ? ", los estudiantes" : ""} y la limpieza se aceptan tal como los propone Aurora, sin enseñarlos.`
      : modo === "minima"
      ? (conNombres()
          ? `Revisión mínima: ${contarExamenes(seguros)} con lectura segura se han aceptado sin mostrarlos`
          : "Revisión mínima: los cortes sin avisos se han aceptado sin mostrarlos") + `${blancasSinVer}.`
      : conNombres()
      ? `Revisión moderada: ${contarExamenes(seguros)} con lectura segura no se han mostrado.`
      : "Revisión moderada: solo se han mostrado los cortes con avisos.";
  avisoModo.classList.toggle("oculto", modo === "completa");

  // Defensive reset: this screen can be reached more than once per session
  // (revisión -> confirmar -> Volver -> revisión -> confirmar again), and
  // 'Volver'/'Volver a la pantalla principal' already deleted any previous zip server-side,
  // so the UI must not show stale success state from a prior visit.
  document.getElementById("resumen-confirmar").textContent = "";
  document.getElementById("nota-descargas").classList.add("oculto");
  document.getElementById("mensaje-confirmar").textContent = "";
  document.getElementById("rueda-confirmar").classList.remove("visible");
  renderizarResumenConfirmar();

  mostrarPaso("paso-confirmar");
}

// One action: generates both ZIPs and downloads them -- the main one and,
// when there are special cases, that one too (no second
// click needed). Browsers may ask once to allow several downloads from the
// app. Once generated, the same button downloads both again -- it's the
// only download button, so there's one place to look.
export async function confirmarCreacion() {
  if (estado.zipGenerado) {
    descargarTodo();
    return;
  }
  const resumen = document.getElementById("resumen-confirmar");
  const mensaje = document.getElementById("mensaje-confirmar");
  const botonesAfectados = [
    document.getElementById("btn-confirmar"),
    document.getElementById("btn-volver-confirmar"),
    document.getElementById("btn-pantalla-principal"),
  ];

  resumen.textContent = "";
  mensaje.textContent = "";
  document.getElementById("nota-descargas").classList.add("oculto");
  // Volver / Volver a la pantalla principal delete the output folder -- disabling them
  // while this request is in flight prevents that delete from racing
  // against write_moodle_folders() still writing into the same folder.
  botonesAfectados.forEach((boton) => (boton.disabled = true));
  document.getElementById("rueda-confirmar").classList.add("visible");

  try {
    const opciones = opcionesDescarga();
    const resultado = await llamarApi("/api/confirmar", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        separar_modelo: opciones.porModelo,
        separar_grupo: opciones.porGrupo,
        un_zip: opciones.unZip,
      }),
    });
    estado.zips = resultado.zips;
    const porGrupo = resultado.zips.some((z) => z.grupo) || resultado.carpetas.some((c) => c.grupo);
    const porModelo = resultado.zips.some((z) => z.modelo) || resultado.carpetas.some((c) => c.modelo);
    const carpetas = (n) => `${n} carpeta${n === 1 ? "" : "s"}`;
    const pdfs = (n) => `${n} PDF`;
    resumen.textContent =
      resultado.salida !== "moodle"
        ? `Se generó un ZIP con ${pdfs(resultado.num_carpetas_creadas)}` +
          (resultado.carpetas.length > 0
            ? `, en una carpeta ${criterioZips(porGrupo, porModelo)} (` +
              resultado.carpetas.map((c) => `${etiquetaZip(c.grupo, c.modelo)}: ${c.num_carpetas}`).join("; ") + ")."
            : ".")
        : resultado.carpetas.length > 0
        ? `Se generó un ZIP con ${carpetas(resultado.num_carpetas_creadas)}, en una carpeta ${criterioZips(porGrupo, porModelo)} (` +
          resultado.carpetas.map((c) => `${etiquetaZip(c.grupo, c.modelo)}: ${c.num_carpetas}`).join("; ") +
          "), para corregir."
        : resultado.zips.length > 1
        ? `Se generaron ${resultado.zips.length} ZIP, uno ${criterioZips(porGrupo, porModelo)} (` +
          resultado.zips.map((z) => `${etiquetaZip(z.grupo, z.modelo)}: ${z.num_carpetas} carpeta${z.num_carpetas === 1 ? "" : "s"}`).join("; ") +
          "), listos para subir a Moodle."
        : `Se generó un ZIP con ${resultado.num_carpetas_creadas} carpeta${resultado.num_carpetas_creadas === 1 ? "" : "s"}, listo para subir a Moodle.`;
    if (resultado.num_casos_especiales > 0) {
      const n = resultado.num_casos_especiales;
      resumen.textContent += ` Además, ${n} caso${n === 1 ? "" : "s"} especial${n === 1 ? "" : "es"} se export${n === 1 ? "ó" : "aron"} por separado.`;
    }
    if (resultado.num_paginas_quitadas > 0) {
      const q = resultado.num_paginas_quitadas;
      resumen.textContent += ` Se ${q === 1 ? "quitó 1 página" : `quitaron ${q} páginas`} de los PDF.`;
    }
    estado.zipGenerado = true;
    document.getElementById("paso-confirmar").classList.add("generado");
    estado.hayCasosEspeciales = resultado.num_casos_especiales > 0;
    estado.descargado = { principales: resultado.zips.map(() => false), especiales: false };
    document.getElementById("btn-confirmar").textContent =
      estado.hayCasosEspeciales || resultado.zips.length > 1 ? "Descargar los ZIP de nuevo" : "Descargar ZIP de nuevo";
    descargarTodo();
    // Where they went: browsers (Safari above all) save without asking.
    const nombres = [...resultado.zips.map((z) => z.nombre), resultado.nombre_zip_casos_especiales].filter(Boolean);
    const nota = document.getElementById("nota-descargas");
    nota.textContent =
      `Tu navegador ${nombres.length === 1 ? "lo guarda" : "los guarda"} en su carpeta de descargas ` +
      `(normalmente «Descargas»): ${nombres.join(", ")}.`;
    nota.classList.remove("oculto");
  } catch (error) {
    mensaje.textContent = error.message;
  } finally {
    botonesAfectados.forEach((boton) => (boton.disabled = false));
    document.getElementById("rueda-confirmar").classList.remove("visible");
  }
}

// Every ZIP, one after another: browsers drop a second download started in
// the same instant, so a short gap between them.
function descargarTodo() {
  const n = estado.zips.length;
  estado.zips.forEach((_, i) => setTimeout(() => descargarZip(i), 800 * i));
  if (estado.hayCasosEspeciales) setTimeout(descargarZipCasosEspeciales, 800 * n);
}

// Through a temporary link rather than window.location: navigating the page
// to start a second download can cancel the first one still starting.
function descargar(url) {
  const enlace = document.createElement("a");
  enlace.href = url;
  enlace.download = "";
  document.body.appendChild(enlace);
  enlace.click();
  enlace.remove();
}

function descargarZip(i) {
  estado.descargado.principales[i] = true;
  descargar(`/api/descargar-zip?n=${i}`);
}

function descargarZipCasosEspeciales() {
  estado.descargado.especiales = true;
  descargar("/api/descargar-zip-casos-especiales");
}

// What leaving now would throw away, as a sentence -- or "" when nothing
// would be lost (nothing done yet, or every generated ZIP downloaded).
// Both "Salir" and "Volver a la pantalla principal" delete this run's work immediately.
function trabajoEnRiesgo() {
  if (estado.zipGenerado) {
    const faltaPrincipal = estado.descargado.principales.some((hecho) => !hecho);
    const faltaEspeciales = estado.hayCasosEspeciales && !estado.descargado.especiales;
    if (faltaPrincipal && faltaEspeciales) return "Todavía no has descargado los ZIP: se borrarán.";
    if (faltaPrincipal) return "Todavía no has descargado el ZIP: se borrará.";
    if (faltaEspeciales) return "Todavía no has descargado el ZIP de casos especiales: se borrará.";
    return "";
  }
  if (estado.plan) return "Se perderá la revisión de cortes y estudiantes.";
  return "";
}

// Asks first, in the app's own dialog, only when something would be lost.
async function confirmarPerdida(accion) {
  const riesgo = trabajoEnRiesgo();
  return !riesgo || preguntar(riesgo, accion);
}

async function limpiarSalidaConfirmada() {
  estado.zipGenerado = false;
  try {
    await llamarApi("/api/confirmar/limpiar", { method: "POST" });
  } catch (error) {
    // Best-effort: a cleanup failure shouldn't block navigation -- worst
    // case is a leftover temp file, removed later by the orphan sweep or
    // on a clean app exit anyway.
  }
}

// "Volver": the generated ZIPs go, then `alVolver` (main.js) shows the
// step before this one -- which depends on the steps this run has.
export async function volverDesdeConfirmar(alVolver) {
  await limpiarSalidaConfirmada();
  alVolver();
}

// ---------------------------------------------------------------------------
// Navegación: volver / volver a la pantalla principal
// ---------------------------------------------------------------------------

// «Volver a la pantalla principal»: ready for the next group of the same
// exam. The scans, the assignment's table (one per Moodle assignment: a
// stale one would name folders Moodle can't match), the review and the
// ZIPs go; the course table (the whole course, every group), the
// originals, other sheets, model words, the name zone, the settings and
// the server's «Enunciado» choices stay.
export async function volverAPantallaPrincipal() {
  if (!(await confirmarPerdida("Volver a la pantalla principal"))) return;
  await limpiarSalidaConfirmada();

  estado.paginasCandidatas = [];
  estado.plan = null;
  estado.firmaAnalizada = null;

  vaciarCampo("moodle");
  vaciarEscaneos();
  document.getElementById("mensaje-subir").textContent = "";

  mostrarPaso("paso-subir");
}

// ---------------------------------------------------------------------------
// Ciclo de vida: heartbeat + salir
// ---------------------------------------------------------------------------

export function iniciarLatido() {
  setInterval(() => {
    fetch("/api/heartbeat", { method: "POST" }).catch(() => {});
  }, 60000);
}

export async function salirApp() {
  if (!(await confirmarPerdida("Salir"))) return;
  try {
    await fetch("/api/salir", { method: "POST" });
  } catch (error) {
    // el servidor puede cerrarse antes de responder; se ignora el error
  }
  // A closing card rather than a loose line: what happened, where the ZIPs
  // are, how to come back. The icon is the header's, already loaded (the
  // server is gone: nothing more can be fetched).
  const icono = document.querySelector(".icono-app")?.cloneNode();
  const tarjeta = document.createElement("div");
  tarjeta.className = "tarjeta-cerrada";
  if (icono) {
    icono.className = "icono-cerrada";
    tarjeta.appendChild(icono);
  }
  const titulo = document.createElement("h1");
  titulo.textContent = "Aurora se ha cerrado";
  const texto = document.createElement("p");
  texto.textContent =
    "Se han borrado los archivos de esta sesión." +
    (estado.zipGenerado ? " Tus ZIP siguen en la carpeta de descargas del navegador." : "");
  const volver = document.createElement("p");
  volver.className = "nota-ayuda";
  volver.textContent = "Puedes cerrar esta pestaña. Para volver a usarla, abre Aurora de nuevo.";
  tarjeta.append(titulo, texto, volver);
  const principal = document.createElement("main");
  principal.className = "pagina-cerrada";
  principal.appendChild(tarjeta);
  document.body.replaceChildren(principal);
}

// From the confirm screen's note: back to the assign step, at the first exam whose
// name is still doubtful, pulsed like a HUD jump.
function irANombresDudosos() {
  renderizarAsignacion();
  mostrarPaso("paso-asignacion");
  const primera = document.querySelector("#asignaciones .miniatura.nombre-dudoso");
  if (!primera) return;
  desplazarHasta(primera);
  primera.classList.remove("resaltado");
  void primera.offsetWidth; // restart the pulse if it's already there
  primera.classList.add("resaltado");
}

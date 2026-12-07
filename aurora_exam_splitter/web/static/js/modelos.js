// The models step -- only with two exam models
// or more: from the originals, or from the words on the covers
// (core/model_words.py). One card per exam, in a grid: the line the model
// was read from, framed, with a little of the cover around it (the whole
// cover's top took ~280 px per exam: 6 exams were 2,000 px) -- the whole top, full width, when nothing was read -- and
// one button per model plus "Sin modelo". Amber when the model couldn't be read or the cover's
// words disagree with its original, until a button is pressed (pressing
// the one already marked confirms it). A separate step so the splits
// screen's amber stays about splits only.

import { actualizarHud } from "./avisos.js";
import { contarExamenes, estado, llamarApi, mayusculaInicial, referenciaPagina } from "./estado.js";
import { conExplicacion } from "./explicaciones.js";
import { textoConIcono } from "./iconos.js";
import { mostrarPaso } from "./pasos.js";
import { empezarVisita, filtrarSoloDudoso } from "./solo-dudoso.js";
import { avisar } from "./dialogo.js";
import { mostrarDeshacer } from "./deshacer.js";
import { MODELOS } from "./selectores.js";

// A flagged card on this screen: what its HUD counts and the review modes keep.
export const MARCADA_MODELOS = ".modelo-dudoso";

const SIN_MODELO = "Sin modelo";

// Each exam's model for the current splits (GET /api/modelos).
export async function cargarModelos() {
  estado.modelos = await llamarApi("/api/modelos");
}

export function irAModelos() {
  empezarVisita("modelos-examenes");
  renderizarModelos();
  mostrarPaso("paso-modelos");
}

async function elegir(pagina, modelo) {
  try {
    const respuesta = await llamarApi("/api/modelos/elegir", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ pagina, modelo }),
    });
    estado.modelos = { modelos: respuesta.modelos, examenes: respuesta.examenes };
    estado.plan = respuesta.plan;
    mostrarDeshacer(
      `${modelo ?? SIN_MODELO} para el examen de la ${referenciaPagina(pagina)}.`,
      respuesta.deshacer,
      async () => {
        await cargarModelos();
        renderizarModelos();
      },
    );
  } catch (error) {
    avisar(error.message);
  }
  renderizarModelos();
}

function renderizarModelos() {
  const { modelos, examenes } = estado.modelos;
  const cuenta = (m) => examenes.filter((e) => e.modelo === m).length;
  const partes = [...modelos, null].map((m) => [m ?? SIN_MODELO, cuenta(m)]).filter(([m, n]) => n > 0 || m !== SIN_MODELO);
  document.getElementById("resumen-modelos").textContent =
    partes.map(([m, n]) => `${m}: ${contarExamenes(n)}`).join(" · ");

  const contenedor = document.getElementById("modelos-examenes");
  contenedor.replaceChildren(...examenes.map((e) => tarjeta(e, modelos)));
  filtrarSoloDudoso("modelos-examenes", {
    tarjetas: contenedor.children,
    marcada: (t) => t.matches(MARCADA_MODELOS),
    clave: (t) => t.dataset.pagina,
    idNota: "nota-dudoso-modelos",
    alCambiar: renderizarModelos,
  });
  actualizarHud({
    contador: { compacto: contarExamenes(examenes.length), texto: `Exámenes: ${examenes.length}`, coincide: null },
    filas: [
      {
        tipo: "aviso",
        numero: document.querySelectorAll(MODELOS.dudoso).length,
        texto: "con el modelo por revisar",
        selector: MODELOS.dudoso,
        titulo: "No se ha podido leer el modelo, no coincide con el original o el elegido no es el leído: comprueba el suyo.",
      },
    ],
  });
}

// How much of the page's top to fetch: the default band, or down to the
// words read if they sit lower (the route's limits: 25%-45%).
function altoVista(caja) {
  return Math.min(0.45, Math.max(0.25, caja ? caja[3] + 0.02 : 0.25));
}

// Around the words read (page fractions): some room on every side, so the
// line reads in context.
const MARGEN_X = 0.05;
const MARGEN_Y = 0.02;

function vistaModelo(examen) {
  const vista = document.createElement("div");
  vista.className = "vista-modelo";
  const alto = altoVista(examen.caja);
  const img = document.createElement("img");
  img.src = `/api/encabezado/${examen.pagina}?alto=${alto}&v=${estado.generacion}`;
  img.alt = `Portada del examen de la ${referenciaPagina(examen.pagina)}`;
  vista.appendChild(img);
  if (!examen.caja) return vista; // the whole top, to read it yourself
  // The crop, in page fractions; the image (the page's whole width, `alto`
  // of its height) placed so only the crop shows.
  const [x0, y0, x1, y1] = examen.caja;
  const cx0 = Math.max(0, x0 - MARGEN_X);
  const cx1 = Math.min(1, x1 + MARGEN_X);
  const cy0 = Math.max(0, y0 - MARGEN_Y);
  const cy1 = Math.min(alto, y1 + MARGEN_Y);
  const [ancho, altura] = estado.tamanoPagina ?? [595, 842];
  vista.classList.add("recortada");
  vista.style.aspectRatio = `${(cx1 - cx0) * ancho} / ${(cy1 - cy0) * altura}`;
  Object.assign(img.style, {
    width: `${100 / (cx1 - cx0)}%`,
    left: `${(-cx0 / (cx1 - cx0)) * 100}%`,
    top: `${(-cy0 / (cy1 - cy0)) * 100}%`,
  });
  // The words the model was read from, framed.
  const marca = document.createElement("div");
  marca.className = "marca-modelo";
  Object.assign(marca.style, {
    left: `${((x0 - cx0) / (cx1 - cx0)) * 100 - 1}%`,
    width: `${((x1 - x0) / (cx1 - cx0)) * 100 + 2}%`,
    top: `${((y0 - cy0) / (cy1 - cy0)) * 100 - 6}%`,
    height: `${((y1 - y0) / (cy1 - cy0)) * 100 + 12}%`,
  });
  vista.appendChild(marca);
  return vista;
}

function tarjeta(examen, modelos) {
  const el = document.createElement("div");
  // Nothing read: the whole top, across the grid, to read it yourself.
  el.className = "miniatura tarjeta-modelo" + (examen.dudoso ? " modelo-dudoso" : "") + (examen.caja ? "" : " ancha");
  el.dataset.pagina = examen.pagina;
  el.appendChild(vistaModelo(examen));

  const etiqueta = document.createElement("p");
  etiqueta.textContent = mayusculaInicial(referenciaPagina(examen.pagina));
  el.appendChild(etiqueta);

  if (examen.dudoso) {
    const aviso = document.createElement("p");
    aviso.className = "stat atipico";
    // Its reason: a model chosen other than the one read, nothing read, or
    // a cover that disagrees with its original.
    const texto = examen.distinto
      ? `No es el leído (${examen.leido})`
      : examen.leido === null ? "Modelo sin leer" : "No coincide con su original";
    textoConIcono(aviso, texto, "portada");
    conExplicacion(aviso, examen.distinto ? "modelo-distinto" : examen.leido === null ? "modelo-sin-leer" : "modelo-no-coincide");
    el.appendChild(aviso);
  }

  const botones = document.createElement("div");
  botones.className = "selector-modelo";
  botones.setAttribute("role", "group");
  botones.setAttribute("aria-label", `Modelo del examen de la ${referenciaPagina(examen.pagina)}`);
  for (const modelo of [...modelos, null]) {
    const boton = document.createElement("button");
    boton.type = "button";
    boton.textContent = modelo ?? SIN_MODELO;
    const activo = examen.modelo === modelo;
    boton.classList.toggle("activo", activo);
    boton.setAttribute("aria-pressed", String(activo));
    boton.addEventListener("click", () => elegir(examen.pagina, modelo));
    botones.appendChild(boton);
  }
  el.appendChild(botones);
  return el;
}

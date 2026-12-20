// The cards each screen flags, as CSS selectors: one copy for the screen's
// HUD (its rows count and jump to them) and its help («Señálamelo»), so the
// two can't drift apart. Where they differ on purpose -- the HUD's rows
// are mutually exclusive so their counts add up, the help points at every
// card of a kind -- each module keeps its own.

export const CORTES = {
  sobrantes: "#miniaturas .miniatura.sin-estudiante",
  noPortada: "#miniaturas .miniatura.no-parece-portada:not(.sin-estudiante)",
  portada: "#miniaturas .miniatura.parece-portada",
  portadaDudosa: "#miniaturas .miniatura.portada-dudosa:not(.sin-estudiante)",
};

export const ASIGNACION = {
  sinEstudiante: "#asignaciones .miniatura.sin-estudiante",
  sinMoodle: "#asignaciones .miniatura.sin-moodle",
  nombreDudoso: "#asignaciones .miniatura.nombre-dudoso:not(.sin-estudiante):not(.sin-moodle)",
};

export const MODELOS = {
  dudoso: "#modelos-examenes .modelo-dudoso",
};

// Each sheet counts in one row: a card has one doubt at most.
export const PROBLEMAS = {
  sinProblema: "#problemas-examenes .tarjeta-problema.problema-sin-asignar",
  distintos: "#problemas-examenes .tarjeta-problema.problema-distintos",
  pocoSeguro: "#problemas-examenes .tarjeta-problema.problema-poco-seguro",
  dos: "#problemas-examenes .tarjeta-problema.problema-dos",
};

export const LIMPIEZA = {
  dudosas: "#paso-blancas .tarjeta-blanca.dudosa",
};

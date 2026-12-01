// The help texts, in one place (proposals B1 +
// B3): each screen's "Ayuda" panel and its "Cómo funciona esta pantalla"
// points (ayuda.js), and what each card warning means and what to do
// (explicaciones.js). Keep them in step with docs/TUTORIAL.md;
// tests/test_frontend_modules.py checks every warning shown has its text
// and every selector here points at something in the page.

// Per screen (the .paso's id):
//   puntos: "Cómo funciona esta pantalla", at the top of the review screens
//     (open the first time, folded after; ayuda.js).
//   queHacer: the panel's first lines.
//   elementos: what's on this screen, each with a sample of how it looks
//     (muestra: "corte" | "aviso" | "error" | "interruptor" | an icon's
//     name) and, with a selector, a "Señálamelo" button that points at the
//     matching things; `nombre` is what the pointing notice calls them.
//     The words before the first ": " show in bold: keep the colon after
//     the item's name only.
//   atajos, problemas: the panel's keyboard shortcuts and frequent problems.
export const AYUDA = {
  "paso-subir": {
    queHacer:
      "Arrastra cada archivo a su recuadro, o haz clic en el recuadro para elegirlo. Solo el PDF escaneado es obligatorio; cada archivo se comprueba al momento y su recuadro dice qué contiene. Nada sale de tu ordenador.",
    elementos: [
      {
        muestra: "pagina",
        texto: "El PDF escaneado: todos los exámenes, a doble cara. Si el montón se escaneó en partes, carga todos los PDF; se unen en el orden de la lista",
        nombre: "el recuadro del PDF",
        selector: "#drop-pdf",
      },
      {
        muestra: "alumno",
        texto: "Tabla de grupos (opcional): los participantes del curso exportados de Moodle, con su columna «Grupos». Con ella, Aurora lee los nombres escritos y da un PDF por estudiante, y puede separar por grupo",
        nombre: "la tabla de grupos",
        selector: "#drop-grupos",
      },
      {
        muestra: "idMoodle",
        texto: "Tabla de la tarea (opcional): la hoja de calificaciones descargada de la tarea de Moodle. Con ella, Aurora lee los nombres y prepara las carpetas para la subida masiva a esa tarea",
        nombre: "la tabla de la tarea",
        selector: "#drop-moodle",
      },
      {
        muestra: "examen",
        texto: "Lo que obtendrás con las tablas que has cargado: PDF numerados, un PDF por estudiante o carpetas para Moodle",
        nombre: "el resumen de lo que obtendrás",
        selector: "#resumen-salida",
      },
      {
        muestra: "portada",
        texto: "Más opciones: el examen original (reconoce las portadas y los modelos), otras hojas impresas, las palabras que distinguen los modelos y la limpieza de los PDF",
        nombre: "«Más opciones»",
        selector: "#mas-opciones",
      },
      {
        muestra: "zoomMas",
        texto: "El modo de revisión: de «Completa» (lo ves todo) a «Nadie al volante» (no revisas nada); «Moderada», la de por defecto, enseña solo lo dudoso y los problemas",
        nombre: "el modo de revisión",
        selector: ".opciones-revision",
      },
    ],
    atajos: [],
    problemas: [
      {
        pregunta: "¿Qué tablas de Moodle necesito?",
        respuesta:
          "Ninguna: sin tablas, Aurora separa y numera los exámenes. Con la de grupos, un PDF por estudiante; con la de la tarea, carpetas listas para subir a Moodle.",
      },
      {
        pregunta: "Un PDF tiene un número impar de páginas",
        respuesta:
          "Probablemente el escáner omitió una cara en blanco: las páginas siguientes quedarían desplazadas. Vuelve a escanear esa parte a doble cara.",
      },
      {
        pregunta: "El PDF no empieza por una portada",
        respuesta: "Carga el examen original en «Más opciones»: Aurora buscará la portada en el escaneo.",
      },
    ],
  },
  "paso-revision": {
    puntos: [
      "Cada página con la etiqueta azul «Corte» empieza un examen.",
      "Un clic en una página pone o quita un corte; la lupa la amplía.",
      "Lo que sale en ámbar pide un vistazo: su ⓘ explica por qué.",
    ],
    queHacer:
      "Comprueba que cada examen empieza donde debe. Un clic en una página añade o quita un corte; la lupa la amplía.",
    elementos: [
      { muestra: "corte", texto: "Aquí empieza un examen", nombre: "los cortes", selector: "#miniaturas .miniatura.activa" },
      {
        muestra: "aviso",
        texto: "Ámbar: échale un vistazo, puede estar bien",
        nombre: "las páginas en ámbar",
        selector: "#miniaturas .miniatura.no-parece-portada:not(.sin-estudiante), #miniaturas .miniatura.parece-portada, #miniaturas .miniatura.portada-dudosa:not(.sin-estudiante), #miniaturas .miniatura.activa.atipico:not(.sin-estudiante), #miniaturas .miniatura.antes-primer-corte",
      },
      { muestra: "error", texto: "Rojo: más cortes que estudiantes", nombre: "los cortes sobrantes", selector: "#miniaturas .miniatura.sin-estudiante" },
      { muestra: "siguiente", texto: "El recuadro de avisos: pulsa una fila para ir a la siguiente página de ese tipo", nombre: "el recuadro de avisos", selector: "#hud" },
      { muestra: "deshacer", texto: "Deshacer, tantas veces como quieras", nombre: "el botón de deshacer", selector: "#btn-historial-deshacer" },
    ],
    atajos: [
      { teclas: ["⌘Z"], texto: "deshace el último cambio (Ctrl+Z en Windows y Linux)" },
      { teclas: ["Tab", "Intro"], texto: "recorren las páginas y las pulsan" },
    ],
    problemas: [
      {
        pregunta: "Un examen con el doble de páginas",
        respuesta: "Falta un corte: dos exámenes van juntos. Haz clic en la portada que falta.",
      },
      {
        pregunta: "«Solo se ha encontrado una portada»",
        respuesta: "El PDF no empieza por una portada. Vuelve a empezar cargando el examen original, o revisa el escaneo.",
      },
      {
        pregunta: "Muchos cortes en ámbar",
        respuesta:
          "Las portadas son muy distintas entre sí, o el escaneo es irregular. Revísalos con la lupa; con el examen original suele mejorar.",
      },
    ],
  },
  "paso-modelos": {
    puntos: [
      "Cada tarjeta enseña la línea de la portada donde se ha leído el modelo.",
      "Pulsa el modelo que corresponda, o «Sin modelo»; pulsar el ya marcado lo confirma.",
      "Lo que sale en ámbar pide un vistazo: su ⓘ explica por qué.",
    ],
    queHacer:
      "Comprueba el modelo de cada examen y cámbialo si no es el suyo. Los exámenes «Sin modelo» van a su propio ZIP.",
    elementos: [
      { muestra: "aviso", texto: "Ámbar: el modelo no se ha leído, o no coincide con su original", nombre: "los exámenes en ámbar", selector: "#modelos-examenes .modelo-dudoso" },
      { muestra: "portada", texto: "Los botones de cada examen: uno por modelo y «Sin modelo»", nombre: "los botones de modelo", selector: "#modelos-examenes .selector-modelo" },
      { muestra: "deshacer", texto: "Deshacer, tantas veces como quieras", nombre: "el botón de deshacer", selector: "#btn-historial-deshacer" },
    ],
    atajos: [{ teclas: ["⌘Z"], texto: "deshace el último cambio (Ctrl+Z en Windows y Linux)" }],
    problemas: [
      {
        pregunta: "Muchos exámenes «Sin modelo»",
        respuesta:
          "No se leyó la palabra del modelo. Vuelve a empezar añadiendo las palabras que distinguen los modelos (en «Más opciones»), o carga los originales.",
      },
    ],
  },
  "paso-asignacion": {
    puntos: [
      "Compara el nombre escrito en cada cabecera con el estudiante asignado, debajo.",
      "Para cambiarlo, pulsa «Asignar a…»; si es correcto pero dudoso, «Confirmar».",
      "Cada aviso de una tarjeta lleva una ⓘ que explica por qué sale y qué hacer.",
    ],
    queHacer:
      "Comprueba el nombre escrito en cada examen y corrígelo si no coincide con el estudiante asignado. Un recuadro azul marca dónde se leyó el nombre (línea continua) y, con la tabla de grupos, el grupo (discontinua); si no hay recuadro, el nombre no se leyó en esa página.",
    elementos: [
      {
        muestra: "aviso",
        texto: "Ámbar: nombre dudoso, con su porcentaje",
        nombre: "los nombres dudosos",
        selector: "#asignaciones .miniatura.nombre-dudoso:not(.sin-estudiante):not(.sin-moodle)",
      },
      {
        muestra: "zonaVacia",
        texto: "Este icono, en ámbar: no hay nada escrito en la zona del nombre, así que se ve la cabecera entera",
        nombre: "las zonas del nombre vacías",
        selector: "#asignaciones .miniatura.zona-vacia:not(.sin-estudiante):not(.sin-moodle)",
      },
      { muestra: "error", texto: "Rojo: sin estudiante, o sin ID de Moodle", nombre: "los exámenes en rojo", selector: "#asignaciones .miniatura.sin-estudiante, #asignaciones .miniatura.sin-moodle" },
      { muestra: "buscar", texto: "«Ir al examen de…»: busca a un estudiante y salta a su examen", nombre: "el buscador", selector: ".buscador-alumno" },
      { muestra: "zoomMas", texto: "Zona del nombre y Cabecera: qué parte de la portada se ve", nombre: "la barra de la zona del nombre", selector: "#barra-zona-nombre" },
      { muestra: "deshacer", texto: "Deshacer, tantas veces como quieras", nombre: "el botón de deshacer", selector: "#btn-historial-deshacer" },
    ],
    atajos: [
      { teclas: ["⌘Z"], texto: "deshace el último cambio (Ctrl+Z en Windows y Linux)" },
      { teclas: ["↑", "↓", "Intro"], texto: "eligen en la lista de «Asignar a…»" },
    ],
    problemas: [
      {
        pregunta: "Muchos nombres dudosos",
        respuesta:
          "Letra difícil, o una tabla de Moodle con muchos más estudiantes que exámenes. Funciona mejor con una tabla solo de los que se presentaron (o pocos más).",
      },
      {
        pregunta: "El nombre no se ve en la cabecera",
        respuesta: "Pulsa «Cabecera: Más», o las flechas ‹ › para ver las demás hojas del examen.",
      },
      {
        pregunta: "Al elegir un estudiante, otro examen se pone en ámbar o en rojo",
        respuesta:
          "Ese estudiante estaba en el otro examen: ahora tiene su siguiente candidato (ámbar, para que lo confirmes) o ninguno (rojo). Nada más cambia.",
      },
    ],
  },
  "paso-blancas": {
    puntos: [
      "Cada página lleva un interruptor: Mantener (azul) o Quitar (rojo); un clic en la página lo cambia.",
      "Las dudosas (en ámbar) se mantienen salvo que las quites con su mitad roja.",
      "Ante la duda, mantén: quitar una página con una respuesta la pierde.",
    ],
    queHacer:
      "Decide qué páginas del enunciado quitar, para todos los exámenes a la vez, y qué caras en blanco de las hojas de respuesta se van.",
    elementos: [
      { muestra: "aviso", texto: "Ámbar: una página con poco escrito, o una del enunciado donde escribe la mayoría", nombre: "lo que está en ámbar", selector: "#paso-blancas .tarjeta-blanca.dudosa, #paso-blancas .tarjeta-rol .stat.atipico" },
      { muestra: "interruptor", texto: "El interruptor de cada página: Mantener (azul) o Quitar (rojo)", nombre: "los interruptores", selector: "#paso-blancas .interruptor" },
      { muestra: "pagina", texto: "Dudosas: cambiarlas todas a la vez, y ordenarlas por lo escrito", nombre: "los botones de las dudosas", selector: "#fila-masivo-caras" },
      { muestra: "examen", texto: "«No quitar ninguna» y «Restaurar la propuesta»: para empezar de cero", nombre: "la barra de la limpieza", selector: "#btn-blancas-ninguna" },
      { muestra: "deshacer", texto: "Deshacer, tantas veces como quieras", nombre: "el botón de deshacer", selector: "#btn-historial-deshacer" },
    ],
    atajos: [
      { teclas: ["⌘Z"], texto: "deshace el último cambio (Ctrl+Z en Windows y Linux)" },
      { teclas: ["Tab", "Intro"], texto: "recorren las páginas y las pulsan" },
    ],
    problemas: [
      {
        pregunta: "Una página con una respuesta sale como dudosa",
        respuesta: "Es lo esperado: una respuesta muy corta queda como dudosa, y las dudosas se mantienen salvo que las quites. Un clic en la tarjeta confirma lo que indica su interruptor.",
      },
      {
        pregunta: "Muchas dudosas iguales (una marca, el calco de la otra cara)",
        respuesta: "Usa «Dudosas: Quitar todas» y corrige las pocas que sí tienen algo; ordenar por lo escrito las pone al principio.",
      },
    ],
  },
  "paso-confirmar": {
    queHacer:
      "Revisa el resumen y pulsa «Generar y descargar ZIP». Nada se escribe antes; los ZIP van a la carpeta de descargas del navegador.",
    elementos: [
      { muestra: "examen", texto: "Cómo organizar la descarga: por modelo y por grupo, en varios ZIP o en uno", nombre: "las opciones de descarga", selector: "#opciones-descarga" },
      { muestra: "alumno", texto: "Lo que va aparte (casos especiales) y lo que aún está dudoso", nombre: "las notas sobre los exámenes", selector: "#aviso-casos-especiales-previo, #aviso-nombres-previo" },
    ],
    atajos: [],
    problemas: [
      {
        pregunta: "Solo se descargó un ZIP",
        respuesta: "El navegador puede pedir permiso para descargar varios archivos. Pulsa «Descargar los ZIP de nuevo» tras permitirlo.",
      },
      {
        pregunta: "¿Qué son los «casos especiales»?",
        respuesta:
          "Los exámenes sin estudiante y, para Moodle, los de estudiantes sin ID de Moodle: van en un ZIP aparte, con nombres que empiezan por «00-».",
      },
    ],
  },
};

// What each card warning means and what to do (the ⓘ on the warning line,
// explicaciones.js). Keyed by the warning, not the screen.
export const EXPLICACIONES = {
  "no-parece-portada": {
    titulo: "No parece portada",
    que: "Esta página tiene un corte, pero no se parece a las demás portadas: puede ser una hoja de respuestas.",
    hacer: ["Ábrela con la lupa.", "Si no es el inicio de un examen, haz clic para quitar el corte."],
  },
  "parece-portada": {
    titulo: "Parece portada",
    que: "Esta página se parece a las portadas pero no tiene corte: puede que ahí empiece un examen que se ha juntado con el anterior.",
    hacer: ["Ábrela con la lupa.", "Si es una portada, haz clic para añadir el corte."],
  },
  "portada-dudosa": {
    titulo: "Parecido dudoso a una portada",
    que: "Se parece a las portadas, pero no lo bastante para estar seguros: una portada con mucho escrito, o una hoja parecida.",
    hacer: [
      "Ábrela con la lupa.",
      "Si ya está bien (portada con corte, u hoja sin él), déjala así: el ámbar solo pide que la mires.",
      "Si no, haz clic para poner o quitar el corte; al decidirlo tú, deja de estar en ámbar.",
    ],
  },
  "paginas-inusuales": {
    titulo: "Número de páginas inusual",
    que: "Este examen tiene el doble de páginas que lo normal, o la mitad: suele faltar un corte (dos exámenes juntos) o sobrar uno.",
    hacer: ["Mira las páginas de este examen y las del siguiente.", "Añade o quita el corte que falte o sobre."],
  },
  "antes-primer-corte": {
    titulo: "Antes del primer corte",
    que: "Esta página va antes del primer examen: no irá en ningún PDF.",
    hacer: [
      "Si es una portada, haz clic para que empiece un examen.",
      "Si es una hoja suelta que sobra, puedes dejarla así: no irá en ningún PDF.",
    ],
  },
  "modelo-sin-leer": {
    titulo: "Modelo sin leer",
    que: "No se ha encontrado en la portada ninguna palabra de los modelos.",
    hacer: ["Mira la portada y pulsa el modelo que le corresponde, o «Sin modelo»."],
  },
  "modelo-no-coincide": {
    titulo: "La portada no coincide con su original",
    que: "Por su aspecto, este examen corresponde a un original, pero lo que dice su portada no coincide con lo que dicen las demás portadas de ese modelo.",
    hacer: ["Comprueba el modelo en la portada.", "Pulsa el correcto; pulsar el ya marcado lo confirma."],
  },
  "sin-estudiante": {
    titulo: "Sin estudiante",
    que: "Este examen no tiene estudiante: irá al ZIP de casos especiales, con su número de página, en lugar de a la carpeta o el PDF de un estudiante.",
    hacer: ["Lee el nombre en la cabecera.", "Búscalo en «Asignar a…» y elígelo."],
  },
  "sin-moodle": {
    titulo: "Sin ID de Moodle",
    que: "Este estudiante no está en la tabla de la tarea: no se puede crear su carpeta para Moodle, así que va al ZIP de casos especiales.",
    hacer: ["Comprueba que es el estudiante correcto.", "Si lo es, súbelo a mano en Moodle, o revisa la tabla de la tarea."],
  },
  "nombre-dudoso": {
    titulo: "Nombre dudoso",
    que: "Aurora no está segura de haber leído bien este nombre: el porcentaje es lo probable que sea este estudiante.",
    hacer: [
      "Compara el nombre escrito con el asignado.",
      "Si coincide, pulsa «Confirmar»; si no, elige otro en «Asignar a…».",
    ],
  },
  "mayoria-escribe": {
    titulo: "La mayoría escribe aquí",
    que: "Más de la mitad de los estudiantes escribieron en esta página del enunciado: puede ser una página de respuestas, así que Aurora propone mantenerla.",
    hacer: ["Abre algunas con la lupa.", "Si tienen respuestas, mantenla; si solo son marcas sueltas, puedes quitarla."],
  },
  "pagina-dudosa": {
    titulo: "Dudosa: tiene algo escrito",
    que: "Tiene poco escrito: un tachón, una marca, el calco de la otra cara o una respuesta muy corta.",
    hacer: [
      "Ábrela con la lupa.",
      "Un clic en la tarjeta confirma lo que indica su interruptor (Mantener, salvo que hayas usado «Quitar todas»); la otra mitad del interruptor lo cambia.",
    ],
  },
};

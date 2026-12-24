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
//     Only where the thing can be hard to find (a card among hundreds, the
//     undo button). `resaltar`: what's plainly in view -- no button, but
//     hovering the item's bold name highlights it on the screen, as does
//     hovering one with a selector; an item whose `resaltar` isn't on
//     screen in this run is left out. `mostrarSi`: shown only while that
//     is on screen, with nothing to highlight (a link that only opens
//     this panel's own guide). `guia`: a Moodle guide (GUIAS)
//     linked under the item.
//     The words before the first ": " show in bold: keep the colon after
//     the item's name only.
//   atajos, problemas: the panel's keyboard shortcuts and frequent problems.
//     A shortcut's keys are named by role ("mod+Z", "tab", "intro") and
//     shown as this system's own (ayuda.js: ⌘Z and Retorno on a Mac).
//   An "ⓘ" in a text shows as the info icon (ayuda.js).

import { ASIGNACION, CORTES, LIMPIEZA, MODELOS, PROBLEMAS } from "./selectores.js";

export const AYUDA = {
  "paso-subir": {
    queHacer:
      "Solo el PDF escaneado es obligatorio. Cada archivo se comprueba al momento y su recuadro dice qué contiene. Nada sale de tu ordenador.",
    elementos: [
      {
        muestra: "pagina",
        texto: "El PDF escaneado: todos los exámenes, a doble cara. Si el montón se escaneó en partes, carga todos los PDF; se unen en el orden de la lista",
        resaltar: "#drop-pdf",
      },
      {
        muestra: "alumno",
        texto: "Tabla de grupos (opcional): los participantes del curso exportados de Moodle, con su columna «Grupos». Con ella, Aurora lee los nombres escritos y da un PDF por estudiante, y puede separar por grupo",
        resaltar: "#drop-grupos",
        guia: "tabla-grupos",
      },
      {
        muestra: "idMoodle",
        texto: "Tabla de la tarea (opcional): la hoja de calificaciones descargada de la tarea de Moodle. Con ella, Aurora lee los nombres y prepara las carpetas para la subida masiva a esa tarea",
        resaltar: "#drop-moodle",
        guia: "tabla-tarea",
      },
      {
        muestra: "examen",
        texto: "Lo que obtendrás con las tablas que has cargado: PDF numerados, un PDF por estudiante o carpetas para Moodle",
        resaltar: "#resumen-salida",
      },
      {
        muestra: "zoomMas",
        texto: "El modo de revisión: de «Completa» (lo ves todo) a «Nadie al volante» (no revisas nada); «Moderada», la de por defecto, enseña solo lo que hay que revisar y los problemas",
        resaltar: ".opciones-revision",
      },
      {
        muestra: "portada",
        texto: "Más opciones: el examen original (reconoce las portadas y los modelos), otras hojas impresas, las palabras que distinguen los modelos, la limpieza de los PDF y cómo separar cada examen (todo junto, el enunciado aparte, o también cada problema, con «Definir los problemas…» si quieres); al final, «Restablecer la configuración» la deja como viene de fábrica (Aurora empieza así cada vez que la abres)",
        resaltar: "#mas-opciones",
      },
      {
        muestra: "error",
        texto: "Quitar los archivos cargados: todos los archivos, las palabras de los modelos, los problemas definidos y la zona del nombre, para empezar con otro examen",
        resaltar: "#btn-quitar-archivos",
      },
      {
        muestra: "siguiente",
        texto: "Seguir con la revisión: si vuelves de los cortes sin cambiar nada, sigues donde lo dejaste, sin analizar de nuevo",
        resaltar: "#btn-seguir-revision",
      },
    ],
    atajos: [],
    problemas: [
      {
        pregunta: "¿Qué tablas de Moodle necesito?",
        respuesta:
          "Ninguna: sin tablas, Aurora separa y numera los exámenes. Con la de grupos, cada PDF lleva el ID y las iniciales de su estudiante; con la de la tarea, la descarga tiene una estructura válida para la retroalimentación de Moodle. Cómo se organiza se elige al final, en «Exportar».",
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
      "Lo que sale en ámbar pide un vistazo: su ⓘ explica por qué; si está bien así, «Confirmar».",
    ],
    queHacer:
      "Comprueba que cada examen empieza donde debe; empieza por lo que esté en ámbar o en rojo.",
    elementos: [
      { muestra: "corte", texto: "Corte: aquí empieza un examen", resaltar: "#miniaturas .miniatura.activa" },
      {
        muestra: "aviso",
        texto: "Ámbar: para revisar, puede estar bien",
        nombre: "las páginas en ámbar",
        selector: `${CORTES.noPortada}, ${CORTES.portada}, ${CORTES.portadaDudosa}, #miniaturas .miniatura.activa.atipico:not(.sin-estudiante), #miniaturas .miniatura.antes-primer-corte`,
      },
      { muestra: "error", texto: "Rojo: más cortes que estudiantes", nombre: "los cortes sobrantes", selector: CORTES.sobrantes },
      { muestra: "puntos", texto: "Páginas sin avisos: las que oculta el modo de revisión; un clic en la tarjeta las enseña", resaltar: "#miniaturas .hueco" },
      { muestra: "siguiente", texto: "El recuadro de avisos: pulsa una fila para ir a la siguiente página de ese tipo", resaltar: "#hud" },
      { muestra: "deshacer", texto: "Deshacer: tantas veces como quieras", resaltar: "#btn-historial-deshacer" },
    ],
    atajos: [
      { teclas: ["mod+Z"], texto: "deshace el último cambio" },
      { teclas: ["tab", "intro"], texto: "recorren las páginas y las pulsan" },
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
      { muestra: "aviso", texto: "Ámbar: el modelo no se ha leído, no coincide con su original, o el que elegiste no es el leído (púlsalo otra vez para confirmarlo)", nombre: "los exámenes en ámbar", selector: MODELOS.dudoso },
      { muestra: "portada", texto: "Los botones de cada examen: uno por modelo y «Sin modelo»", resaltar: "#modelos-examenes .selector-modelo" },
      { muestra: "siguiente", texto: "El recuadro de avisos: pulsa una fila para ir al siguiente examen de ese tipo", resaltar: "#hud" },
      { muestra: "deshacer", texto: "Deshacer: tantas veces como quieras", resaltar: "#btn-historial-deshacer" },
    ],
    atajos: [{ teclas: ["mod+Z"], texto: "deshace el último cambio" }],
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
      "Para cambiarlo, pulsa «Asignar a…»; si es correcto pero está en ámbar, «Confirmar».",
      "Cada aviso de una tarjeta lleva una ⓘ que explica por qué sale y qué hacer.",
    ],
    queHacer:
      "Que cada examen quede con su estudiante. Un recuadro azul marca dónde se leyó el nombre (línea continua) y, con la tabla de grupos, el grupo (discontinua); si no hay recuadro, el nombre no se leyó en esa página.",
    elementos: [
      { muestra: "buscar", texto: "«Ir al examen de…»: busca a un estudiante y salta a su examen", resaltar: ".buscador-alumno" },
      { muestra: "zoomMas", texto: "Zona del nombre y Cabecera: qué parte de la portada se ve", resaltar: "#barra-zona-nombre" },
      {
        muestra: "aviso",
        texto: "Ámbar: nombre poco seguro, con lo probable que es",
        nombre: "los nombres poco seguros",
        selector: ASIGNACION.nombreDudoso,
      },
      {
        muestra: "zonaVacia",
        texto: "Este icono, en ámbar: no hay nada escrito en la zona del nombre, así que se ve la cabecera entera",
        nombre: "las zonas del nombre vacías",
        selector: "#asignaciones .miniatura.zona-vacia:not(.sin-estudiante):not(.sin-moodle)",
      },
      { muestra: "error", texto: "Rojo: sin estudiante, o sin ID en la tarea", nombre: "los exámenes en rojo", selector: `${ASIGNACION.sinEstudiante}, ${ASIGNACION.sinMoodle}` },
      { muestra: "siguiente", texto: "El recuadro de avisos: pulsa una fila para ir al siguiente examen de ese tipo", resaltar: "#hud" },
      { muestra: "deshacer", texto: "Deshacer: tantas veces como quieras", resaltar: "#btn-historial-deshacer" },
    ],
    atajos: [
      { teclas: ["mod+Z"], texto: "deshace el último cambio" },
      { teclas: ["↑", "↓", "intro"], texto: "eligen en la lista de «Asignar a…»" },
    ],
    problemas: [
      {
        pregunta: "Muchos nombres poco seguros",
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
      "Las que tienen algo escrito (en ámbar) se mantienen salvo que las quites; si están bien como dice su interruptor, «Confirmar».",
      "Ante la duda, mantén: quitar una página con una respuesta la pierde.",
    ],
    queHacer:
      "Decide qué páginas del enunciado se quitan, para todos los exámenes a la vez, y qué caras en blanco de las hojas de respuesta.",
    elementos: [
      { muestra: "examen", texto: "«No quitar ninguna» y «Restaurar la propuesta»: para empezar de cero", nombre: "la barra de la limpieza", selector: "#btn-blancas-ninguna" },
      { muestra: "aviso", texto: "Ámbar: una página con poco escrito, o una del enunciado donde escribe la mayoría", nombre: "lo que está en ámbar", selector: `${LIMPIEZA.dudosas}, #paso-blancas .tarjeta-rol .stat.atipico` },
      { muestra: "interruptor", texto: "El interruptor de cada página: Mantener (azul) o Quitar (rojo)", resaltar: "#paso-blancas .interruptor" },
      { muestra: "pagina", texto: "Con algo escrito: decidirlas todas a la vez, y ordenarlas por lo escrito (más escrito primero, menos, o en el orden del archivo)", nombre: "los botones de las que tienen algo escrito", selector: "#fila-masivo-caras" },
      { muestra: "siguiente", texto: "El recuadro de avisos: pulsa una fila para ir a la siguiente página de ese tipo", resaltar: "#hud" },
      { muestra: "deshacer", texto: "Deshacer: tantas veces como quieras", resaltar: "#btn-historial-deshacer" },
    ],
    atajos: [
      { teclas: ["mod+Z"], texto: "deshace el último cambio" },
      { teclas: ["tab", "intro"], texto: "recorren las páginas y las pulsan" },
    ],
    problemas: [
      {
        pregunta: "Una página con una respuesta sale en ámbar",
        respuesta: "Es lo esperado: una respuesta muy corta sale como «Tiene algo escrito», y esas se mantienen salvo que las quites. «Confirmar» la deja como indica su interruptor.",
      },
      {
        pregunta: "Muchas en ámbar iguales (una marca, el calco de la otra cara)",
        respuesta: "Usa «Quitar todas» (en «Con algo escrito») y corrige las pocas que sí tienen algo: con «Más escrito primero» (el orden de fábrica) están al principio.",
      },
    ],
  },
  "paso-problemas": {
    puntos: [
      "Cada tarjeta enseña la parte de arriba de una hoja de respuesta: la casilla «Problema» y cómo empieza la respuesta. Abajo a la derecha, en azul, el problema al que irá.",
      "Junto al nombre de cada examen están todos sus problemas: en azul los que tiene, con borde rojo los que faltan. Arrastra uno a una hoja para añadírselo; la × de una pastilla lo quita. Pulsa uno rojo para ver con la lupa dónde es más probable que empiece (el reverso de la hoja anterior).",
      "También sirven «Asignar a…», debajo de cada tarjeta, y «Confirmar» si está bien pero en ámbar.",
      "Cada reverso va con su hoja. Si un problema empieza en un reverso (el bonus detrás del problema 5), ábrelo con la lupa, pulsa «Separar esta página» y arrastra la pastilla al reverso, que aparece junto a su hoja.",
      "Con «Enunciado aparte» no hay lista: cada hoja de respuesta va a «Respuestas»; solo cambia la que sea del enunciado («Asignar a…» → «Enunciado»).",
      "Las páginas que quita la limpieza no salen. Si quitó la cara de una hoja y su reverso tiene algo, el reverso sale en su lugar, sin problema hasta que le des uno.",
    ],
    queHacer:
      "Que cada hoja quede con su problema. Arriba, la lista de problemas y cuántos exámenes tienen cada uno; las páginas del enunciado van al enunciado, o a un problema si son un test.",
    elementos: [
      { muestra: "pagina", texto: "La lista de problemas y cuántos exámenes tienen cada uno; «Cambiar» abre el editor de problemas (nombres, juntar varios en un PDF) y Aurora vuelve a proponer", resaltar: ".barra-problemas" },
      { muestra: "portada", texto: "Las páginas del enunciado: a dónde va cada una en todos los exámenes («Enunciado», o un problema: un test impreso)", resaltar: "#plegable-enunciado-problemas", mostrarSi: "#paginas-enunciado-problemas .tarjeta-enunciado" },
      { muestra: "pagina", texto: "Los problemas de cada examen, junto a su nombre: en azul los que tiene, con borde rojo los que faltan; arrastra uno a una hoja (o a un reverso) para dárselo", resaltar: "#problemas-examenes .pastillas-fila" },
      { muestra: "aviso", texto: "Ámbar: la hoja no tiene problema (no se leyó, o no basta para proponer uno), la casilla y la respuesta no coinciden, no es seguro o la hoja parece tener dos", nombre: "las hojas en ámbar", selector: PROBLEMAS.sinProblema + ", " + PROBLEMAS.distintos + ", " + PROBLEMAS.pocoSeguro + ", " + PROBLEMAS.dos },
      { muestra: "examen", texto: "«Asignar a…»: los sugeridos primero, con su probabilidad; «Añadir otro problema a esta hoja» si tiene dos; «Enunciado» u «Otras hojas (borrador…)» si no es una respuesta (estas van a «-otros.pdf»)", resaltar: "#problemas-examenes .buscar-en-tarjeta" },
      { muestra: "paginas", texto: "Los reversos que separaste con la lupa («Separar esta página»): tienen el mismo problema que la página anterior (en gris) salvo que les des uno; «Juntar con su hoja» los vuelve a ocultar", resaltar: "#problemas-examenes .tarjeta-reverso", mostrarSi: "#problemas-examenes .tarjeta-reverso" },
      { muestra: "siguiente", texto: "El recuadro de avisos: pulsa una fila para ir a la siguiente hoja de ese tipo", resaltar: "#hud" },
      { muestra: "deshacer", texto: "Deshacer: tantas veces como quieras", resaltar: "#btn-historial-deshacer" },
    ],
    atajos: [
      { teclas: ["mod+Z"], texto: "deshace el último cambio" },
      { teclas: ["mayus+intro"], texto: "en «Asignar a…», añade el problema en vez de cambiarlo" },
    ],
    problemas: [
      {
        pregunta: "Muchas hojas «Sin problema»",
        respuesta:
          "Los estudiantes no rellenaron la casilla, o las hojas no la tienen: Aurora busca el número al principio de cada respuesta y, si no lo encuentra, no se arriesga a suponerlo. Elige el problema en «Asignar a…» (los más probables salen primero); una hoja sin problema va a «-otros.pdf».",
      },
      {
        pregunta: "Faltan problemas en un examen",
        respuesta: "Salen con borde rojo junto a su nombre. Puede que el estudiante no lo entregara. Si sí está, arrastra su pastilla a su hoja; si está en un reverso, ábrelo con la lupa, «Separar esta página», y arrastra la pastilla a ese reverso.",
      },
    ],
  },
  "paso-confirmar": {
    queHacer:
      "Organiza la descarga como prefieras, mira en «Así quedará» lo que va a salir y pulsa «Generar y descargar ZIP». Nada se escribe antes; los ZIP van a la carpeta de descargas del navegador.",
    elementos: [
      { muestra: "examen", texto: "Cómo se organiza la descarga: arrastra las fichas para cambiar el orden de las carpetas, o déjalas en «Sin usar»; un › encendido hace un ZIP por cada cosa a su izquierda. Al separar cada examen, «Sección» primera y con su › da un ZIP por sección: uno para cada persona que corrige", resaltar: "#editor-niveles", mostrarSi: "#editor-niveles" },
      { muestra: "pagina", texto: "Así quedará: los ZIP y sus carpetas, con el primer examen abierto como ejemplo", resaltar: "#arbol-descarga" },
      { muestra: "pagina", texto: "El informe de lo exportado: una hoja de cálculo con cada examen (estudiante, páginas de origen y quitadas, modelo, cómo se asignó, qué cambiaste en la revisión, en qué ZIP está) y los estudiantes sin examen", resaltar: "#btn-informe" },
      { muestra: "idMoodle", texto: "¿Cómo subir los ZIP a Moodle? Cada uno, en la tarea de la que descargaste la tabla", mostrarSi: "#fila-guia-subir", guia: "subir-zip" },
      { muestra: "anterior", texto: "Volver a la pantalla principal: para el siguiente grupo del mismo examen; conserva la tabla de grupos, los originales, lo elegido del enunciado y la organización de la descarga", resaltar: "#btn-pantalla-principal" },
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
          "Los exámenes sin estudiante y, para Moodle, los de estudiantes sin ID en la tarea: van en un ZIP aparte (el último en «Así quedará»), con nombres que empiezan por «00-».",
      },
    ],
  },
};

// What each card warning means and what to do (the ⓘ on the warning line,
// explicaciones.js). Keyed by the warning, not the screen.
export const EXPLICACIONES = {
  "descarga-casos-especiales": {
    titulo: "Casos especiales",
    que: "Los exámenes que no tienen estudiante y, si cargaste la tabla de la tarea, los de estudiantes sin ID en la tarea, no pueden ir en la estructura para Moodle: van en un ZIP aparte, «aurora_casos_especiales.zip», con nombres que empiezan por «00-» para que salgan los primeros.",
    hacer: [
      "Si es un descuido, vuelve a «Estudiantes» y asígnalos.",
      "Si no, súbelos a mano en Moodle: el nombre de cada archivo dice de quién es o en qué página empieza.",
    ],
  },
  "descarga-sin-tabla": {
    titulo: "Sin la tabla de la tarea",
    que: "Sin la tabla de la tarea de Moodle, Aurora no conoce el número que Moodle da a cada estudiante: la descarga no se puede subir a Moodle.",
    hacer: ["Para subirla a Moodle, vuelve a la pantalla principal y carga la tabla de la tarea."],
  },
  "descarga-muchos-zip": {
    titulo: "Muchos ZIP",
    que: "Lo habitual es un ZIP por grupo o por modelo, como mucho. Con esta organización salen más: habrá que descargarlos y subirlos a Moodle uno a uno.",
    hacer: [
      "Enciende un › más a la izquierda (el primero hace un solo ZIP).",
      "Si de verdad quieres tantos, adelante: es solo un aviso.",
    ],
  },
  "no-parece-portada": {
    titulo: "No parece una portada",
    que: "Esta página tiene un corte, pero no se parece a las demás portadas: puede ser una hoja de respuestas.",
    hacer: [
      "Ábrela con la lupa.",
      "Si no es el inicio de un examen, haz clic para quitar el corte.",
      "Si lo es, pulsa «Confirmar». Si el corte lo has puesto tú, es solo un aviso: no hace falta confirmarlo.",
    ],
  },
  "parece-portada": {
    titulo: "Parece una portada",
    que: "Esta página se parece a las portadas pero no tiene corte: puede que ahí empiece un examen que se ha juntado con el anterior.",
    hacer: [
      "Ábrela con la lupa.",
      "Si es una portada, haz clic para añadir el corte.",
      "Si no lo es, pulsa «Confirmar». Si el corte lo has quitado tú, es solo un aviso: no hace falta confirmarlo.",
    ],
  },
  "portada-dudosa": {
    titulo: "¿Es una portada?",
    que: "Se parece a las portadas, pero no lo bastante para estar seguros: una portada con mucho escrito, o una hoja parecida.",
    hacer: [
      "Ábrela con la lupa.",
      "Si ya está bien (portada con corte, u hoja sin él), pulsa «Confirmar».",
      "Si no, haz clic para poner o quitar el corte; al decidirlo tú, deja de estar en ámbar.",
    ],
  },
  "paginas-muchas": {
    titulo: "Muchas más páginas que la mayoría",
    que: "Este examen tiene el doble de páginas que la mayoría, o más. Lo habitual es que falte un corte: dos exámenes van juntos en uno.",
    hacer: [
      "Busca, entre las páginas que siguen a esta, una portada sin corte (suele salir como «Parece una portada»).",
      "Haz clic en ella para añadir el corte.",
      "Si el examen es así de largo, pulsa «Confirmar».",
    ],
  },
  "paginas-pocas": {
    titulo: "Muchas menos páginas que la mayoría",
    que: "Este examen tiene la mitad de páginas que la mayoría, o menos. Puede sobrar un corte que parte un examen en dos, o ser un examen corto de verdad (alguien que entregó solo la portada, por ejemplo).",
    hacer: [
      "Mira esta página y las del examen anterior: ¿es una portada?",
      "Si no lo es, haz clic en ella para quitar el corte.",
      "Si el examen está bien así, pulsa «Confirmar». Si el corte lo has puesto tú, es solo un aviso: no hace falta confirmarlo.",
    ],
  },
  "antes-primer-corte": {
    titulo: "Antes del primer corte",
    que: "Esta página va antes del primer examen: no irá en ningún PDF.",
    hacer: [
      "Si es una portada, haz clic para que empiece un examen.",
      "Si es una hoja suelta que sobra, pulsa «Confirmar»: no irá en ningún PDF.",
    ],
  },
  "modelo-sin-leer": {
    titulo: "Modelo sin leer",
    que: "No se ha encontrado en la portada ninguna palabra de los modelos.",
    hacer: ["Mira la portada y pulsa el modelo que le corresponde, o «Sin modelo»."],
  },
  "modelo-distinto": {
    titulo: "No es el leído",
    que: "Has elegido un modelo distinto del que Aurora leyó en la portada (o del de su original). Puede ser lo correcto, o un clic en el botón equivocado.",
    hacer: ["Comprueba el modelo en la portada.", "Si es el que has elegido, púlsalo otra vez para confirmarlo; si no, pulsa el correcto."],
  },
  "modelo-no-coincide": {
    titulo: "No coincide con su original",
    que: "Por su aspecto, este examen corresponde a un original, pero lo que dice su portada no coincide con lo que dicen las demás portadas de ese modelo.",
    hacer: ["Comprueba el modelo en la portada.", "Pulsa el correcto; pulsar el ya marcado lo confirma."],
  },
  "sin-estudiante": {
    titulo: "Sin estudiante",
    que: "Este examen no tiene estudiante: irá al ZIP de casos especiales, con su número de página, en lugar de a la carpeta o el PDF de un estudiante.",
    hacer: ["Lee el nombre en la cabecera.", "Búscalo en «Asignar a…» y elígelo."],
  },
  "sin-moodle": {
    titulo: "Sin ID en la tarea",
    que: "Este estudiante no está en la tabla de la tarea: no se puede crear su carpeta para Moodle, así que va al ZIP de casos especiales.",
    hacer: ["Comprueba que es el estudiante correcto.", "Si lo es, súbelo a mano en Moodle, o revisa la tabla de la tarea."],
  },
  "problema-sin-asignar": {
    titulo: "Sin problema",
    que: "Aurora no ha podido leer qué problema es (ni en la casilla «Problema» ni al principio de la respuesta), o lo leído no basta para proponer uno: en las pruebas, sus suposiciones en estos casos acertaban menos de la mitad de las veces. Si la exportas así, la hoja va a «-otros.pdf»: no se pierde.",
    hacer: [
      "Mira la hoja (o amplíala) y elige su problema en «Asignar a…»: los más probables salen primero.",
      "Si es una hoja en sucio o no es de ningún problema, elige «Otras hojas (borrador…)».",
    ],
  },
  "problema-distintos": {
    titulo: "Números distintos",
    que: "La casilla «Problema» y el principio de la respuesta dicen problemas distintos: uno de los dos está mal escrito o mal leído (a veces la casilla está tachada).",
    hacer: ["Mira la hoja y elige el problema correcto en «Asignar a…», o «Confirmar» si el propuesto está bien."],
  },
  "problema-poco-seguro": {
    titulo: "Problema poco seguro",
    que: "Aurora ha leído algo, pero no está segura de qué problema es. El porcentaje es lo probable que es el propuesto.",
    hacer: ["Si es el suyo, pulsa «Confirmar»; si no, elige otro en «Asignar a…»."],
  },
  "problema-dos": {
    titulo: "Dos problemas en la hoja",
    que: "La casilla dice un problema y la respuesta empieza por otro: parece que la hoja tiene los dos (por ejemplo, una cuestión corta arriba y el problema debajo). Irá a los dos archivos, para que quien corrija cada uno la vea entera.",
    hacer: [
      "Si es así, pulsa «Confirmar».",
      "Si solo tiene uno, en «Asignar a…» elige «Dejar solo …».",
    ],
  },
  "nombre-dudoso": {
    titulo: "Nombre poco seguro",
    que: "Aurora no está segura de haber leído bien este nombre. El porcentaje es lo probable que es que sea este estudiante; uno bajo no significa que esté mal, solo que hay que mirarlo.",
    hacer: [
      "Compara el nombre escrito con el asignado.",
      "Si coincide, pulsa «Confirmar»; si no, elige otro en «Asignar a…».",
    ],
  },
  "nombre-por-descarte": {
    titulo: "Asignado por descarte",
    que: "Lo que se lee en este examen se parece más a otro estudiante, que ya tiene un examen donde su nombre se lee mejor. Aurora le ha dado el más probable de los que quedaban libres, pero no es lo que dice la página: suele pasar con un nombre que no se ha podido leer (muy pequeño o muy claro).",
    hacer: [
      "Mira el nombre escrito en el examen.",
      "Si es el asignado, pulsa «Confirmar»; si no, elige el estudiante correcto en «Asignar a…».",
    ],
  },
  "grupo-no-concuerda": {
    titulo: "Grupo escrito no concuerda",
    que: "El grupo que se lee claramente en las páginas de este examen (la letra entre paréntesis) no concuerda con el del estudiante asignado según la tabla de grupos. Puede que el estudiante se equivocara de grupo, pero también que el examen sea de otro estudiante con un nombre parecido.",
    hacer: [
      "Mira el nombre escrito en el examen.",
      "Si es el asignado, pulsa «Confirmar»; si no, elige el estudiante correcto en «Asignar a…».",
    ],
  },
  "mayoria-escribe": {
    titulo: "La mayoría escribe aquí",
    que: "Más de la mitad de los estudiantes escribieron en esta página del enunciado: puede ser una página de respuestas, así que Aurora propone mantenerla.",
    hacer: ["Abre algunas con la lupa.", "Si tienen respuestas, mantenla; si solo son marcas sueltas, puedes quitarla."],
  },
  "pagina-dudosa": {
    titulo: "Tiene algo escrito",
    que: "Tiene poco escrito: un tachón, una marca, el calco de la otra cara o una respuesta muy corta.",
    hacer: [
      "Ábrela con la lupa.",
      "Si está bien como indica su interruptor (Mantener), pulsa «Confirmar». «Mantener todas» o «Quitar todas» las deciden todas a la vez.",
      "Si no, un clic en la tarjeta (o en la otra mitad del interruptor) lo cambia.",
    ],
  },
};

// The Moodle guides: where each table is downloaded, and how Aurora's ZIPs
// are uploaded. Opened in the help panel from the links «¿Cómo la
// descargo?» under the tables' boxes, «Cómo subirlos a Moodle» on the
// confirm screen, and the items of the panels that name them (AYUDA's
// `guia`). Each step
// is one screenshot (static/ayuda/<imagen>.webp, drawn at double
// resolution, its numbers drawn on it) and its numbered actions, in the
// same order as the numbers on the picture.
export const GUIAS = {
  "tabla-grupos": {
    titulo: "Descargar la tabla de grupos",
    enlace: "Dónde se descarga la tabla de grupos",
    intro: "Los estudiantes del curso con su grupo, desde la página del curso en Moodle.",
    pasos: [
      {
        imagen: "moodle-grupo-01",
        texto: "En la página del curso:",
        acciones: ["Pulsa el engranaje de la derecha.", "Despliega «Usuarios».", "Pulsa «Usuarios inscritos»."],
      },
      {
        imagen: "moodle-grupo-02",
        texto: "Deja solo a los estudiantes:",
        acciones: ["En el filtro, elige «Roles».", "Elige «Alumno».", "Pulsa «Aplicar filtros»."],
      },
      {
        imagen: "moodle-grupo-03",
        texto: "Al final de la lista:",
        acciones: ["Pulsa «Seleccione a todos los usuarios».", "Abre «Con los usuarios seleccionados…»."],
      },
      {
        imagen: "moodle-grupo-04",
        texto: "En «Descargar datos de tabla como»:",
        acciones: ["Elige «Valores separados por comas (.csv)» o «Microsoft Excel (.xlsx)»."],
        cierre: "La tabla trae la columna «Grupos», que es la que Aurora necesita.",
      },
    ],
    nota: "Si tu Moodle se ve distinto, busca «Participantes» en la página del curso.",
  },
  "tabla-tarea": {
    titulo: "Descargar la tabla de la tarea",
    enlace: "Dónde se descarga la tabla de la tarea",
    intro: "La hoja de calificaciones de la tarea donde subirás los exámenes. Antes, la tarea tiene que permitirla.",
    pasos: [
      {
        imagen: "moodle-tarea-01",
        texto: "Al crear la tarea (o en su «Configuración»):",
        acciones: [
          "Despliega «Tipos de retroalimentación».",
          "Marca «Archivos de retroalimentación»: así podrás subir después el ZIP de Aurora.",
          "Marca «Hoja de calificaciones externa»: es la tabla que vas a descargar.",
        ],
        cierre: "Guarda los cambios.",
      },
      {
        imagen: "moodle-tarea-02",
        texto: "Entra en la tarea:",
        acciones: ["Pulsa el engranaje de la derecha.", "Pulsa «Entregas»."],
      },
      {
        imagen: "moodle-tarea-03",
        texto: "En la lista de entregas:",
        acciones: ["Pulsa «Acciones».", "Pulsa «Descargar la hoja de calificaciones»."],
      },
    ],
    nota: "Si tu Moodle se ve distinto, busca «Ver todas las entregas» en la tarea.",
  },
  "subir-zip": {
    titulo: "Subir los ZIP a Moodle",
    enlace: "¿Cómo subir los ZIP a Moodle?",
    intro:
      "Cada ZIP para Moodle se sube a la tarea de la que descargaste la tabla; si hay varios, uno tras otro. Moodle no mira las carpetas de fuera (grupo, modelo): busca la de cada estudiante. Si la tarea tiene grupos separados, elige «Todos los participantes» antes de subirlo, o súbelo una vez por grupo. El de casos especiales no: esos exámenes se suben a mano.",
    pasos: [
      {
        imagen: "moodle-tarea-02",
        texto: "Entra en la tarea:",
        acciones: ["Pulsa el engranaje de la derecha.", "Pulsa «Entregas»."],
      },
      {
        imagen: "moodle-subir-01",
        texto: "En la lista de entregas:",
        acciones: ["Pulsa «Acciones».", "Pulsa «Subir archivos de retroalimentación en un ZIP»."],
        cierre: "Elige el ZIP de Aurora y confirma: Moodle enseña a qué estudiante va cada archivo antes de guardarlo.",
      },
    ],
    nota: "La opción solo aparece si la tarea tiene marcado «Archivos de retroalimentación» (en sus «Tipos de retroalimentación»).",
  },
};

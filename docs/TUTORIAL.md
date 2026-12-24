# Aurora: tutorial

Aurora separa un PDF con todos los exámenes escaneados en un PDF por
estudiante y los prepara en un ZIP: para Moodle, con un PDF por estudiante
o, sin tablas de Moodle, numerados. Si quieres, también separa cada examen
en un PDF por problema. Esta guía explica qué
preparar, qué hace cada pantalla y cómo funciona por dentro, sin entrar en
fórmulas.

## 1. Lo esencial

- **Todo ocurre en tu ordenador.** Aurora abre una página en tu navegador,
  pero ningún archivo sale de tu equipo. Al pulsar «Salir» (o hora y media
  después de cerrar la página) se borra todo lo que cargaste y generaste.
- **No se escribe nada hasta el final.** Puedes revisar y corregir todo;
  el ZIP solo se crea al pulsar «Generar y descargar ZIP».
- **Aurora propone y tú confirmas.** Lo que no tiene claro sale en
  **ámbar** («para revisar»: puede estar bien); lo que causaría un problema, en
  **rojo**. El recuadro flotante de la derecha cuenta ambos y te lleva a
  cada uno.
- **Un clic cambia, «Confirmar» deja las cosas como están.** En todas las
  pantallas de revisión: un clic pone o quita un corte, o cambia el
  interruptor de una página; si algo en ámbar está bien así, su botón
  «Confirmar» quita el aviso. «Confirmar» es para lo que propone Aurora:
  si tú cambias algo en contra de lo que ve, solo te avisa.
- **La ayuda está en cada pantalla.** El botón **«Ayuda»**, arriba a la
  derecha junto a «Acerca de» (o **F1** en Windows y Linux; si bajas por
  una página larga, el botón te sigue, a la derecha), abre a la
  derecha qué hacer en la pantalla en la que estás y qué significa cada
  cosa; pasando el ratón por el nombre de cada cosa, Aurora te la señala
  en la pantalla, y si no está a la vista (o son tarjetas repartidas por
  la pantalla), **«Señálamelo»** te lleva hasta ella. Cada aviso de una tarjeta empieza
  por el icono de su motivo y acaba en una **ⓘ** que explica por qué sale
  y qué hacer. Las pantallas de revisión
  empiezan con «Cómo funciona esta pantalla», abierto la primera vez.

## 2. Antes de empezar

### Abrir Aurora la primera vez

Aurora no está firmada digitalmente, así que la primera vez el sistema
avisa (no porque sea peligrosa, sino porque no la reconoce):

- **Windows** muestra una ventana azul, «Windows protegió su PC». No
  pulses «No ejecutar»:

  1. Pulsa **«Más información»**, el enlace bajo el texto.

     <img src="imagenes/windows-smartscreen-1.png" width="400" alt="La ventana «Windows protegió su PC», con el enlace «Más información» señalado">

  2. Aparecen el nombre de la aplicación y un botón nuevo: pulsa
     **«Ejecutar de todas formas»**.

     <img src="imagenes/windows-smartscreen-2.png" width="400" alt="La misma ventana con el botón «Ejecutar de todas formas» señalado">
- **macOS** no la deja abrir: ve a **Ajustes del Sistema → Privacidad y
  seguridad** y pulsa **«Abrir igualmente»** junto a su nombre.

Los pasos completos están en el
[README](../README.md#descarga). Solo hace falta una vez.

### Escanear

- **A doble cara**, siempre: cada hoja son dos páginas del PDF, aunque una
  cara esté en blanco. **No actives** en el escáner la opción de omitir
  páginas en blanco: desplazaría todas las páginas siguientes.
- **Cada examen empieza por su portada.** Sin el examen original, el PDF
  debe empezar por una portada.
- Puedes escanear el montón **en varias partes**: carga todos los PDF y
  ordénalos en la lista; un examen puede empezar en un PDF y acabar en el
  siguiente. Si un PDF que no es el último tiene un número impar de
  páginas, Aurora te avisa: probablemente falta una cara en blanco.
- No pasa nada si alguna hoja entra **del revés** o la portada **dada la
  vuelta**: Aurora lo detecta, lo corrige y te lo indica.

### Qué descargar de Moodle (opcional)

| Archivo | De dónde | Qué aporta |
|---|---|---|
| **Tabla de grupos** | La lista de participantes del curso, exportada con las columnas Nombre, Apellido(s), Número de ID y **Grupos** | Los nombres de los estudiantes y su grupo |
| **Tabla de la tarea** | La hoja de calificaciones descargada de la tarea | El ID en la tarea de cada estudiante (su número de participante en ella), para subir los PDF a esa tarea |

Valen `.ods`, `.xlsx`, `.xls` y `.csv`. Si el «Número de ID» viene como
correo (`198412345@alumnos.universidad.es`), Aurora se queda con lo que va
antes de la @.

En Aurora, el enlace **«¿Cómo la descargo?»** debajo de cada recuadro abre
estos mismos pasos en la ayuda. Si tu Moodle se ve distinto, busca
«Participantes» en el curso y «Ver todas las entregas» en la tarea.

#### La tabla de grupos

1. En la página del curso: pulsa el engranaje de la derecha (1), despliega
   «Usuarios» (2) y pulsa «Usuarios inscritos» (3).

   <img src="../aurora_exam_splitter/web/static/ayuda/moodle-grupo-01.webp" width="413" alt="El menú del engranaje del curso, con «Usuarios inscritos»">

2. Deja solo a los estudiantes: en el filtro, elige «Roles» (1) y
   «Alumno» (2), y pulsa «Aplicar filtros» (3).

   <img src="../aurora_exam_splitter/web/static/ayuda/moodle-grupo-02.webp" width="688" alt="El filtro de usuarios por rol «Alumno»">

3. Al final de la lista: pulsa «Seleccione a todos los usuarios» (1) y
   abre «Con los usuarios seleccionados…» (2).

   <img src="../aurora_exam_splitter/web/static/ayuda/moodle-grupo-03.webp" width="523" alt="El botón para seleccionar a todos los usuarios">

4. En «Descargar datos de tabla como», elige «Valores separados por comas
   (.csv)» o «Microsoft Excel (.xlsx)» (1). La tabla trae la columna
   «Grupos».

   <img src="../aurora_exam_splitter/web/static/ayuda/moodle-grupo-04.webp" width="490" alt="Las opciones de descarga de la tabla">

#### La tabla de la tarea

1. Al crear la tarea (o en su «Configuración»): despliega «Tipos de
   retroalimentación» (1) y marca «Archivos de retroalimentación» (2: así
   podrás subir después el ZIP de Aurora) y «Hoja de calificaciones
   externa» (3: es la tabla que vas a descargar). Guarda los cambios.

   <img src="../aurora_exam_splitter/web/static/ayuda/moodle-tarea-01.webp" width="480" alt="Los tipos de retroalimentación de la tarea">

2. Entra en la tarea: pulsa el engranaje de la derecha (1) y «Entregas» (2).

   <img src="../aurora_exam_splitter/web/static/ayuda/moodle-tarea-02.webp" width="413" alt="El menú del engranaje de la tarea, con «Entregas»">

3. En la lista de entregas: pulsa «Acciones» (1) y «Descargar la hoja de
   calificaciones» (2).

   <img src="../aurora_exam_splitter/web/static/ayuda/moodle-tarea-03.webp" width="457" alt="El menú «Acciones» de las entregas">

### Qué obtienes según lo que cargues

<table>
  <thead>
    <tr>
      <th colspan="3">Cargas</th>
      <th rowspan="2">Aurora…</th>
      <th rowspan="2">El ZIP contiene</th>
    </tr>
    <tr>
      <th>PDF escaneado</th>
      <th>Tabla de grupos</th>
      <th>Tabla de la tarea</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td align="center">✓</td><td align="center">—</td><td align="center">—</td>
      <td>solo separa los exámenes</td>
      <td><code>0001.pdf</code>, <code>0002.pdf</code>… en el orden del escaneo</td>
    </tr>
    <tr>
      <td align="center">✓</td><td align="center">✓</td><td align="center">—</td>
      <td>lee los nombres</td>
      <td>cada PDF con el ID y las iniciales de su estudiante (<code>ID-iniciales.pdf</code>); no sirve para la retroalimentación de Moodle</td>
    </tr>
    <tr>
      <td align="center">✓</td><td align="center">—</td><td align="center">✓</td>
      <td>lee los nombres</td>
      <td>una estructura válida para la retroalimentación de la tarea de Moodle</td>
    </tr>
    <tr>
      <td align="center">✓</td><td align="center">✓</td><td align="center">✓</td>
      <td>lee los nombres y el grupo escrito</td>
      <td>una estructura válida para la retroalimentación de Moodle, que también puedes organizar por grupo</td>
    </tr>
  </tbody>
</table>

Cómo se organiza la descarga (por grupo, por modelo, en uno o varios ZIP)
se elige al final, en «Exportar».

### Otros archivos (opcionales, en «Más opciones»)

- **El examen original** (un PDF por modelo): Aurora busca en el escaneo
  la página más parecida a su portada, así que el PDF ya no tiene que
  empezar por una portada; además asocia cada examen a su modelo y limpia
  mucho mejor el enunciado.
- **Otras hojas impresas** (fórmulas, tablas…): para reconocerlas al
  limpiar. Nunca se toman por un modelo ni por una portada.

## 3. Pantalla a pantalla

Las pantallas aparecen en este orden; las de revisión solo cuando hacen
falta. La lista de la izquierda enseña los pasos de esta vez y en cuál
estás (con la ventana estrecha o la ayuda abierta, solo sus números: al
pasar el ratón por encima se ven los nombres).

### Cargar archivos

Arrastra cada archivo a su recuadro (o haz clic en el recuadro para
elegirlo; con el teclado, **Tab** hasta el recuadro e **Intro**). Cada uno se comprueba al momento: verás «28 páginas», «78
estudiantes · 3 grupos»… o un error en ese recuadro. Un archivo aceptado
aparece como una etiqueta con una **×** para quitarlo. Debajo de cada tabla
de Moodle, **«¿Cómo la descargo?»** enseña dónde está en Moodle (los pasos
están en «Qué descargar de Moodle», arriba), y una línea te dice qué vas a
obtener.

**Modo de revisión**: una barra de menos a más revisión.

| Nivel | Qué ves |
|---|---|
| Completa | todas las páginas y todos los exámenes |
| Moderada (por defecto) | en cada pantalla, solo lo que hay que revisar (ámbar) y los problemas (rojo); «Ver todo» enseña el resto. En los cortes, lo oculto queda como una tarjeta vacía («··· 7 páginas sin avisos») que lo enseña al pulsarla, y un examen con muchas más o menos páginas se ve entero, de su corte al siguiente |
| Mínima | como la moderada, pero se salta las pantallas sin nada que revisar, y las páginas seguro en blanco se quitan sin enseñarlas |
| Nadie al volante | ninguna pantalla de revisión: del análisis pasa directamente a «Exportar» |

Las dos últimas son arriesgadas: lo que Aurora da por bueno no lo verás.

**Más opciones** (plegado, al final): el examen original, otras hojas impresas, las
palabras de los modelos, la limpieza de los PDF y cómo separar cada examen. Su título resume lo que
has puesto dentro («· 2 originales · limpiar el enunciado»), y se abre solo
si hay algo puesto.

**Examen original, modelos y hojas adicionales** (dentro de «Más opciones»): primero
el examen original (uno por modelo) y las otras hojas impresas; sin el
original, el PDF debe empezar por una portada. Si la portada dice «Modelo A», «Tipo 2»,
«Versión 1»…, Aurora lo reconoce sola. Si tus exámenes se distinguen por
otras palabras, añádelas en «Palabras clave para distinguir los modelos» (cuentan
salvo que haya dos originales de modelo o más, que mandan):

- Escribe las palabras de cada modelo, por ejemplo **FINAL** y **PARCIAL**:
  cada examen va al modelo cuya palabra lleva su portada.
- Una palabra que está en casi todas las portadas se toma como etiqueta, y
  el modelo es la palabra que la sigue: con **EXAMEN**, los modelos serán
  «EXAMEN FINAL» y «EXAMEN PARCIAL» (si van justo detrás).
- Con una sola palabra (por ejemplo, solo FINAL), los demás exámenes van a
  «Otro».

**Limpiar los PDF**: quitar del PDF de cada estudiante el
enunciado (las páginas impresas, salvo la portada) y las caras en blanco de
las hojas de respuesta. Antes de generar el ZIP verás qué se quitaría.

**Cada examen, en**: una escala de tres posiciones, para repartir la
corrección entre varias personas:

- **Todo junto** (como viene): un PDF por examen.
- **Enunciado aparte**: lo impreso (portada, enunciado y un test
  contestado en él) en un PDF, y lo escrito a mano en otro. Aurora no lee
  nada más: reconoce lo impreso por el original, si lo cargaste, o porque
  se repite al principio de casi todos los exámenes. Lo revisarás antes
  de exportar. Si el test se entrega en una hoja aparte (de burbujas, por
  ejemplo), carga su original en «Otras hojas impresas»: así Aurora la
  reconoce esté donde esté.
- **Enunciado y cada problema aparte**: lo impreso en un PDF, y cada
  problema en el suyo. Aurora lee en cada hoja de respuesta la casilla
  «Problema» y el principio de la respuesta («Problema 3», «Ejercicio 2»,
  «3)»…), y lo revisarás en su propia pantalla antes de exportar.

Con la última:

- **«Definir los problemas…»** (opcional) abre el editor de problemas.
  Cada fila es un PDF de cada estudiante, y sus pastillas, los problemas
  que lleva:
  - **«Del 1 al N»** añade los problemas numerados; **«Un problema con
    nombre…»**, los que no llevan número (un bonus, una cuestión, un test).
  - **Arrastra una pastilla a otra fila** para que esos problemas vayan
    en el mismo PDF (`…-p3-p4.pdf`): Aurora los sigue leyendo uno a uno.
  - **Suéltala encima de otra pastilla** si es el mismo problema con otro
    nombre: «bonus / extra» se lee igual escriba el estudiante una palabra
    u otra, y el PDF lleva la primera (`…-bonus.pdf`). La × de un nombre
    lo vuelve a separar.
  - Al hueco de abajo, un PDF para ella sola; su × (al pasar por encima)
    la quita. Con el teclado: Alt y las flechas la mueven de fila, Suprimir
    la quita.
  - **«Usar estos»** pone los números que Aurora leyó en las casillas de
    unas hojas, si los vio.
  - Sin definir, Aurora busca los números por su cuenta. Lo definido se
    resume debajo de la escala.
- Al activarlo, Aurora echa un vistazo a unas cuantas hojas del PDF (unos
  segundos). Si no ve una casilla «Problema» (hojas en blanco o
  cuadriculadas sin ella), avisa: tendrá que fiarse del principio de cada
  respuesta y habrá más hojas que revisar.
- Los problemas son de este examen: se conservan al volver para el
  siguiente grupo y se vacían con «Quitar los archivos cargados». La escala es una
  opción más, como la limpieza.

Al final de «Más opciones», **«Restablecer la configuración»** vuelve el
modo de revisión, la limpieza, cómo separar cada examen y el orden de la
limpieza a como vienen de fábrica (no quita archivos). Está en gris si ya
están así. Aurora empieza así cada vez que la abres.

Pulsa **«Analizar los exámenes»**. Mientras está en gris, al lado dice
qué falta (por ejemplo, «Carga el PDF escaneado para empezar»).

**«Quitar los archivos cargados»** (abajo a la izquierda, en rojo) quita
todos los archivos, las palabras de los modelos, los problemas definidos y la
zona del nombre, para empezar con otro examen. Siempre pregunta antes (y avisa si se perdería
una revisión hecha), por si se pulsa sin querer.

Si vuelves aquí desde la revisión de los cortes sin cambiar nada,
**«Seguir con la revisión»** te devuelve a ella tal como la dejaste;
«Analizar de nuevo» repite el análisis desde el principio (y pregunta
antes, porque la revisión se pierde).

Si cambias una tabla, un original o una opción sin cambiar los PDF
escaneados, **«Analizar los exámenes»** tarda mucho menos, porque no
vuelve a leer las páginas, y conserva lo que hayas revisado: tus cortes,
los estudiantes que elegiste (si siguen en la tabla) y lo demás que siga
valiendo. Si el cambio puede hacerte perder algo de lo que elegiste,
pregunta antes. Con otros PDF escaneados se empieza de cero.

Si cancelas un análisis, el siguiente de los mismos PDF aprovecha las
páginas ya leídas.

### Procesando

Una barra por fase, cada una con su tiempo restante, y abajo, junto a
«Cancelar», el tiempo restante en total (aproximado: se ajusta a la
velocidad de tu equipo en los primeros segundos):

- **Buscar las portadas**: lee la parte de arriba de cada página impar. Es
  la fase larga (en un portátil reciente, unos 11 minutos para 3.700
  páginas).
- **Leer los nombres escritos** (con alguna tabla de Moodle): un par de
  minutos más.
- **Leer los problemas** (si elegiste «Enunciado y cada problema aparte»): la casilla
  «Problema» de cada hoja; poco más.
- **Comparar con los originales** y/o **Buscar las páginas en blanco**
  (con los originales o alguna opción de limpieza).

Si te has equivocado de archivo, «Cancelar» detiene el análisis (pregunta
antes: «Detener» o «Seguir analizando») y te lleva a la carga.

### Revisar y editar los cortes

Las páginas impares en miniatura; las que empiezan un examen, resaltadas,
con el número de páginas del examen debajo.

- **Un clic en una página** añade o quita un corte ahí. La lupa la amplía.
- En **ámbar**: un corte que no parece una portada, una página sin corte
  que sí lo parece, una en la que no está claro («¿Es una portada?»), un
  examen con muchas más o muchas menos páginas que la mayoría (la tarjeta dice cuántas tiene la
  mayoría), o páginas antes del primer corte (no irían en ningún PDF).
- Si una tarjeta en ámbar está bien así, pulsa su **«Confirmar»**: deja de
  estar en ámbar sin tocar los cortes (también se puede deshacer).
- En **rojo**: más cortes que estudiantes.
- Si vuelves aquí después de revisar estudiantes o la limpieza, lo que
  elegiste se conserva en los exámenes que no cambian de páginas; en los
  que cambian, Aurora vuelve a proponer (y pregunta antes, si elegiste
  su estudiante).
- Cada página donde empieza un examen lleva la etiqueta azul **«Corte»**,
  abajo a la izquierda, aunque la tarjeta esté en ámbar. Al pulsar una
  página, su aviso de aspecto desaparece: ya lo has decidido tú. Si pones
  un corte en una página que claramente no es una portada, o lo quitas de
  una que claramente lo es, queda en ámbar como aviso («No parece una
  portada», «Parece una portada»). Una página que has pulsado no lleva
  «Confirmar», ni siquiera si su examen queda corto: lo has decidido tú, y
  «Confirmar» es solo para lo que propone Aurora. Si quitas
  por error el corte de un examen, no pasa desapercibido: el examen de
  antes se queda con el doble de páginas y sale en ámbar («muchas más que
  la mayoría»); «Deshacer» lo arregla.
- Con el teclado: **Tab** (**Tabulador** en el Mac) llega a cada página e
  **Intro** (**Retorno** en el Mac) hace lo mismo que el clic.
- **«Deshacer»** (en el aviso, el botón redondo de abajo a la izquierda, o
  **⌘Z** en el Mac, **Ctrl+Z** en Windows y Linux) revierte los cambios
  uno a uno, y lo deja todo como estaba, también lo que estaba en ámbar.
  Funciona igual en los modelos, los estudiantes y la limpieza.
- Unas notas indican las páginas que se han girado, las hojas que se han
  dado la vuelta y, con varios PDF, dónde empieza cada uno.

### Revisar los modelos (si hay dos modelos o más)

Una tarjeta por examen, en cuadrícula: la línea de la portada donde se ha
leído el modelo, enmarcada (si no se ha leído nada, la parte de arriba
entera). Debajo, un selector con los modelos y «Sin modelo». Con los originales,
cada modelo se llama como dice su portada («Modelo A»), o, si no dice
nada, como su archivo. Los modelos van por orden alfabético.

- En **ámbar**: «Modelo sin leer», o «No coincide con su original». Pulsa el modelo correcto; pulsar el que ya está marcado lo
  confirma.
- Si eliges un modelo distinto del leído, la tarjeta queda en ámbar
  («No es el leído (Modelo A)»), por si fue un clic equivocado: vuelve a
  pulsarlo para confirmarlo.
- Los exámenes «Sin modelo» van a su propio ZIP.

### Asignar estudiantes (con alguna tabla de Moodle)

Una tarjeta por examen: la cabecera de su portada, enmarcada, y, debajo, en
grande y con el icono de estudiante delante, el estudiante que Aurora ha
leído, con su grupo, para compararlo con lo
escrito. A la derecha, dónde está la portada en tu PDF («Página 52»; con
varios PDF, «Página 52 de examenes102.pdf») y el modelo.

- **Un recuadro azul** marca dónde ha leído Aurora el nombre (línea
  continua) y el grupo (discontinua). Si una página no tiene recuadro, el
  nombre no se ha leído ahí; un nombre poco seguro suele no tenerlo.
- **Las flechas ‹ ›** sobre la cabecera pasan por las demás páginas del
  examen (las hojas de respuesta), por si el nombre está en otra hoja; el
  botón de abajo a la derecha abre el examen entero, página a página.
- Si el estudiante no escribió el nombre en la portada pero sí en una hoja,
  la tarjeta se abre en esa hoja y lo dice («Nombre leído en esta página, no
  en la portada»).

- **Nombre poco seguro (9 %)** (ámbar, con lo probable que es que sea ese
  estudiante): compara con lo escrito y pulsa **«Confirmar»**, o elige otro.
- **Asignado por descarte** (ámbar): lo escrito se parece más a otro
  estudiante, que ya tiene un examen donde su nombre se lee mejor, y Aurora
  le ha dado el más probable de los que quedaban. Suele ser un nombre que
  no se ha podido leer (muy pequeño o muy claro): míralo igual.
- **Grupo escrito no concuerda (F)** (ámbar, con la tabla de grupos): en el
  examen se lee claramente un grupo que no concuerda con el del
  estudiante asignado. Puede que se equivocara de grupo, o que el examen
  sea de otro estudiante de nombre parecido: mira el nombre.
- En **rojo**: **«Sin estudiante»** (ningún estudiante para ese examen:
  elige uno, o irá al ZIP de casos especiales) y **«Sin ID en la tarea»**
  (el estudiante no está en la tabla de la tarea: su examen irá al ZIP de
  casos especiales; comprueba que es el correcto).
- Para cambiarlo, pulsa **«Asignar a…»**: aparecen los sugeridos (con su
  probabilidad) y los estudiantes sin asignar; o escribe parte del nombre o
  del ID, como en un buscador. Uno que ya está en otro examen sale en rojo
  («ya en otro examen»): si lo eliges, ese otro examen recibe su siguiente
  candidato más probable, en ámbar para que lo confirmes (o se queda sin
  estudiante, en rojo).
- **«Ir al examen de…»**, arriba, busca a un estudiante y salta a su
  examen.
- **«Zona del nombre: Ajustar / Redibujar»**: arrastra sobre una cabecera
  para marcar dónde se escribe el nombre; todas las tarjetas se amplían
  ahí, con los lados difuminados («Quitar zoom» lo deshace). Aurora ya la propone a partir de los
  nombres leídos.
- **«Cabecera: Más / Menos»** enseña más o menos altura de la portada, por
  si el nombre queda cortado.
- **«Deshacer»** (o **⌘Z** / **Ctrl+Z**) revierte los cambios uno a uno.

### Limpieza de los PDF (con alguna opción de limpieza)

- **Enunciado**: una tarjeta por página del examen (la portada y cada
  página del enunciado; con los originales, agrupadas por modelo), con
  **Mantener | Quitar** para todos los exámenes a la vez. Sin los
  originales, las hojas del enunciado son las primeras que se parecen en
  casi todos los exámenes (de cada modelo, si hay varios). El reverso sin
  imprimir de una hoja del enunciado (el de su última hoja, por ejemplo) es
  una tarjeta más del enunciado, no una cara de las hojas de respuesta. Si la mayoría
  escribe en una página, se propone mantenerla. En el siguiente grupo del
  mismo examen, las páginas del enunciado empiezan como las dejaste
  («Como en el PDF anterior»); la portada se vuelve a preguntar. Las páginas con algo
  escrito de lo que quitas aparecen en un apartado plegable, que se abre al
  quitar una página, y se mantienen salvo que las quites («Mantener todas» /
  «Quitar todas»: con eso quedan decididas, sin «Confirmar»).
- **Caras en blanco de las hojas de respuesta**, todas juntas, cada una
  con el estudiante al que pertenece y su página en tu PDF: las que están
  en blanco se quitan; las que tienen algo escrito (ámbar) se mantienen
  salvo que las quites. Un clic en una página cambia su interruptor,
  también en las de ámbar; si una está bien como dice su interruptor, pulsa
  **«Confirmar»**. Es la misma regla en todas las pantallas: un clic
  cambia, «Confirmar» deja las cosas como están.
- **«Con algo escrito: Mantener todas | Quitar todas»** decide a la vez
  todas las caras con algo escrito (dejan de estar en ámbar); luego
  corriges las pocas que no con su interruptor. Al lado, cuántas hay y
  cuántas quedan por revisar. **«Ordenar»**: «Más escrito primero» (de fábrica), «Menos
  escrito primero» u «Orden del archivo».
- La lupa amplía la página; con ‹ › (o las flechas del teclado) pasas a la
  anterior o la siguiente.
- Las miniaturas tienen el contraste aumentado para que se vea el lápiz
  flojo.

Quitar una página con una respuesta la pierde; mantener una en blanco no
cuesta nada. Por eso, ante la duda, Aurora mantiene.

### Revisar los problemas (si pediste separar cada problema)

Con **«Enunciado aparte»** esta pantalla se llama «Revisar el enunciado y
las respuestas» y es más sencilla: no hay lista ni problemas que arrastrar;
cada hoja de respuesta va a «Respuestas», y solo tienes que mirar que lo
impreso esté en el enunciado (una hoja mal reconocida se cambia con
«Asignar a…» → «Enunciado»). Los PDF acaban en `-enunciado.pdf` y
`-respuestas.pdf`.

Después de la limpieza (las páginas que quitas no van a ningún problema):

- **Arriba, la lista de problemas** y cuántos exámenes tienen cada uno
  («Problema 4 · 4 de 6»): uno que tienen pocos salta a la vista.
  **«Cambiar»** abre el mismo editor (por ejemplo, si olvidaste un bonus
  o quieres juntar dos problemas en un PDF); Aurora vuelve a proponer sin
  leer nada de nuevo.
- **«Páginas del enunciado»**: cada página impresa del enunciado, una vez
  para todos los exámenes, con a dónde va: al **enunciado**
  (`…-enunciado.pdf`) o, si es un **test** que se contesta en el propio
  enunciado (aunque empiece en la portada), a su problema de la lista
  (pon «test» en la lista y envía ahí sus páginas). Sin el examen
  original, Aurora reconoce el enunciado porque esas páginas se parecen
  en casi todos los exámenes.
- **Una fila por examen**: su página, su estudiante y, junto al nombre,
  **todos los problemas como pastillas**: en azul los que tiene, con
  **borde rojo los que faltan** (un estudiante puede no entregar alguno).
  Debajo, **una tarjeta por hoja de respuesta**: la parte de arriba de la
  hoja (la casilla «Problema» y cómo empieza la respuesta), con el
  problema al que irá **en azul, abajo a la derecha**. La lupa, arriba a
  la izquierda, amplía la hoja; con ‹ › recorres el examen.
- **Para dar un problema a una hoja, arrastra su pastilla** desde la fila
  hasta la tarjeta: se añade (si la hoja ya tiene uno, queda con los dos:
  irá a los dos archivos, para que quien corrija cada uno la vea entera).
  **La × de una pastilla** (al pasar el ratón por encima) se lo quita.
  También puedes usar **«Asignar a…»** debajo de cada tarjeta, como en la
  pantalla de los estudiantes: primero los sugeridos, con su
  probabilidad; «Añadir otro problema a esta hoja» (o Mayús+Intro) para
  un segundo, «Dejar solo …» para quitar uno. Si la hoja es en realidad
  del enunciado, «Enunciado»; si es una **hoja en sucio** o no es de
  ningún problema, **«Otras hojas (borrador…)»**: va a `…-otros.pdf`.
- **Una pastilla roja se puede pulsar:** abre la lupa donde ese problema
  empieza con más probabilidad. Si un examen tiene el 1 y el 3 y le falta
  el 2, abre el reverso de la hoja del problema 1; si falta el último (el
  bonus), el reverso de la última hoja. Si está ahí, sepáralo y arrastra
  la pastilla (abajo).
- **Los reversos** van con su hoja y no se ven. Si un problema empieza en
  un reverso (un bonus detrás del problema 5, o en el reverso de la
  portada), abre la hoja con la lupa, pasa a su reverso con ›, y pulsa
  **«Separar esta página»** (en azul, debajo de ‹ ›): el reverso aparece
  junto a su hoja, con el mismo problema que la página anterior (en
  gris). **Arrastra la pastilla al reverso** y solo ese reverso irá a ese
  problema; su × le devuelve el de la página anterior, y «Juntar con su
  hoja» lo vuelve a ocultar. En la lupa, **«Asignar este reverso a…»** hace
  lo mismo sin arrastrar. Una hoja del enunciado, separada igual, puede
  asignarse solo en ese examen a otro sitio que el que dice el panel.
- **Las páginas que quita la limpieza no salen** aquí, ni en la lupa. Si
  la limpieza quitó la cara de una hoja y su reverso tiene algo (una hoja
  escaneada al revés), el reverso ocupa su lugar: sale como una hoja más,
  «Sin problema», hasta que le des uno.
- **Mientras bajas por un examen, su cabecera** (el nombre y las
  pastillas) **se queda arriba**: las pastillas siempre están a mano para
  arrastrarlas.
- **En ámbar**, con su ⓘ: **«Sin problema»** (no se ha leído qué problema
  es, o lo leído no basta para proponer uno: Aurora no se arriesga a
  suponerlo; si la exportas así, va a `…-otros.pdf` y no se pierde),
  **«Números distintos»** (la casilla y la respuesta no coinciden; a veces
  la casilla está tachada), **«Problema poco seguro»** y **«Dos problemas
  en la hoja»**. Si lo propuesto está bien, pulsa **«Confirmar»**.
- Los problemas pueden venir en cualquier orden (3, 1, 4, 2…): cada uno va
  a su archivo con sus hojas en el orden del escaneo. Un salto atrás (un
  1 después de un 3) puede salir en ámbar aunque esté bien leído.

Cuántas hojas salen en ámbar depende sobre todo de si los estudiantes
rellenan la casilla «Problema»: en las pruebas, entre una de cada cinco y
una de cada tres.

### Exportar

Arriba, lo que conviene saber antes: cuántos exámenes van aparte y por
qué, si queda algún nombre por revisar, qué no se ha revisado según el modo
elegido y cuántas páginas se quitan. Debajo, cómo se organiza la descarga:

- **«Cómo se organiza la descarga»**: una fila de fichas, una por cada
  cosa por la que se puede separar en esta tanda —**Grupo** (con la tabla
  de grupos), **Modelo** (con dos modelos o más) y **Estudiante**—, en el
  orden de las carpetas, de fuera adentro. Por defecto, todas y **un solo
  ZIP**. Si separas cada examen (el enunciado aparte, o cada problema),
  hay una más, **Sección**, que empieza en «Sin usar»: llévala a la
  fila, la primera y con su › encendido, y saldrá **un ZIP por sección**
  (`aurora_enunciado.zip`, `aurora_p1.zip`…), cada uno con todo el
  árbol pero solo los PDF de esa sección: uno para cada persona que
  corrige. Moodle los suma: cada uno puede subir el suyo a la misma
  tarea.
  - **Arrastra una ficha** para cambiar el orden (o, con la ficha
    seleccionada con el tabulador, muévela con las flechas ← →).
  - **Arrástrala a «Sin usar»** (o pulsa Suprimir) para no separar por
    ella; desde ahí vuelve a la fila arrastrándola (o con Intro).
  - **Los › entre las fichas** deciden cuántos ZIP salen: el que está
    encendido (en azul) hace **un ZIP por cada cosa a su izquierda**. El
    primero, antes de todas las fichas, es «un solo ZIP». Al pasar el
    ratón por otro › se ve lo que haría. Tras el último ›, cómo se llama
    cada PDF. Cada ZIP lleva la ruta entera
    desde arriba (`Grupo A/Modelo 1/…`): si los descomprimes todos en la
    misma carpeta, se juntan en un solo árbol.
  - **«Como al principio»** vuelve a la organización de fábrica (en gris
    mientras no hayas cambiado nada). La que dejes se conserva para el
    siguiente grupo, hasta que cierres Aurora.
- **«Así quedará»**: el árbol de lo que va a salir, con el primer examen
  abierto como ejemplo; las carpetas se abren y cierran con su botón, y si
  un nivel tiene muchas, se ven tres y «··· y N más» enseña el resto. Cada PDF se llama `ID-iniciales.pdf`
  (`202699007-MC.pdf`; en las iniciales, «de», «del»… en minúscula), o
  `0001.pdf`, `0002.pdf`… sin tablas de Moodle. Si separas por
  problemas, cada examen sale en varios PDF, en la misma carpeta, con el
  problema al final del nombre: `202699007-MC-enunciado.pdf`,
  `202699007-MC-p1.pdf`, `202699007-MC-bonus.pdf`… y, si hay hojas en
  sucio o sin problema, `…-otros.pdf`. Con «Sección» en «Sin usar»,
  todos van en la carpeta del estudiante; Moodle los suma como archivos
  de retroalimentación del mismo estudiante.
- **Dos avisos** debajo: si la estructura es válida para la
  retroalimentación de Moodle (necesita la ficha «Estudiante»: cada examen
  en la carpeta de su estudiante; si
  «Estudiante» no va al final, Moodle la acepta igual, pero cada estudiante
  vería su PDF dentro de las carpetas que vayan detrás, así que lo mejor es
  ponerla al final) y
  **cuántos ZIP salen y de qué tamaño, aproximado**. Moodle limita el
  tamaño de cada archivo que se sube (cada curso el suyo): si un ZIP es
  demasiado grande, enciende un › para repartirlo. Si salen más ZIP que
  grupos o modelos hay, el aviso sale en ámbar: son más de lo habitual
  (habrá que subirlos uno a uno).
- **«Generar y descargar ZIP»** («…los ZIP» si hay varios) crea y descarga todos los ZIP (el
  navegador puede pedir permiso para descargar varios archivos). Una nota
  dice dónde quedan: en la carpeta de descargas del navegador (normalmente
  «Descargas»), con el nombre de cada ZIP.
- El ZIP de **casos especiales** (el aviso, arriba, sale en ámbar; en «Así
  quedará», el último) recoge, aparte, los exámenes sin
  estudiante y, para Moodle, los de estudiantes sin ID en la tarea (su
  número de participante en esa tarea de Moodle), con nombres que empiezan
  por `00-` para que no se pasen por alto: el del estudiante, o la página
  donde empieza el examen en su PDF escaneado (`00-sin-estudiante_pagina-41.pdf`;
  con varios PDF, también el nombre del archivo).
- Una vez exportado, debajo se dice lo que se ha generado y dónde está. Si
  después cambias la organización, los ZIP hechos se borran (ya no
  coinciden) y el botón vuelve a generarlos.
- Debajo, el enlace **«Descargar el informe de lo exportado (.xlsx)»**
  descarga, aparte de los ZIP, una hoja de cálculo con todo lo exportado:
  en la hoja «Exámenes», una fila por examen (su número en el montón, el
  estudiante con su ID, su ID en la tarea de Moodle y su grupo, de qué archivo escaneado y qué páginas sale, qué páginas se
  quitaron del PDF, el modelo, qué cambiaste en la revisión de lo que Aurora proponía, cómo se asignó el
  estudiante —leído, confirmado, sin revisar o elegido a mano— y en qué ZIP
  y archivo está); en «Sin examen», los estudiantes de la tabla que no
  tienen ninguno. Si separas por problemas, cada examen sigue siendo una
  fila, con una columna por problema (y otra para el enunciado) con sus
  páginas: una celda vacía es un problema que no entregó. «Sin revisar»
  dice qué problemas se exportaron aún en ámbar. Sirve, por ejemplo, para saber qué páginas llevó el PDF
  de alguien. Se borra con los ZIP al volver.

#### Subir los ZIP a Moodle

Cada ZIP para Moodle se sube a la tarea de la que descargaste la tabla; si
hay varios, uno tras otro. Moodle no mira las carpetas de fuera (grupo,
modelo): busca la de cada estudiante y le da lo que hay dentro (si dentro
hay más carpetas, también se las da). Un archivo con otro nombre que los
que ya tiene el estudiante se añade, no sustituye a ninguno; uno con el
mismo nombre lo sustituye. Si la tarea tiene grupos separados,
elige «Todos los participantes» antes de subirlo, o súbelo una vez por
grupo. El de casos especiales
no: esos exámenes se suben a mano. En Aurora, el enlace **«¿Cómo subir los
ZIP a Moodle?»**, encima de «Generar y descargar ZIP», abre estos pasos.

1. Entra en la tarea: pulsa el engranaje de la derecha y «Entregas» (como
   en el paso 2 de la tabla de la tarea).
2. En la lista de entregas: pulsa «Acciones» (1) y «Subir archivos de
   retroalimentación en un ZIP» (2). Elige el ZIP de Aurora y confirma:
   Moodle enseña a qué estudiante va cada archivo antes de guardarlo.

   <img src="../aurora_exam_splitter/web/static/ayuda/moodle-subir-01.webp" width="457" alt="El menú «Acciones» con «Subir archivos de retroalimentación en un ZIP»">

La opción solo aparece si la tarea tiene marcado «Archivos de
retroalimentación».

**«Volver a la pantalla principal»** prepara el siguiente grupo del mismo
examen: quita el PDF escaneado y la tabla de la tarea (cada tarea de Moodle
tiene la suya), y conserva la tabla de grupos, los originales, las
palabras de los modelos, lo que elegiste del enunciado, la zona del nombre
la configuración y la organización de la descarga. Si aún no has descargado algo, pregunta antes
(«Cancelar» o «Volver a la pantalla principal»); lo mismo «Salir».

## 4. Cómo funciona por dentro

- **Qué se lee y cuándo.** El análisis mira sobre todo las páginas impares
  (en un escaneo a doble cara, ahí están todas las portadas): de cada una
  se lee solo la parte de arriba, una vez. Es la fase larga: en un
  portátil reciente, unos 11 minutos para 3.700 páginas. Leer los nombres
  apenas añade un par de minutos, porque aprovecha lo ya leído.
- **El OCR solo se usa para leer texto**: los nombres, el grupo y las
  palabras del modelo. Todo lo demás (dónde empieza cada examen, si una
  página está en blanco, a qué página del original corresponde) se decide
  por el aspecto de las páginas, no leyendo.
- **Las portadas se reconocen por su aspecto**, no leyendo texto: la parte
  de arriba de cada página impar se reduce a una cuadrícula de tinta y se
  compara con la de una portada (la primera página, o la del original).
  Por eso no hace falta ninguna palabra clave.
- **Los nombres se leen** en la portada y en las hojas de respuesta, y se
  comparan con cada estudiante de la tabla de Moodle usando las
  probabilidades del propio reconocedor de texto, letra a letra. De ahí sale
  una probabilidad por estudiante; cada estudiante va a un solo examen, y lo
  que no llega al 90 % queda en ámbar, como «poco seguro».
- **El grupo escrito** (con la tabla de grupos) es una pista más, nunca un
  filtro: si alguien se equivoca de grupo pero escribe bien su nombre,
  manda el nombre.
- **Corregir solo lo que está en ámbar suele bastar:** cuando un examen se queda con
  el estudiante de otro, al corregirlo ese otro examen pasa a ámbar, y así
  sale a la luz la cadena entera.
- **Los problemas** (si separas por problemas) se leen en la casilla
  «Problema» de cada hoja y al principio de la respuesta, y se deciden por
  examen: una hoja sigue con el problema de la anterior o empieza uno que
  aún no ha salido (lo más probable, el siguiente de la lista). Lo que no
  está claro, o no se ha leído, sale en ámbar.
- **Las páginas en blanco** se miden comparando cada página con la plantilla
  impresa de las de su tipo (la mediana de todas): lo que sobra es lo que
  escribió el estudiante.

- **Qué se guarda y dónde.** Mientras trabajas, los archivos cargados y lo
  que se genera están en una carpeta temporal de tu ordenador; las
  opciones que eliges (la zona del nombre, el modo de revisión…) se
  guardan en el navegador mientras Aurora está abierta, y cada vez que la
  abres empiezan como vienen de fábrica. Nada se escribe donde tú no lo pidas: los
  ZIP solo aparecen en tu carpeta de descargas al pulsar «Generar y
  descargar ZIP». Al pulsar «Salir», o hora y media después de cerrar la
  página, la carpeta temporal se borra entera; si la aplicación se cerró
  de golpe, se borra al abrirla la próxima vez (pasadas dos horas).

Para quien quiera el detalle técnico (en inglés): cada fase paso a paso en
[`docs/development/WORKFLOW.md`](development/WORKFLOW.md) y las fórmulas en
[`docs/development/MATHEMATICAL_MODEL.md`](development/MATHEMATICAL_MODEL.md).

## 5. Problemas frecuentes

| Ves… | Qué pasa | Qué hacer |
|---|---|---|
| «Solo se ha encontrado una portada» | el PDF no empieza por una portada | carga el examen original, o comprueba el escaneo |
| Aviso de número impar de páginas en un PDF | el escáner omitió una cara en blanco | vuelve a escanear esa parte a doble cara, o revisa los cortes con cuidado |
| Muchos cortes en ámbar | portadas muy distintas entre sí, o escaneo irregular | revisa esos cortes; con el original suele mejorar |
| Muchos nombres poco seguros | letra difícil, o una tabla de Moodle con muchos más estudiantes que exámenes | usa una tabla solo con los que se presentaron (o pocos más) |
| Exámenes «Sin modelo» | no se leyó la palabra del modelo | elígelo en «Revisar los modelos», o añade las palabras clave de los modelos (en «Más opciones») |
| Un examen con el doble de páginas | falta un corte: dos exámenes juntos | añade el corte en la portada que falta |
| Muchas hojas «Sin problema» | los estudiantes no rellenaron la casilla «Problema», o las hojas no la tienen | arrastra a cada una la pastilla de su problema; la próxima vez, pide que rellenen la casilla |
| A un examen le faltan problemas (borde rojo) | no los entregó, o está en un reverso o en otra hoja | pulsa la pastilla roja: la lupa abre donde es más probable que esté; si está en un reverso, sepáralo y arrastra la pastilla ahí |

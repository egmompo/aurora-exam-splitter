<p align="center">
  <img src="assets/icon.png" alt="Icono de Aurora Exam Splitter" width="160">
</p>

<h1 align="center">Aurora Exam Splitter</h1>

<p align="center">
  <a href="https://github.com/egmompo/aurora-exam-splitter/releases/latest"><img src="https://img.shields.io/github/v/release/egmompo/aurora-exam-splitter?label=versi%C3%B3n" alt="Última versión"></a>
  <img src="https://img.shields.io/badge/Windows%20%7C%20macOS%20%7C%20Linux-informational" alt="Windows | macOS | Linux">
  <a href="LICENSE"><img src="https://img.shields.io/badge/licencia-AGPL--3.0-blue" alt="Licencia AGPL-3.0"></a>
</p>

<p align="center">
  Divide un PDF de exámenes escaneados en un PDF por estudiante,<br>
  con nombres y carpetas listos para la subida masiva a Moodle.
</p>

Escaneas el montón de exámenes corregidos en un solo PDF (o en varios) y
Aurora lo separa en un PDF por estudiante, lee el nombre escrito a mano
en cada examen para saber de quién es, y te lo prepara en uno o varios ZIP,
con la estructura que Moodle reconoce para subirlo a la tarea de una vez. Antes de generar nada, te enseña
todo para que lo revises y lo corrijas.

Es una aplicación para Windows, macOS y Linux que no necesita
instalación: se descarga, se abre y funciona en tu navegador, **sin que
ningún archivo salga de tu ordenador**.

## Qué hace

- **Separa los exámenes** reconociendo sus portadas por su aspecto. Con
  el examen original, el PDF no tiene que empezar por una portada.
- **Lee los nombres escritos a mano** y propone a qué estudiante de
  Moodle pertenece cada examen. Lo que no tiene claro sale en ámbar
  («Nombre poco seguro») para que lo confirmes.
- **Distingue modelos de examen y grupos de clase**: tú ordenas las
  carpetas (grupo, modelo, estudiante y, si separas cada examen, su
  parte) y eliges uno o varios ZIP: por ejemplo, uno por problema para
  cada corrector.
- **Separa cada examen**, si quieres, para repartir la corrección: el
  enunciado (con el test) aparte de lo escrito a mano, o además cada
  problema en su PDF, leyendo la casilla «Problema» de cada hoja. Las
  hojas dudosas salen en ámbar para que las revises.
- **Funciona con o sin Moodle**: sin tablas de Moodle, los exámenes salen
  numerados; con la de grupos, cada PDF con el ID y las iniciales de su
  estudiante; con la de la tarea, una estructura válida para la
  retroalimentación de Moodle.
- **Varios grupos del mismo examen, uno tras otro**: al terminar uno,
  «Volver a la pantalla principal» conserva la tabla de grupos, los
  originales, lo que elegiste del enunciado y cómo organizaste la descarga
  para el siguiente.
- **Corrige el escaneo**: páginas del revés y hojas metidas al revés en el
  escáner.
- **Limpia los PDF**, si quieres: quita el enunciado y las caras en blanco
  de las hojas de respuesta, siempre con tu revisión.
- **Un informe de lo exportado**: una hoja de cálculo con cada examen
  (de quién es, de qué páginas del escaneo sale, qué páginas se quitaron,
  cómo se asignó, qué cambiaste en la revisión y en qué ZIP está) y los estudiantes sin examen.
- **Te deja revisar tanto como quieras**, de verlo todo a no revisar nada,
  y todo se puede deshacer. Un clic cambia; lo que está bien así se
  confirma con su botón «Confirmar».
- **Ayuda en cada pantalla**: un botón «Ayuda» que explica qué hacer y te
  señala cada cosa, una ⓘ en cada aviso que dice por qué sale, y guías
  con capturas para descargar las tablas de Moodle y subir los ZIP.

## Descarga

Descarga la versión para tu sistema desde la
**[página de Aurora](https://egmompo.github.io/aurora-exam-splitter/)**, que
te ofrece la de tu sistema y explica cómo abrirla la primera vez, o desde la
[última versión publicada](https://github.com/egmompo/aurora-exam-splitter/releases/latest).

**Windows:** descarga `AuroraExamSplitter-<versión>-windows.zip`,
descomprímelo por completo y ejecuta `AuroraExamSplitter.exe` desde la
carpeta extraída (no desde dentro del zip).

La primera vez, Windows puede mostrar una ventana azul, **«Windows protegió
su PC»**: avisa de todo programa descargado que no está firmado
digitalmente (Aurora no lo está), no de que sea peligroso. Para abrirlo:

1. Pulsa **«Más información»** (el enlace bajo el texto).
2. Pulsa **«Ejecutar de todas formas»**.

Solo hace falta una vez (con imágenes, en el
[tutorial](docs/TUTORIAL.md#abrir-aurora-la-primera-vez)).

**macOS:** descarga `AuroraExamSplitter-<versión>-macos.zip`, descomprímelo
y haz doble clic en `AuroraExamSplitter.app`. La primera vez, macOS se
niega a abrirla porque no está firmada por un desarrollador identificado
por Apple. Para permitirla (solo hace falta una vez):

1. Cierra el aviso, sin trasladar la app a la papelera.
2. Abre **Ajustes del Sistema → Privacidad y seguridad**, baja hasta
   **Seguridad** y pulsa **«Abrir igualmente»** junto al nombre de la app.
3. Vuelve a hacer doble clic y confirma con **«Abrir igualmente»** y tu
   contraseña.

(Alternativa en Terminal: `xattr -d com.apple.quarantine AuroraExamSplitter.app`
quita la marca que macOS pone a lo descargado de internet.)

Aurora se ejecuta en segundo plano, sin icono en el Dock ni menú, y abre
automáticamente una pestaña del navegador. Por eso no se cierra con ⌘Q:
pulsa **«Salir»** en la página. Si cierras la pestaña sin más, sigue en
marcha hora y media y luego se cierra sola.

**Linux:** descarga `AuroraExamSplitter-<versión>-linux.zip`, descomprímelo
y ejecuta `AuroraExamSplitter` desde la carpeta extraída (si hace falta,
dale antes permisos con `chmod +x`).

(`<versión>` es la etiqueta de la versión, por ejemplo `v1.0.0`.)

Al abrirla se abre el navegador con la aplicación. No hay nada más que
configurar.

## Primeros pasos

La guía completa, pantalla a pantalla y con los problemas frecuentes, es
el **[tutorial](docs/TUTORIAL.md)**. En resumen:

1. **Escanea** los exámenes **a doble cara**, sin la opción del escáner
   que omite las páginas en blanco.
2. **Carga el PDF** en Aurora. Si quieres que lea los nombres, añade
   también las tablas de Moodle: la de grupos (los participantes del
   curso) y la de la tarea (la hoja de calificaciones). El enlace
   «¿Cómo la descargo?» debajo de cada recuadro te enseña dónde está en Moodle.
3. **Revisa** lo que Aurora propone: dónde empieza cada examen y de quién
   es. Lo que hay que revisar sale en ámbar y los problemas en rojo.
4. **Organiza la descarga** (por grupo, por modelo, en uno o varios ZIP),
   **genérala**, y sube los ZIP a la tarea de Moodle.

## Preguntas frecuentes

**¿Mis exámenes o los datos de mis estudiantes salen de mi ordenador?**
No. Aurora funciona en tu navegador, pero todo ocurre en tu equipo. Al
pulsar «Salir», o hora y media después de cerrar la página, se borra todo lo
que cargaste y generaste.

**¿Necesito Moodle?** No. Sin tablas de Moodle, Aurora separa los
exámenes y los numera en el orden del escaneo. Con las tablas, además
lee los nombres y prepara los archivos para Moodle.

**¿Y si lee mal un nombre?** Lo que no tiene claro sale en ámbar
(«Nombre poco seguro»), para que lo compruebes; para cambiarlo, eliges el estudiante
correcto en una lista. Nada se genera hasta que tú confirmas.

**¿Sirve si escaneé el montón en varias partes?** Sí: carga todos los PDF
y Aurora los une en el orden de la lista; un examen puede empezar en un
PDF y acabar en el siguiente.

**¿Cómo se cierra?** Con el botón «Salir» de la página, o sola tras hora
y media sin usarla.

**¿Cómo se desinstala?** Borrando su carpeta (en Mac,
`AuroraExamSplitter.app`). No instala nada más en el sistema.

**¿Por qué avisa Windows (o macOS) al abrirla?** Porque Aurora no está
firmada digitalmente, como muchos programas libres: el sistema avisa de
todo lo descargado que no reconoce. Se abre una vez como se explica en
[Descarga](#descarga), y no vuelve a avisar.

**¿Cuesta algo?** No. Es software libre (licencia AGPL).

Las novedades de cada versión están en la
[página de versiones](https://github.com/egmompo/aurora-exam-splitter/releases).

## Licencia y créditos

Software libre bajo la licencia AGPL-3.0 o posterior; ver
[`LICENSE`](LICENSE). Se basa en [PyMuPDF](https://pymupdf.io/), que se
distribuye con la misma licencia; el código fuente completo está en este
repositorio.

Diseño: Emanuel Mompó y Gabriel Sánchez Pérez.

Desarrollado con la ayuda de [Claude Code](https://claude.com/claude-code) (Anthropic).

El icono de la aplicación es un diseño original (páginas de examen
divididas con rayos de sol), con una cara sonriente tomada, sin
modificar, de
[`718smiley-face.svg`](https://commons.wikimedia.org/wiki/File:718smiley-face.svg)
de Wikimedia Commons: dominio público (CC0 1.0 Universal), sin obligación de
atribución, se menciona igualmente por transparencia.

---

Para desarrollar o colaborar: [`CONTRIBUTING.md`](CONTRIBUTING.md) (en inglés).

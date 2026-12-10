// The download section: shows the visitor's system first and points each
// button at that system's ZIP in the latest release. Without JavaScript,
// or if GitHub's API doesn't answer, the page still works: all three
// systems show and the buttons lead to the latest release's page.

const REPO = "egmompo/aurora-exam-splitter";
const SISTEMAS = ["windows", "macos", "linux"];

function sistemaDelVisitante() {
  const ua = navigator.userAgent || "";
  // Phones and tablets get no guess: the app doesn't run on them.
  if (/Android|iPhone|iPad/i.test(ua)) return "windows";
  if (/Windows/i.test(ua)) return "windows";
  if (/Mac OS X|Macintosh/i.test(ua)) return "macos";
  if (/Linux|X11/i.test(ua)) return "linux";
  return "windows";
}

function elegir(sistema) {
  for (const boton of document.querySelectorAll("[data-elegir]")) {
    boton.setAttribute("aria-pressed", String(boton.dataset.elegir === sistema));
  }
  for (const panel of document.querySelectorAll("[data-sistema]")) {
    panel.classList.toggle("activo", panel.dataset.sistema === sistema);
  }
}

async function ultimaVersion() {
  const respuesta = await fetch(`https://api.github.com/repos/${REPO}/releases/latest`, {
    headers: { Accept: "application/vnd.github+json" },
  });
  if (!respuesta.ok) return;
  const version = await respuesta.json();
  const numero = String(version.tag_name || "").replace(/^v/, "");
  if (numero) {
    for (const el of document.querySelectorAll("[data-version]")) el.textContent = `Versión ${numero} · `;
  }
  for (const sistema of SISTEMAS) {
    const zip = (version.assets || []).find((a) => a.name.endsWith(`-${sistema}.zip`));
    if (!zip) continue;
    for (const enlace of document.querySelectorAll(`[data-descarga="${sistema}"]`)) {
      enlace.href = zip.browser_download_url;
    }
    const megas = Math.round(zip.size / (1024 * 1024));
    for (const el of document.querySelectorAll(`[data-tam="${sistema}"]`)) el.textContent = ` · ${megas} MB`;
  }
}

for (const boton of document.querySelectorAll("[data-elegir]")) {
  boton.addEventListener("click", () => elegir(boton.dataset.elegir));
}
elegir(sistemaDelVisitante());
ultimaVersion().catch(() => {});

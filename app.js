const statusUrl = "captures/status.json";
const refreshButton = document.querySelector("#refresh");
const updatedLabel = document.querySelector("#updated");
const healthLabel = document.querySelector("#health");
const installButton = document.querySelector("#install");
const shareButton = document.querySelector("#share");
const shareStatus = document.querySelector("#share-status");
const shareUrl = document.querySelector("#share-url");
let updateInProgress = false;

function showCaptureState(captureId, capture) {
  const image = document.querySelector(`[data-capture="${captureId}"]`);
  const frame = image?.closest(".capture-frame");
  const note = document.querySelector(`[data-note="${captureId}"]`);
  if (!image || !frame || !note) return;

  if (!capture?.file) {
    frame.classList.add("is-empty");
    note.textContent = capture?.error
      ? "No se pudo capturar; configura el selector y vuelve a intentarlo."
      : "La captura aparecerá tras configurar y ejecutar el script.";
    return;
  }

  image.onerror = () => {
    frame.classList.add("is-empty");
    note.textContent = capture.error
      ? capture.captured_at
        ? `Falló la última actualización. Se conserva la captura anterior (${formatDate(capture.captured_at)}).`
        : `Sin captura válida: ${capture.error}`
      : "La imagen aún no está publicada.";
  };
  image.onload = () => frame.classList.remove("is-empty");
  const imageUrl = `${capture.file}?v=${encodeURIComponent(capture.captured_at || "latest")}`;
  image.src = imageUrl;
  const originalLink = image.closest("[data-full-image]");
  if (originalLink) originalLink.href = imageUrl;
  if (capture.error) {
    note.textContent = `Último intento fallido. Se muestra la última captura válida (${formatDate(capture.captured_at)}).`;
  } else {
    note.textContent = "";
  }
}

function formatDate(value) {
  if (!value) return "sin datos";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "fecha desconocida";
  return new Intl.DateTimeFormat("es-ES", {
    dateStyle: "medium",
    timeStyle: "short",
    timeZone: "Europe/Madrid",
  }).format(date);
}

async function updateDashboard() {
  if (updateInProgress) return;
  updateInProgress = true;
  refreshButton.disabled = true;
  healthLabel.textContent = "Actualizando…";
  healthLabel.className = "health";
  try {
    const response = await fetch(`${statusUrl}?t=${Date.now()}`, { cache: "no-store" });
    if (!response.ok) throw new Error(`Estado HTTP ${response.status}`);
    const status = await response.json();
    const captures = status.captures || {};
    if (status.source_urls?.Windguru) {
      document.querySelector("#wind-link").href = status.source_urls.Windguru;
    }
    if (status.source_urls?.["Tabla de mareas"]) {
      document.querySelector("#tides-link").href = status.source_urls["Tabla de mareas"];
    }
    for (const [captureId, capture] of Object.entries(captures)) {
      showCaptureState(captureId, capture);
    }
    const dates = Object.values(captures)
      .map((capture) => capture.captured_at)
      .filter(Boolean)
      .sort();
    updatedLabel.textContent = dates.length
      ? formatDate(dates[dates.length - 1])
      : status.updated_at
        ? `Intento: ${formatDate(status.updated_at)}`
        : "Aún no hay capturas";

    if (status.errors?.length) {
      healthLabel.textContent = `${status.errors.length} recorte(s) con error`;
      healthLabel.classList.add("is-error");
    } else if (dates.length) {
      healthLabel.textContent = "Capturas al día";
    } else {
      healthLabel.textContent = "Pendiente de configurar";
      healthLabel.classList.add("is-stale");
    }
  } catch (error) {
    updatedLabel.textContent = "No se pudo leer el estado";
    healthLabel.textContent = error.message || "Sin conexión";
    healthLabel.classList.add("is-error");
  } finally {
    updateInProgress = false;
    refreshButton.disabled = false;
  }
}

refreshButton.addEventListener("click", updateDashboard);
shareButton.addEventListener("click", async () => {
  shareStatus.textContent = "";
  shareUrl.hidden = true;

  if (typeof navigator.share === "function") {
    try {
      await navigator.share({
        title: "Camposoto hoy",
        text: "Parte diario de viento y mareas.",
        url: window.location.href,
      });
      shareStatus.textContent = "Enlace compartido.";
    } catch (error) {
      if (error.name === "AbortError") {
        shareStatus.textContent = "Compartir cancelado.";
      } else {
        shareUrl.value = window.location.href;
        shareUrl.hidden = false;
        shareUrl.select();
        shareStatus.textContent = `No se pudo abrir el menú para compartir: ${error.message}. Copia el enlace seleccionado.`;
      }
    }
    return;
  }

  try {
    await navigator.clipboard.writeText(window.location.href);
    shareStatus.textContent = "Enlace copiado. Pégalo en el mensaje que quieras enviar.";
  } catch (error) {
    shareUrl.value = window.location.href;
    shareUrl.hidden = false;
    shareUrl.select();
    shareStatus.textContent = `No se pudo copiar automáticamente: ${error.message}. Selecciona y copia este enlace.`;
  }
});
document.addEventListener("visibilitychange", () => {
  if (!document.hidden) updateDashboard();
});
window.setInterval(updateDashboard, 15 * 60 * 1000);
updateDashboard();

if ("serviceWorker" in navigator && location.protocol.startsWith("http")) {
  window.addEventListener("load", () => navigator.serviceWorker.register("./sw.js"));
}

let installPrompt;
window.addEventListener("beforeinstallprompt", (event) => {
  event.preventDefault();
  installPrompt = event;
  installButton.hidden = false;
});
installButton.addEventListener("click", async () => {
  if (!installPrompt) return;
  await installPrompt.prompt();
  installPrompt = null;
  installButton.hidden = true;
});

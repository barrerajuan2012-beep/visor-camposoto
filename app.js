const statusUrl = "captures/status.json";
const refreshButton = document.querySelector("#refresh");
const updatedLabel = document.querySelector("#updated");
const healthLabel = document.querySelector("#health");
const installButton = document.querySelector("#install");
const shareButton = document.querySelector("#share");
const shareStatus = document.querySelector("#share-status");
const shareUrl = document.querySelector("#share-url");
const fishingList = document.querySelector("#fishing-forecast-list");
const fishingStatus = document.querySelector("#fishing-status");
const fishingActivityLevels = {
  ALTA: { label: "Alta", className: "alta" },
  MEDIA: { label: "Media", className: "media" },
  BAJA: { label: "Baja", className: "baja" },
};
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

function showFishingForecast(forecast) {
  fishingList.replaceChildren();
  if (!Array.isArray(forecast?.days) || forecast.days.length === 0) {
    fishingStatus.textContent = forecast?.error
      ? "No se pudo cargar la previsión. Consulta la fuente original."
      : "La previsión aparecerá tras la próxima actualización.";
    return;
  }

  for (const [index, day] of forecast.days.entries()) {
    const item = document.createElement("li");
    const dayLabel = document.createElement("span");
    const weekday = String(day.day || "").toLocaleLowerCase("es-ES");
    const date = [day.date, String(day.month || "").toLocaleLowerCase("es-ES")]
      .filter(Boolean)
      .join(" ");
    dayLabel.className = "fishing-day";
    dayLabel.textContent = index === 0
      ? `Hoy · ${weekday}, ${date}`
      : `${weekday}, ${date}`;

    const level = fishingActivityLevels[String(day.activity || "").toUpperCase()];
    const activity = document.createElement("span");
    activity.className = "fishing-activity";
    activity.textContent = level?.label || "Sin dato";
    if (level) activity.classList.add(`fishing-activity--${level.className}`);

    item.append(dayLabel, activity);
    fishingList.append(item);
  }

  if (forecast.error) {
    fishingStatus.textContent = `No se pudo actualizar; se muestra la última previsión válida (${formatDate(forecast.captured_at)}).`;
  } else {
    fishingStatus.textContent = `Actualizado: ${formatDate(forecast.captured_at)}.`;
  }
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
    if (status.source_urls?.["Actividad de pesca"]) {
      document.querySelector("#fishing-link").href = status.source_urls["Actividad de pesca"];
    }
    for (const [captureId, capture] of Object.entries(captures)) {
      showCaptureState(captureId, capture);
    }
    showFishingForecast(status.fishing_forecast);
    const dates = Object.values(captures)
      .map((capture) => capture.captured_at)
      .filter(Boolean)
      .sort();
    if (status.fishing_forecast?.captured_at) {
      dates.push(status.fishing_forecast.captured_at);
      dates.sort();
    }
    updatedLabel.textContent = dates.length
      ? formatDate(dates[dates.length - 1])
      : status.updated_at
        ? `Intento: ${formatDate(status.updated_at)}`
        : "Aún no hay capturas";

    if (status.errors?.length) {
      healthLabel.textContent = `${status.errors.length} elemento(s) con error`;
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
        text: "Parte diario de viento, mareas y actividad de pesca.",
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

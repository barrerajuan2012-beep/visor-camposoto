#!/usr/bin/env python3
"""Capture configured source-page regions into static PNGs."""

from __future__ import annotations

import argparse
import json
import logging
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parent
CONFIG_PATH = ROOT / "config.json"
OUTPUT_DIR = ROOT / "captures"
STATUS_PATH = OUTPUT_DIR / "status.json"
LOG = logging.getLogger("camposoto_capture")


class ConfigError(ValueError):
    pass


def load_config(path: Path = CONFIG_PATH) -> dict[str, Any]:
    try:
        config = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ConfigError(f"No se pudo leer {path}: {exc}") from exc

    sources = config.get("sources")
    if not isinstance(sources, list) or not sources:
        raise ConfigError("'sources' debe ser una lista no vacía.")

    seen_files: set[str] = set()
    for source in sources:
        if not isinstance(source, dict) or not source.get("name"):
            raise ConfigError("Cada fuente necesita un 'name'.")
        url = source.get("url")
        parsed_url = urlparse(url) if isinstance(url, str) else None
        if not parsed_url or parsed_url.scheme not in {"http", "https"} or not parsed_url.netloc:
            raise ConfigError(f"URL no válida para {source.get('name')!r}.")
        blocks = source.get("captures")
        if not isinstance(blocks, list) or not blocks:
            raise ConfigError(f"La fuente {source['name']!r} no tiene recortes.")
        blocking_texts = source.get("blocking_texts", [])
        if not isinstance(blocking_texts, list) or any(
            not isinstance(text, str) or not text for text in blocking_texts
        ):
            raise ConfigError(f"'blocking_texts' no válido para {source['name']!r}.")
        privacy_controls = source.get("privacy_controls")
        if privacy_controls is not None and (
            not isinstance(privacy_controls, dict)
            or any(
                not isinstance(privacy_controls.get(key), str)
                or not privacy_controls[key]
                for key in ("settings_button", "reject_button")
            )
        ):
            raise ConfigError(f"'privacy_controls' no válido para {source['name']!r}.")
        state_file = Path(
            source.get(
                "storage_state",
                f".capture-state/{source['name'].lower().replace(' ', '-')}.json",
            )
        )
        if state_file.is_absolute() or ".." in state_file.parts:
            raise ConfigError(f"'storage_state' debe ser una ruta local relativa en {source['name']!r}.")
        source["storage_state"] = state_file.as_posix()

        fishing_forecast = source.get("fishing_forecast")
        if fishing_forecast is not None:
            if not isinstance(fishing_forecast, dict):
                raise ConfigError(f"'fishing_forecast' no válido para {source['name']!r}.")
            forecast_url = fishing_forecast.get("url")
            parsed_forecast_url = (
                urlparse(forecast_url) if isinstance(forecast_url, str) else None
            )
            if (
                not parsed_forecast_url
                or parsed_forecast_url.scheme not in {"http", "https"}
                or not parsed_forecast_url.netloc
            ):
                raise ConfigError(f"URL no válida para la previsión de {source['name']!r}.")
            for key in (
                "cards_selector",
                "day_selector",
                "date_selector",
                "month_selector",
                "activity_selector",
            ):
                if not isinstance(fishing_forecast.get(key), str) or not fishing_forecast[key]:
                    raise ConfigError(
                        f"'fishing_forecast.{key}' debe ser texto para {source['name']!r}."
                    )
            if (
                not isinstance(fishing_forecast.get("expected_days"), int)
                or fishing_forecast["expected_days"] <= 0
            ):
                raise ConfigError(
                    f"'fishing_forecast.expected_days' debe ser un entero positivo "
                    f"para {source['name']!r}."
                )

        for block in blocks:
            if not isinstance(block, dict) or not block.get("id") or not block.get("file"):
                raise ConfigError(f"Cada recorte de {source['name']!r} necesita 'id' y 'file'.")
            selector = block.get("selector")
            clip = block.get("clip")
            if not selector and not isinstance(clip, dict):
                raise ConfigError(
                    f"El recorte {block['id']!r} necesita un 'selector' CSS o un 'clip'."
                )
            if selector and not isinstance(selector, str):
                raise ConfigError(f"El selector de {block['id']!r} debe ser texto.")
            if selector and selector.startswith("#REEMPLAZAR_"):
                raise ConfigError(
                    f"Configura el selector real del recorte {block['id']!r} en config.json."
                )
            if block.get("crop_width_selector") and not isinstance(
                block["crop_width_selector"], str
            ):
                raise ConfigError(
                    f"'crop_width_selector' debe ser texto en {block['id']!r}."
                )
            if not isinstance(block.get("crop_bottom", 0), int) or block.get("crop_bottom", 0) < 0:
                raise ConfigError(f"'crop_bottom' debe ser un entero no negativo en {block['id']!r}.")
            if clip:
                try:
                    values = [int(clip[key]) for key in ("x", "y", "width", "height")]
                except (KeyError, TypeError, ValueError) as exc:
                    raise ConfigError(
                        f"El clip de {block['id']!r} necesita x, y, width y height enteros."
                    ) from exc
                if values[0] < 0 or values[1] < 0 or values[2] <= 0 or values[3] <= 0:
                    raise ConfigError(f"El clip de {block['id']!r} tiene dimensiones no válidas.")

            relative_file = Path(block["file"])
            if relative_file.is_absolute() or ".." in relative_file.parts:
                raise ConfigError(f"El archivo de {block['id']!r} debe ser una ruta relativa.")
            if relative_file.suffix.lower() != ".png":
                raise ConfigError(f"El archivo de {block['id']!r} debe terminar en .png.")
            file_key = relative_file.as_posix()
            if file_key in seen_files:
                raise ConfigError(f"El archivo {file_key!r} está asignado más de una vez.")
            seen_files.add(file_key)

    return config


def read_previous_status() -> dict[str, Any]:
    try:
        value = json.loads(STATUS_PATH.read_text(encoding="utf-8"))
        if isinstance(value, dict) and isinstance(value.get("captures"), dict):
            return value
    except (OSError, json.JSONDecodeError):
        pass
    return {"captures": {}}


def write_status(status: dict[str, Any]) -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    temporary_path = STATUS_PATH.with_suffix(".tmp")
    temporary_path.write_text(
        json.dumps(status, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    os.replace(temporary_path, STATUS_PATH)


def output_path(relative_file: str) -> Path:
    path = (OUTPUT_DIR / relative_file).resolve()
    if OUTPUT_DIR.resolve() not in path.parents:
        raise ConfigError(f"Ruta de salida fuera de captures/: {relative_file!r}")
    return path


def state_path(source: dict[str, Any]) -> Path:
    path = (ROOT / source["storage_state"]).resolve()
    if ROOT.resolve() not in path.parents:
        raise ConfigError(f"Ruta de estado fuera del proyecto: {source['storage_state']!r}")
    return path


def privacy_prompt_visible(page: Any, source: dict[str, Any]) -> bool:
    return any(
        page.get_by_text(text, exact=False).first.is_visible()
        for text in source.get("blocking_texts", [])
    )


def check_blocking_ui(page: Any, source: dict[str, Any]) -> None:
    if privacy_prompt_visible(page, source):
        raise RuntimeError(
            f"La página de {source['name']} sigue mostrando el aviso de privacidad "
            "tras intentar guardar la preferencia."
        )


def extract_fishing_forecast(
    page: Any,
    source: dict[str, Any],
    forecast_config: dict[str, Any],
) -> list[dict[str, str]]:
    page.goto(
        forecast_config["url"],
        wait_until=source.get("wait_until", "domcontentloaded"),
        timeout=forecast_config.get("timeout_ms", 45000),
    )
    page.wait_for_timeout(
        forecast_config.get("settle_ms", source.get("settle_ms", 5000))
    )
    check_blocking_ui(page, source)

    selectors = {
        "day": forecast_config["day_selector"],
        "date": forecast_config["date_selector"],
        "month": forecast_config["month_selector"],
        "activity": forecast_config["activity_selector"],
    }
    cards = page.locator(forecast_config["cards_selector"])
    cards.first.wait_for(
        state="visible",
        timeout=forecast_config.get("timeout_ms", 20000),
    )
    entries = cards.evaluate_all(
        """(cards, selectors) => cards.map((card) =>
          Object.fromEntries(Object.entries(selectors).map(([field, selector]) => [
            field,
            card.querySelector(selector)?.textContent?.trim() || "",
          ]))
        )""",
        selectors,
    )
    expected_days = forecast_config["expected_days"]
    if len(entries) != expected_days:
        raise RuntimeError(
            f"Se esperaban {expected_days} días de actividad y se encontraron {len(entries)}."
        )

    result: list[dict[str, str]] = []
    for index, entry in enumerate(entries, start=1):
        day = entry["day"].strip()
        date = entry["date"].strip()
        month = entry["month"].strip().upper()
        activity = entry["activity"].strip().upper()
        if not day or not date or not month:
            raise RuntimeError(f"Faltan datos de fecha en el día {index} de la previsión.")
        if activity not in {"ALTA", "MEDIA", "BAJA"}:
            raise RuntimeError(
                f"Actividad no reconocida en el día {index} de la previsión: {activity!r}."
            )
        result.append({"day": day, "date": date, "month": month, "activity": activity})
    return result


def apply_privacy_choice(page: Any, source: dict[str, Any]) -> None:
    if not privacy_prompt_visible(page, source):
        return
    controls = source.get("privacy_controls")
    if not controls:
        raise RuntimeError(
            f"No hay controles de privacidad configurados para {source['name']}."
        )

    settings_button = page.get_by_role(
        "button", name=controls["settings_button"], exact=True
    )
    if not settings_button.is_visible():
        raise RuntimeError(
            f"No se encontró el botón de preferencias de privacidad de {source['name']}."
        )
    settings_button.click()
    page.wait_for_timeout(500)

    reject_button = page.get_by_role(
        "button", name=controls["reject_button"], exact=True
    )
    if not reject_button.is_visible():
        raise RuntimeError(
            f"No se encontró el botón para rechazar opciones en {source['name']}."
        )
    reject_button.click()
    page.wait_for_timeout(800)
    check_blocking_ui(page, source)


def capture_block(page: Any, block: dict[str, Any]) -> None:
    target = output_path(block["file"])
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_name(f".{target.stem}.tmp.png")
    try:
        selector = block.get("selector")
        if selector:
            locator = page.locator(selector).first
            locator.wait_for(state="visible", timeout=block.get("timeout_ms", 15000))
            locator.scroll_into_view_if_needed(timeout=block.get("timeout_ms", 15000))
            crop_width_selector = block.get("crop_width_selector")
            crop_bottom = block.get("crop_bottom", 0)
            if crop_width_selector or crop_bottom:
                bounds = locator.bounding_box()
                if bounds is None:
                    raise ValueError(f"No se pudo medir el recorte {block['id']}.")
                width = bounds["width"]
                if crop_width_selector:
                    width_bounds = page.locator(crop_width_selector).first.bounding_box()
                    if width_bounds is None:
                        raise ValueError(
                            f"No se encontró el ancho de recorte {crop_width_selector!r}."
                        )
                    width = width_bounds["width"]
                height = bounds["height"] - crop_bottom
                if width <= 0 or height <= 0:
                    raise ValueError(f"El recorte de {block['id']} queda vacío.")
                page.screenshot(
                    path=str(temporary),
                    clip={
                        "x": bounds["x"],
                        "y": bounds["y"],
                        "width": width,
                        "height": height,
                    },
                    animations="disabled",
                    caret="hide",
                    timeout=block.get("timeout_ms", 15000),
                )
            else:
                locator.screenshot(
                    path=str(temporary),
                    animations="disabled",
                    caret="hide",
                    timeout=block.get("timeout_ms", 15000),
                )
        else:
            clip = block["clip"]
            scroll_y = int(block.get("scroll_y", 0))
            page.evaluate("(y) => window.scrollTo(0, y)", scroll_y)
            page.wait_for_timeout(250)
            viewport = page.viewport_size
            if clip["x"] + clip["width"] > viewport["width"]:
                raise ValueError(f"El clip de {block['id']} supera el ancho del viewport.")
            if clip["y"] + clip["height"] > viewport["height"]:
                raise ValueError(f"El clip de {block['id']} supera el alto del viewport.")
            page.screenshot(
                path=str(temporary),
                clip={
                    "x": clip["x"],
                    "y": clip["y"],
                    "width": clip["width"],
                    "height": clip["height"],
                },
                animations="disabled",
                caret="hide",
                timeout=block.get("timeout_ms", 15000),
            )
        os.replace(temporary, target)
    finally:
        temporary.unlink(missing_ok=True)


def capture_all(config: dict[str, Any]) -> int:
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as exc:
        raise RuntimeError(
            "Falta Playwright. Instala dependencias con "
            "'python -m pip install -r requirements.txt' y "
            "'python -m playwright install chromium'."
        ) from exc

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    status = read_previous_status()
    status["updated_at"] = datetime.now(timezone.utc).isoformat()
    status["source_urls"] = {
        source["name"]: os.environ.get(source.get("url_env", ""), source["url"])
        for source in config["sources"]
    }
    for source in config["sources"]:
        if source.get("fishing_forecast"):
            status["source_urls"]["Actividad de pesca"] = source["fishing_forecast"]["url"]
    errors: list[dict[str, str]] = []
    successes = 0

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        try:
            for source in config["sources"]:
                url = status["source_urls"][source["name"]]
                viewport = source.get("viewport", {"width": 1440, "height": 1100})
                context_options = {
                    "viewport": viewport,
                    "locale": source.get("locale", "es-ES"),
                    "timezone_id": source.get("timezone", "Europe/Madrid"),
                    "device_scale_factor": source.get("device_scale_factor", 1),
                }
                saved_state = state_path(source)
                if saved_state.is_file():
                    context_options["storage_state"] = str(saved_state)
                context = browser.new_context(
                    **context_options,
                )
                page = context.new_page()
                try:
                    navigation_error: Optional[Exception] = None
                    for attempt in range(1, source.get("retries", 2) + 1):
                        try:
                            page.goto(
                                url,
                                wait_until=source.get("wait_until", "domcontentloaded"),
                                timeout=source.get("navigation_timeout_ms", 45000),
                            )
                            page.wait_for_timeout(source.get("settle_ms", 5000))
                            navigation_error = None
                            break
                        except Exception as exc:
                            navigation_error = exc
                            if attempt < source.get("retries", 2):
                                time.sleep(2 * attempt)
                    if navigation_error is not None:
                        raise navigation_error
                    check_blocking_ui(page, source)

                    for block in source["captures"]:
                        capture_id = block["id"]
                        previous = status["captures"].get(capture_id, {})
                        last_error: Optional[Exception] = None
                        for attempt in range(1, block.get("retries", 2) + 1):
                            try:
                                capture_block(page, block)
                                status["captures"][capture_id] = {
                                    "file": f"captures/{block['file']}",
                                    "captured_at": datetime.now(timezone.utc).isoformat(),
                                    "source_url": url,
                                    "error": None,
                                }
                                successes += 1
                                last_error = None
                                break
                            except Exception as exc:
                                last_error = exc
                                if attempt < block.get("retries", 2):
                                    page.wait_for_timeout(1000 * attempt)
                        if last_error is not None:
                            message = f"{source['name']} / {capture_id}: {last_error}"
                            LOG.error(message)
                            errors.append({"id": capture_id, "message": message})
                            status["captures"][capture_id] = {
                                **previous,
                                "file": f"captures/{block['file']}",
                                "error": str(last_error),
                            }
                    fishing_forecast = source.get("fishing_forecast")
                    if fishing_forecast:
                        previous_forecast = status.get("fishing_forecast", {})
                        try:
                            days = extract_fishing_forecast(
                                page,
                                source,
                                fishing_forecast,
                            )
                            status["fishing_forecast"] = {
                                "days": days,
                                "captured_at": datetime.now(timezone.utc).isoformat(),
                                "source_url": fishing_forecast["url"],
                                "error": None,
                            }
                        except Exception as exc:
                            message = f"{source['name']} / fishing_forecast: {exc}"
                            LOG.error(message)
                            errors.append(
                                {"id": "fishing_forecast", "message": message}
                            )
                            status["fishing_forecast"] = {
                                **previous_forecast,
                                "error": str(exc),
                            }
                except Exception as exc:
                    message = f"{source['name']}: no se pudo cargar {url}: {exc}"
                    LOG.error(message)
                    errors.append({"id": source["name"], "message": message})
                    if source.get("fishing_forecast"):
                        status["fishing_forecast"] = {
                            **status.get("fishing_forecast", {}),
                            "error": str(exc),
                        }
                    for block in source["captures"]:
                        previous = status["captures"].get(block["id"], {})
                        status["captures"][block["id"]] = {
                            **previous,
                            "file": f"captures/{block['file']}",
                            "error": str(exc),
                        }
                finally:
                    context.close()
        finally:
            browser.close()

    status["updated_at"] = datetime.now(timezone.utc).isoformat()
    status["errors"] = errors
    status["ok"] = not errors
    write_status(status)
    LOG.info("Capturas nuevas: %d; errores: %d.", successes, len(errors))
    return 0 if not errors else 1


def setup_consent(config: dict[str, Any]) -> int:
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as exc:
        raise RuntimeError(
            "Falta Playwright. Instala dependencias con "
            "'python -m pip install -r requirements.txt' y "
            "'python -m playwright install chromium'."
        ) from exc

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        try:
            for source in config["sources"]:
                viewport = source.get("viewport", {"width": 1440, "height": 1100})
                context = browser.new_context(
                    viewport=viewport,
                    locale=source.get("locale", "es-ES"),
                    timezone_id=source.get("timezone", "Europe/Madrid"),
                )
                page = context.new_page()
                try:
                    url = os.environ.get(source.get("url_env", ""), source["url"])
                    page.goto(
                        url,
                        wait_until=source.get("wait_until", "domcontentloaded"),
                        timeout=source.get("navigation_timeout_ms", 45000),
                    )
                    page.wait_for_timeout(source.get("settle_ms", 5000))
                    apply_privacy_choice(page, source)
                    check_blocking_ui(page, source)
                    destination = state_path(source)
                    destination.parent.mkdir(parents=True, exist_ok=True)
                    context.storage_state(path=str(destination))
                    LOG.info("Preferencia de sesión guardada localmente para %s.", source["name"])
                finally:
                    context.close()
        finally:
            browser.close()
    return 0


def main() -> int:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    try:
        parser = argparse.ArgumentParser(description=__doc__)
        parser.add_argument(
            "--setup-consent",
            action="store_true",
            help="rechaza opciones no necesarias y guarda esa preferencia local",
        )
        args = parser.parse_args()
        config = load_config()
        if args.setup_consent:
            return setup_consent(config)
        return capture_all(config)
    except (ConfigError, RuntimeError) as exc:
        LOG.error("%s", exc)
        return 2


if __name__ == "__main__":
    sys.exit(main())

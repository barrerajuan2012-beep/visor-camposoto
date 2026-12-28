import json
import tempfile
import unittest
from pathlib import Path

from unittest.mock import MagicMock

from capture import (
    ConfigError,
    apply_privacy_choice,
    check_blocking_ui,
    extract_fishing_forecast,
    load_config,
)


class CaptureConfigTests(unittest.TestCase):
    def write_config(self, value):
        temporary_dir = tempfile.TemporaryDirectory()
        self.addCleanup(temporary_dir.cleanup)
        path = Path(temporary_dir.name) / "config.json"
        path.write_text(json.dumps(value), encoding="utf-8")
        return path

    def test_accepts_selector_and_coordinate_capture_targets(self):
        path = self.write_config(
            {
                "sources": [
                    {
                        "name": "Test",
                        "url": "https://example.com",
                        "captures": [
                            {"id": "selector", "file": "selector.png", "selector": "#chart"},
                            {
                                "id": "clip",
                                "file": "clip.png",
                                "clip": {"x": 0, "y": 0, "width": 200, "height": 100},
                            },
                        ],
                    }
                ]
            }
        )
        self.assertEqual(len(load_config(path)["sources"][0]["captures"]), 2)

    def test_rejects_capture_without_target(self):
        path = self.write_config(
            {
                "sources": [
                    {
                        "name": "Test",
                        "url": "https://example.com",
                        "captures": [{"id": "missing", "file": "missing.png"}],
                    }
                ]
            }
        )
        with self.assertRaisesRegex(ConfigError, "selector' CSS o un 'clip'"):
            load_config(path)

    def test_rejects_output_path_outside_capture_directory(self):
        path = self.write_config(
            {
                "sources": [
                    {
                        "name": "Test",
                        "url": "https://example.com",
                        "captures": [{"id": "escape", "file": "../escape.png", "selector": "#x"}],
                    }
                ]
            }
        )
        with self.assertRaisesRegex(ConfigError, "ruta relativa"):
            load_config(path)

    def test_rejects_incomplete_fishing_forecast_config(self):
        path = self.write_config(
            {
                "sources": [
                    {
                        "name": "Test",
                        "url": "https://example.com",
                        "captures": [
                            {"id": "test", "file": "test.png", "selector": "#chart"}
                        ],
                        "fishing_forecast": {
                            "url": "https://example.com/fishing",
                            "cards_selector": ".card",
                            "day_selector": ".day",
                            "date_selector": ".date",
                            "month_selector": ".month",
                            "expected_days": 7,
                        },
                    }
                ]
            }
        )
        with self.assertRaisesRegex(ConfigError, "activity_selector"):
            load_config(path)

    def test_privacy_prompt_stops_capture_until_user_choice(self):
        page = MagicMock()
        page.get_by_text.return_value.first.is_visible.return_value = True
        with self.assertRaisesRegex(RuntimeError, "aviso de privacidad"):
            check_blocking_ui(
                page,
                {"name": "Fuente", "blocking_texts": ["Privacidad"]},
            )

    def test_setup_rejects_optional_choices_and_verifies_prompt_closes(self):
        page = MagicMock()
        page.get_by_text.return_value.first.is_visible.side_effect = [True, False]
        settings_button = MagicMock()
        settings_button.is_visible.return_value = True
        reject_button = MagicMock()
        reject_button.is_visible.return_value = True
        page.get_by_role.side_effect = [settings_button, reject_button]

        apply_privacy_choice(
            page,
            {
                "name": "Fuente",
                "blocking_texts": ["Privacidad"],
                "privacy_controls": {
                    "settings_button": "Preferencias",
                    "reject_button": "Rechazar todo",
                },
            },
        )

        settings_button.click.assert_called_once_with()
        reject_button.click.assert_called_once_with()
        self.assertEqual(
            [args.args[0] for args in page.wait_for_timeout.call_args_list],
            [500, 800],
        )


class FishingForecastTests(unittest.TestCase):
    def setUp(self):
        self.page = MagicMock()
        self.source = {
            "name": "Tabla de mareas",
            "url": "https://example.com/tides",
            "blocking_texts": [],
            "settle_ms": 0,
        }
        self.config = {
            "url": "https://example.com/fishing",
            "cards_selector": ".card",
            "day_selector": ".day",
            "date_selector": ".date",
            "month_selector": ".month",
            "activity_selector": ".activity",
            "expected_days": 2,
            "settle_ms": 0,
        }
        self.page.locator.return_value.evaluate_all.return_value = [
            {"day": "Lunes", "date": "28", "month": "DIC", "activity": "media"},
            {"day": "Martes", "date": "29", "month": "DIC", "activity": "ALTA"},
        ]

    def test_extracts_day_date_and_activity(self):
        forecast = extract_fishing_forecast(self.page, self.source, self.config)

        self.assertEqual(
            forecast,
            [
                {"day": "Lunes", "date": "28", "month": "DIC", "activity": "MEDIA"},
                {"day": "Martes", "date": "29", "month": "DIC", "activity": "ALTA"},
            ],
        )

    def test_rejects_unexpected_number_of_forecast_days(self):
        self.page.locator.return_value.evaluate_all.return_value.pop()

        with self.assertRaisesRegex(RuntimeError, "Se esperaban 2 días"):
            extract_fishing_forecast(self.page, self.source, self.config)

    def test_rejects_unknown_activity_level(self):
        self.page.locator.return_value.evaluate_all.return_value[0]["activity"] = "EXTREMA"

        with self.assertRaisesRegex(RuntimeError, "Actividad no reconocida"):
            extract_fishing_forecast(self.page, self.source, self.config)


if __name__ == "__main__":
    unittest.main()

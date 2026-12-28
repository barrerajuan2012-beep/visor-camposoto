import json
import tempfile
import unittest
from pathlib import Path

from unittest.mock import MagicMock

from capture import (
    ConfigError,
    apply_privacy_choice,
    check_blocking_ui,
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


if __name__ == "__main__":
    unittest.main()

"""User preferences (settings.json). No gi."""
import json
import os

from .constants import COLOR_SCHEME_KEYS, DEFAULT_ASSISTANT_ID, IDENTITY_KEYS


class Settings:
    def __init__(self, path):
        self.path = path
        self.values = self.load()

    def load(self):
        s = {"default_assistant": DEFAULT_ASSISTANT_ID, "offline_cache": True,
             "color_scheme": "system", "identity": "safari", "custom_ua": "",
             "isolate_apps": False}
        try:
            with open(self.path) as f:
                data = json.load(f)
            if isinstance(data, dict):
                if isinstance(data.get("default_assistant"), str):
                    s["default_assistant"] = data["default_assistant"]
                if data.get("color_scheme") in COLOR_SCHEME_KEYS:
                    s["color_scheme"] = data["color_scheme"]
                if isinstance(data.get("offline_cache"), bool):
                    s["offline_cache"] = data["offline_cache"]
                if data.get("identity") in IDENTITY_KEYS:
                    s["identity"] = data["identity"]
                if isinstance(data.get("custom_ua"), str):
                    s["custom_ua"] = data["custom_ua"]
                if isinstance(data.get("isolate_apps"), bool):
                    s["isolate_apps"] = data["isolate_apps"]
        except (OSError, ValueError):
            pass
        return s

    def set(self, key, value):
        self.values[key] = value
        self.save()

    def save(self):
        try:
            os.makedirs(os.path.dirname(self.path), exist_ok=True)
            with open(self.path, "w") as f:
                json.dump(self.values, f, indent=2)
        except OSError:
            pass

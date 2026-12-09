"""Sidebar apps (providers.json)."""
import json
import os

from .constants import DEFAULT_PROVIDERS, ID_RE
from .util import slugify


class ProviderStore:
    def __init__(self, path):
        self.config_path = path
        self.providers = self.load_providers()

    # ---- providers ----
    def make_id(self, name, taken):
        base, i, cand = slugify(name), 2, slugify(name)
        while cand in taken:
            cand, i = f"{base}-{i}", i + 1
        return cand

    def load_providers(self):
        try:
            with open(self.config_path) as f:
                data = json.load(f)
        except (OSError, ValueError):
            return [dict(p) for p in DEFAULT_PROVIDERS]
        if not isinstance(data, list):
            return [dict(p) for p in DEFAULT_PROVIDERS]
        out, taken, migrated = [], set(), False
        for p in data:
            if not (isinstance(p, dict) and "name" in p and "url" in p):
                continue
            p = dict(p)
            pid = p.get("id")
            if not (isinstance(pid, str) and ID_RE.match(pid)) or pid in taken:
                preset = next((d for d in DEFAULT_PROVIDERS
                               if d["url"].rstrip("/") == str(p["url"]).rstrip("/")
                               and d["id"] not in taken), None)
                p["id"] = preset["id"] if preset else self.make_id(str(p["name"]), taken)
                migrated = True
            taken.add(p["id"])
            out.append(p)
        if migrated:
            self.providers = out
            self.save_providers()
        return out

    def save_providers(self):
        try:
            os.makedirs(os.path.dirname(self.config_path), exist_ok=True)
            with open(self.config_path, "w") as f:
                json.dump(self.providers, f, indent=2)
        except OSError:
            pass

    def provider_by_id(self, pid):
        return next((p for p in self.providers if p["id"] == pid), None)

    def default_provider(self, assistant_id):
        return (self.provider_by_id(assistant_id)
                or (self.providers[0] if self.providers else None))

    def add(self, name, url):
        p = {"id": self.make_id(name, {q["id"] for q in self.providers}),
             "name": name, "url": url}
        self.providers.append(p)
        return p

    def remove(self, p):
        """Drop p from the list; False if it was not there. The caller saves."""
        if p in self.providers:
            self.providers.remove(p)
            return True
        return False

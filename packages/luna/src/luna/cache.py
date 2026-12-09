"""Offline conversation cache and its HTML rendering. No gi."""
import hashlib
import html
import json
import os
import time

from .constants import CACHE_MAX_AGE_S, CACHE_MAX_PER_PROVIDER, CACHE_MAX_TEXT
from .fsutil import atomic_write_json
from .util import fmt_time

OFFLINE_CSS = (
    "body{font:16px/1.55 system-ui,sans-serif;margin:0;padding:24px}"
    "main{max-width:760px;margin:0 auto}h1{font-size:1.3em;margin:0 0 4px}"
    ".meta{opacity:.65;font-size:.85em;margin:0 0 20px}"
    ".text{white-space:pre-wrap;overflow-wrap:anywhere}")

def render_offline_html(entry):
    title = html.escape(entry.get("title") or entry.get("url", ""))
    return ('<!doctype html><html><head><meta charset="utf-8">'
            '<meta name="color-scheme" content="light dark">'
            f"<title>{title}</title><style>{OFFLINE_CSS}</style></head><body><main>"
            f"<h1>{title}</h1><p class=\"meta\">Offline copy saved {fmt_time(entry['saved_at'])}</p>"
            f"<div class=\"text\">{html.escape(entry['text'])}</div></main></body></html>")

# ---------------------------------------------------------------- cache
class ConversationCache:
    """Best-effort on-device copies of conversations (text), keyed by page URL.

    Rules: written only from live pages; read only when a live load fails.
    Updated whenever a live page's content changes; invalidated when the live
    page is gone (404/410), the app is removed, data is cleared, entries age out,
    or a provider exceeds its entry limit.
    """

    def __init__(self, root):
        self.root = root
        self.index_path = os.path.join(root, "index.json")
        try:
            os.makedirs(root, mode=0o700, exist_ok=True)
        except OSError:
            pass
        self.index = self._load_index()
        self.prune()

    @staticmethod
    def key(url):
        return hashlib.sha256(url.split("#", 1)[0].encode()).hexdigest()[:32]

    def _path(self, k):
        return os.path.join(self.root, k + ".json")

    def _meta(self, e):
        return {k: e[k] for k in ("url", "provider", "title", "saved_at", "digest")}

    def _load_index(self):
        try:
            with open(self.index_path) as f:
                idx = json.load(f)
            if isinstance(idx, dict):
                return idx
        except (OSError, ValueError):
            pass
        idx = {}  # missing/corrupt index: rebuild from entry files
        try:
            names = os.listdir(self.root)
        except OSError:
            return idx
        for n in names:
            if n.endswith(".json") and n != "index.json":
                try:
                    with open(os.path.join(self.root, n)) as f:
                        idx[n[:-5]] = self._meta(json.load(f))
                except (OSError, ValueError, KeyError):
                    pass
        return idx

    def _save_index(self):
        try:
            atomic_write_json(self.index_path, self.index, mode=0o600)
        except OSError:
            pass

    def _drop(self, k):
        self.index.pop(k, None)
        try:
            os.remove(self._path(k))
        except OSError:
            pass

    def put(self, url, provider_id, title, text):
        text = (text or "").strip()[:CACHE_MAX_TEXT]
        if not text:
            return False
        k = self.key(url)
        digest = hashlib.sha1(f"{title}\n{text}".encode()).hexdigest()
        if self.index.get(k, {}).get("digest") == digest:
            return False  # unchanged
        entry = {"url": url, "provider": provider_id, "title": title or "",
                 "text": text, "saved_at": time.time(), "digest": digest}
        try:
            atomic_write_json(self._path(k), entry, mode=0o600)
        except OSError:
            return False
        self.index[k] = self._meta(entry)
        self._enforce_limit(provider_id)
        self._save_index()
        return True

    def get(self, url):
        k = self.key(url)
        if k not in self.index:
            return None
        try:
            with open(self._path(k)) as f:
                entry = json.load(f)
            entry["text"], entry["saved_at"]
            return entry
        except (OSError, ValueError, KeyError):
            self._drop(k)  # file gone or corrupt: invalidate
            self._save_index()
            return None

    def latest_for(self, provider_id):
        metas = [m for m in self.index.values() if m.get("provider") == provider_id]
        for m in sorted(metas, key=lambda m: m["saved_at"], reverse=True):
            entry = self.get(m["url"])
            if entry:
                return entry
        return None

    def entries(self):
        return sorted(self.index.values(), key=lambda m: m["saved_at"], reverse=True)

    def invalidate(self, url):
        k = self.key(url)
        if k in self.index:
            self._drop(k)
            self._save_index()

    def invalidate_provider(self, provider_id):
        for k in [k for k, m in self.index.items() if m.get("provider") == provider_id]:
            self._drop(k)
        self._save_index()

    def clear(self):
        for k in list(self.index):
            self._drop(k)
        self._save_index()

    def _enforce_limit(self, provider_id):
        mine = sorted((k for k, m in self.index.items() if m.get("provider") == provider_id),
                      key=lambda k: self.index[k]["saved_at"])
        for k in mine[:max(0, len(mine) - CACHE_MAX_PER_PROVIDER)]:
            self._drop(k)

    def prune(self):
        now = time.time()
        for k, m in list(self.index.items()):
            if now - m.get("saved_at", 0) > CACHE_MAX_AGE_S or not os.path.exists(self._path(k)):
                self._drop(k)
        self._save_index()

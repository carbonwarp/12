"""Branding, names, UA strings, presets, timings, regexes. No gi."""
import os
import re

# ---------------------------------------------------------------- branding
APP_ID = "com.carbonwarp.luna"
APP_NAME = "Luna"                      # primary display name
APP_FULL_NAME = "Carbonwarp Luna"
APP_ICON = "com.carbonwarp.luna"
VERSION = "2.0.0"

# ---------------------------------------------------------------- paths
APP_DIR = "carbonwarp-luna"
LEGACY_APP_DIR = "luna"

DEFAULT_ASSISTANT_ID = "duckai"

# ---------------------------------------------------------------- browser identity
# Many AI sites sniff the User-Agent and show "unsupported browser" for engines
# they don't recognise. These are editable; bump the version tokens now and then.
# NOTE: setting any UA turns off WebKitGTK's built-in per-site UA quirks, so
# "WebKit default" stays available as an escape hatch in Preferences.
SAFARI_UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 "
             "(KHTML, like Gecko) Version/26.0 Safari/605.1.15")
CHROME_UA = ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
             "(KHTML, like Gecko) Chrome/140.0.0.0 Safari/537.36")
IDENTITY_KEYS = ["safari", "auto", "chrome", "custom"]
IDENTITY_LABELS = ["Safari (recommended)", "WebKit default", "Chrome", "Custom"]

# ---------------------------------------------------------------- media permissions
MEDIA_KINDS = ("microphone", "camera")
MEDIA_LABELS = {"microphone": "microphone", "camera": "camera"}

# Optional override: a hand-made <PRESET_ICON_DIR>/<id>.svg wins over the favicon.
# Nothing needs to be shipped here; icons are normally fetched from the sites.
PRESET_ICON_DIR = os.environ.get("CARBONWARP_LUNA_ICON_DIR") or os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "icons", "apps")

# ---------------------------------------------------------------- preset apps
DEFAULT_PROVIDERS = [
    {"id": "duckai", "name": "DuckDuckGo AI", "url": "https://duck.ai"},
    {"id": "claude", "name": "Claude", "url": "https://claude.ai"},
    {"id": "chatgpt", "name": "ChatGPT", "url": "https://chatgpt.com"},
    {"id": "gemini", "name": "Gemini", "url": "https://gemini.google.com"},
    {"id": "perplexity", "name": "Perplexity", "url": "https://www.perplexity.ai"},
    {"id": "mistral", "name": "Mistral", "url": "https://chat.mistral.ai"},
    {"id": "grok", "name": "Grok", "url": "https://grok.com"},
]
ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")  # also keeps ids path-safe

# keys of app.COLOR_SCHEMES (a dict so that membership tests behave the same)
COLOR_SCHEME_KEYS = dict.fromkeys(("system", "light", "dark"))
ICON_PREFETCH_TIMEOUT_S = 25

# ---------------------------------------------------------------- shortcuts
# The Copilot key is reported by Linux as Shift + Super(Meta) + F23.
SUMMON_ACCELS = ["<Shift><Super>F23", "<Control><Alt>l"]

# ---------------------------------------------------------------- onboarding
# Add, reorder or reword slides here; the dialog builds itself from this list.
ONBOARDING_SLIDES = [
    {
        "icon": "weather-clear-night-symbolic",
        "title": "Meet Luna",
        "body": (
            "Luna brings the AI assistants and tools you already use into one native window"
        ),
    },
    {
        "icon": "",
        "title": "All, together, yet in control",
        "body": (
            "Switch between assistants in the sidebar and keep conversations "
            "Carbonwarp isn't affiliated with any AI/LLM providers.\n"

       ),
    },
    {
        "kind": "permissions",
        "icon": "",
        "title": "Private and Secure yet Versatile by default",
        "body": (
            "Apps use separate profiles unless you opt in to sharing.\n "
            "Permissions are asked first, not assumed. \n"
            "You are in control of everything ! "
       ),
    },
    {
        "icon": "",
        "title": "More than AI chat",
        "body": (
            "Bring web-based tools and services into Luna, too. Enjoy a "
            "convenient and reliable desktop experience. "
            "Let’s get started!"
        ),
    },
]

# ---------------------------------------------------------------- offline cache
SNAPSHOT_DELAY_S = 4        # settle time after a page event before saving a copy
SNAPSHOT_INTERVAL_S = 20    # re-check the visible tab (catches streamed replies)
CACHE_MAX_PER_PROVIDER = 50
CACHE_MAX_AGE_S = 30 * 24 * 3600
CACHE_MAX_TEXT = 400_000
LOGIN_RE = re.compile(r"/(log-?in|sign-?(in|up)|auth|oauth|accounts?|sso|consent)(/|\?|$)", re.IGNORECASE)
SNAPSHOT_JS = ("JSON.stringify({title: document.title || '', "
               "text: document.body ? document.body.innerText : ''})")
OFFLINE_URI = "about:blank"

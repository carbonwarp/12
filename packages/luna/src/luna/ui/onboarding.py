"""First-run dialog."""
from gi.repository import Adw, Gtk

from .. import _gi  # noqa: F401
from ..constants import APP_NAME, ONBOARDING_SLIDES
from ..fsutil import mark_onboarding_done


# ---------------------------------------------------------------- onboarding UI
class Onboarding(Adw.Dialog):
    """Three individual onboarding cards, each with its own Continue button."""

    def __init__(self, perms):
        super().__init__(title=f"Welcome to {APP_NAME}", content_width=600, content_height=600,
                         can_close=False)
        self.perms = perms
        self.carousel = Adw.Carousel(hexpand=True, vexpand=True, interactive=True)
        self.slides = []

        for index, spec in enumerate(ONBOARDING_SLIDES):
            card = self.build_slide(spec, index)
            self.slides.append(card)
            self.carousel.append(card)

        self.carousel.connect("page-changed", lambda *_: self.update_skip())

        self.skip = Gtk.Button(label="Skip", css_classes=["flat"])
        self.skip.connect("clicked", lambda *_: self.finish())

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12,
                      margin_top=12, margin_bottom=24, margin_start=24, margin_end=24)
        box.append(self.carousel)
        box.append(Adw.CarouselIndicatorDots(carousel=self.carousel))

        header = Adw.HeaderBar(show_title=False)
        header.pack_end(self.skip)
        tv = Adw.ToolbarView()
        tv.add_top_bar(header)
        tv.set_content(box)
        self.set_child(tv)
        self.update_skip()

    def build_slide(self, spec, index):
        card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12,
                       margin_top=12, margin_bottom=12,
                       margin_start=12, margin_end=12,
                       css_classes=["card"], hexpand=True, vexpand=True)

        page = Adw.StatusPage(icon_name=spec["icon"], title=spec["title"],
                              description=spec["body"], vexpand=True)
        card.append(page)

        if spec.get("kind") == "permissions":
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8, halign=Gtk.Align.CENTER,
                          margin_top=16, margin_bottom=24)
            for label, mode, css in (("Allow for all apps", "allow_all", "suggested-action"),
                                     ("Ask for each app", "ask", None)):
                b = Gtk.Button(label=label, halign=Gtk.Align.FILL, width_request=220,
                               css_classes=["pill"] + ([css] if css else []))
                b.connect("clicked", self.on_permission_choice, index, mode)
                box.append(b)
            card.append(box)
            return card

        button = Gtk.Button(label="Continue", halign=Gtk.Align.CENTER,
                                width_request=180,
                                margin_top=16,
                                margin_bottom=24,
                                css_classes=["suggested-action", "pill"])
        button.connect("clicked", self.on_continue, index)
        card.append(button)
        return card

    def index(self):
        return int(round(self.carousel.get_position()))

    def update_skip(self):
        # The final card has Continue as its only exit action.
        self.skip.set_visible(self.index() < len(self.slides) - 1)

    def finish(self):
        # Persist the mode BEFORE the firstrun marker exists, otherwise a new user who
        # skipped the slide would later look like an upgrading user and get "allow all".
        self.perms.save()
        mark_onboarding_done()
        self.force_close()

    def on_permission_choice(self, _button, index, mode):
        self.perms.set_mode(mode)
        self.on_continue(None, index)

    def on_continue(self, _button, index):
        if index >= len(self.slides) - 1:
            self.finish()
        else:
            self.carousel.scroll_to(self.slides[index + 1], True)

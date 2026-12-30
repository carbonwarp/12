import Clutter from 'gi://Clutter';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';

const ALIGN = {
    left: Clutter.ActorAlign.START,
    center: Clutter.ActorAlign.CENTER,
    right: Clutter.ActorAlign.END,
};

export class Notifications {
    constructor(settings) {
        this._settings = settings;
        this._tray = Main.messageTray;
        // The banner's container; the shell slides it by animating its y
        this._bin = this._tray._bannerBin;
        this._originalAlignment = this._tray.bannerAlignment;

        settings.connectObject('changed::notification-position', () => this._apply(), this);
        this._tray.connectObject('notify::height', () => this._place(), this);
        this._bin.connectObject(
            'notify::y', () => this._place(),
            'notify::height', () => this._place(), this);
        this._apply();
    }

    _apply() {
        const [edge, side] = this._settings.get_string('notification-position').split('-');
        this._bottom = edge === 'bottom';
        this._tray.bannerAlignment = ALIGN[side];
        this._place();
    }

    // At the bottom, mirror the shell's slide so the banner comes up from below
    _place() {
        this._bin.translation_y = this._bottom
            ? this._tray.height - this._bin.height - 2 * this._bin.y
            : 0;
    }

    destroy() {
        for (const source of [this._settings, this._tray, this._bin])
            source.disconnectObject(this);
        this._bin.translation_y = 0;
        this._tray.bannerAlignment = this._originalAlignment;
    }
}

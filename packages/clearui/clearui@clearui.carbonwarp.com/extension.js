import {Extension} from 'resource:///org/gnome/shell/extensions/extension.js';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import {TopBar} from './topbar.js';
import {Notifications} from './notifications.js';
import {GdmBackground} from './gdmBackground.js';

export default class ClearUI extends Extension {
    enable() {
        // Draw the blurred wallpaper on the login screen only
        if (Main.sessionMode.currentMode === 'gdm') {
            this._gdmBg = new GdmBackground();
            this._gdmBg.enable();
        }

        // getSettings() finds the schema next to the extension (per-user or
        // system-wide install) or in the system schema directory
        const settings = this.getSettings();
        this._topBar = new TopBar(settings);
        this._notifications = new Notifications(settings);
    }

    disable() {
        this._notifications?.destroy();
        this._topBar?.destroy();
        this._gdmBg?.disable();
        this._gdmBg = this._notifications = this._topBar = null;
    }
}

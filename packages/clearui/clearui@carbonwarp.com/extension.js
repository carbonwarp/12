import {Extension} from 'resource:///org/gnome/shell/extensions/extension.js';
import {TopBar} from './topbar.js';

export default class ClearUI extends Extension {
    enable() {
        // getSettings() finds the schema next to the extension (per-user or
        // system-wide install) or in the system schema directory
        const settings = this.getSettings();
        this._topBar = new TopBar(settings);
    }

    disable() {
        this._topBar?.destroy();
        this._topBar = null;
    }
}

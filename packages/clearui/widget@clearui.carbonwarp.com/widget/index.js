import Gio from 'gi://Gio';
import {DesktopView} from './view.js';
import {closeLocationDialog} from './location.js';
import {WidgetQuickSettings} from './quickSettings.js';

const SCHEMA = 'org.gnome.shell.extensions.desktop-widget';

export class DesktopWidget {
    constructor(extensionPath) {
        const source = Gio.SettingsSchemaSource.new_from_directory(
            `${extensionPath}/schemas`, Gio.SettingsSchemaSource.get_default(), false);
        this._settings = new Gio.Settings({settings_schema: source.lookup(SCHEMA, true)});
        this._menu = new WidgetQuickSettings(this._settings);
        this._settings.connectObject('changed::enabled', () => this._sync(), this);
        this._sync();
    }

    _sync() {
        if (this._settings.get_boolean('enabled')) {
            this._view ??= new DesktopView(this._settings);
        } else {
            this._view?.destroy();
            this._view = null;
        }
    }

    destroy() {
        closeLocationDialog();
        this._settings.disconnectObject(this);
        this._view?.destroy();
        this._menu.destroy();
        this._view = this._menu = this._settings = null;
    }
}

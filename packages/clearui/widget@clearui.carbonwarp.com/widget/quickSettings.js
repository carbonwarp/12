import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import GObject from 'gi://GObject';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import * as PopupMenu from 'resource:///org/gnome/shell/ui/popupMenu.js';
import {askLocation} from './location.js';
import {QuickMenuToggle, SystemIndicator} from 'resource:///org/gnome/shell/ui/quickSettings.js';

const Toggle = GObject.registerClass(
class DesktopWidgetToggle extends QuickMenuToggle {
    _init(settings) {
        const icon = 'x-office-calendar-symbolic';
        super._init({title: 'Widgets', iconName: icon, toggleMode: true});
        this.menu.setHeader(icon, 'Desktop Widgets');
        settings.bind('enabled', this, 'checked', Gio.SettingsBindFlags.DEFAULT);

        for (const [key, text] of [['show-weather', 'Weather'], ['show-clock', 'Clock'], ['show-calendar', 'Calendar']]) {
            const item = new PopupMenu.PopupSwitchMenuItem(text, settings.get_boolean(key));
            item.connect('toggled', (_i, state) => settings.set_boolean(key, state));
            settings.connectObject(`changed::${key}`,
                () => item.setToggleState(settings.get_boolean(key)), item);
            this.menu.addMenuItem(item);
        }
        this.menu.addAction('Set location…', () => askLocation(settings));
        this.menu.addAction('Reset position',
            () => {
            for (const name of ['weather', 'clock', 'calendar'])
                settings.reset(`${name}-position`);
        });
    }
});

export class WidgetQuickSettings {
    constructor(settings) {
        this._settings = settings;
        this._indicator = new SystemIndicator();
        this._toggle = new Toggle(settings);
        this._indicator.quickSettingsItems.push(this._toggle);
        Main.panel.statusArea.quickSettings.addExternalIndicator(this._indicator);
    }

    destroy() {
        Gio.Settings.unbind(this._toggle, 'checked');
        this._toggle.destroy();
        this._indicator.destroy();
    }
}

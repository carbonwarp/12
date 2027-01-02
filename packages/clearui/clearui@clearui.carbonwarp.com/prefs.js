import Adw from 'gi://Adw';
import Gio from 'gi://Gio';
import Gtk from 'gi://Gtk';
import {ExtensionPreferences} from 'resource:///org/gnome/Shell/Extensions/js/extensions/prefs.js';

export default class Prefs extends ExtensionPreferences {
    fillPreferencesWindow(window) {
        const settings = this.getSettings();
        const ids = [];
        // Follow changes made elsewhere (dconf) until the window goes away
        const watch = (keys, callback) => {
            keys.forEach(k => ids.push(settings.connect(`changed::${k}`, callback)));
            callback();
        };
        window.connect('close-request', () => {
            ids.splice(0).forEach(id => settings.disconnect(id));
            return false;
        });
        window.add(this._topBarPage(settings, watch));
    }

    _group(page, title, description = null) {
        const group = new Adw.PreferencesGroup({title, description});
        page.add(group);
        return group;
    }

    _switch(group, settings, key, title) {
        const row = new Adw.SwitchRow({title});
        settings.bind(key, row, 'active', Gio.SettingsBindFlags.DEFAULT);
        group.add(row);
        return row;
    }

    _spin(group, settings, key, title, lower, upper, step, digits = 0) {
        const row = new Adw.SpinRow({title, digits,
            adjustment: new Gtk.Adjustment({lower, upper, step_increment: step})});
        settings.bind(key, row, 'value', Gio.SettingsBindFlags.DEFAULT);
        group.add(row);
        return row;
    }

    _entry(group, settings, key, title) {
        const row = new Adw.EntryRow({title});
        settings.bind(key, row, 'text', Gio.SettingsBindFlags.DEFAULT);
        group.add(row);
        return row;
    }

    // With `custom`, the extra last label stands for a hand-typed value
    _combo(group, settings, watch, key, title, values, labels, custom = false) {
        const row = new Adw.ComboRow({title, model: Gtk.StringList.new(labels)});
        watch([key], () => {
            const index = values.indexOf(settings.get_string(key));
            const selected = index >= 0 ? index : custom ? values.length : 0;
            if (row.selected !== selected)
                row.selected = selected;
        });
        row.connect('notify::selected', () => {
            if (row.selected < values.length)
                settings.set_string(key, values[row.selected]);
        });
        group.add(row);
        return row;
    }

    _topBarPage(settings, watch) {
        const page = new Adw.PreferencesPage({title: 'Top bar', icon_name: 'user-desktop-symbolic'});

        const look = this._group(page, 'Appearance');
        this._combo(look, settings, watch, 'panel-position', 'Position',
            ['top', 'bottom'], ['Top', 'Bottom']);
        this._switch(look, settings, 'transparent', 'Fully transparent');
        const translucent = this._switch(look, settings, 'translucent', 'Translucent');
        const opacity = this._spin(look, settings, 'panel-opacity', 'Translucent opacity', 0, 1, 0.05, 2);
        this._switch(look, settings, 'solid-on-touch', 'Solid when a window touches');
        this._entry(look, settings, 'dark-color', 'Solid color (dark)');
        this._entry(look, settings, 'light-color', 'Solid color (light)');
        watch(['transparent', 'translucent'], () => {
            const transparent = settings.get_boolean('transparent');
            translucent.sensitive = !transparent;
            opacity.sensitive = !transparent && settings.get_boolean('translucent');
        });

        const clock = this._group(page, 'Clock');
        this._switch(clock, settings, 'clock-right', 'Clock on the right');
        this._spin(clock, settings, 'clock-offset', 'Clock offset', 0, 20, 1);
        this._combo(clock, settings, watch, 'clock-format', 'Clock preset',
            ['', '%d/%m/%Y  %H:%M', '%a %d %b  %I:%M %p', '%Y-%m-%d  %H:%M:%S', '%H:%M'],
            ['GNOME default', '31/12/2026  14:30', 'Thu 31 Dec  02:30 PM',
                '2026-12-31  14:30:05', '14:30', 'Custom'], true);
        this._entry(clock, settings, 'clock-format', 'Custom clock format');

        const notifications = this._group(page, 'Notifications');
        this._combo(notifications, settings, watch, 'notification-position', 'Position',
            ['top-left', 'top-center', 'top-right', 'bottom-left', 'bottom-center', 'bottom-right'],
            ['Top left', 'Top center', 'Top right', 'Bottom left', 'Bottom center', 'Bottom right']);

        const menus = this._group(page, 'Menus');
        this._switch(menus, settings, 'show-apps', 'Apps menu');
        this._switch(menus, settings, 'show-paths', 'Paths menu');
        this._spin(menus, settings, 'apps-width', 'Apps menu width', 380, 1200, 10);
        this._spin(menus, settings, 'apps-height', 'Apps menu height', 200, 1200, 10);
        this._spin(menus, settings, 'paths-menu-alignment', 'Paths menu alignment', 0, 1, 0.1, 1);
        return page;
    }
}

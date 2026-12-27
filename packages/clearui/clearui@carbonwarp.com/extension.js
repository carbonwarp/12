import GLib from 'gi://GLib';
import Gio from 'gi://Gio';
import Meta from 'gi://Meta';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import {Extension} from 'resource:///org/gnome/shell/extensions/extension.js';

export default class PanelOrder extends Extension {
    enable() {
        this._settings = new Gio.Settings({schema_id: 'org.gnome.desktop.interface'});

        this._orderId = GLib.timeout_add_seconds(GLib.PRIORITY_DEFAULT, 2, () => {
            ['ArcMenu', 'apps-menu', 'places-menu']
                .map(name => Main.panel.statusArea[name])
                .filter(Boolean)
                .forEach((item, i) =>
                    Main.panel._leftBox.set_child_at_index(item.container, i));
            this._orderId = null;
            return GLib.SOURCE_REMOVE;
        });

        this._colorId = GLib.timeout_add(GLib.PRIORITY_DEFAULT, 250, () => {
            this._updateColor();
            return GLib.SOURCE_CONTINUE;
        });
    }

    _updateColor() {
        const monitor = Main.layoutManager.primaryIndex;
        const workspace = global.workspace_manager.get_active_workspace();

        const touching = !Main.overview.visible && workspace.list_windows().some(w => {
            if (w.minimized || w.skip_taskbar || w.get_monitor() !== monitor ||
                w.get_window_type() !== Meta.WindowType.NORMAL)
                return false;
            const top = w.get_work_area_current_monitor().y;
            return w.get_frame_rect().y <= top + 8; // allows small tiling gaps
        });

        const dark = this._settings.get_string('color-scheme') === 'prefer-dark';
        this._setClass('myos-dark', touching && dark);
        this._setClass('myos-light', touching && !dark);
    }

    _setClass(name, on) {
        if (on)
            Main.panel.add_style_class_name(name);
        else
            Main.panel.remove_style_class_name(name);
    }

    disable() {
        if (this._orderId)
            GLib.source_remove(this._orderId);
        if (this._colorId)
            GLib.source_remove(this._colorId);
        this._orderId = this._colorId = null;
        this._setClass('myos-dark', false);
        this._setClass('myos-light', false);
        this._settings = null;
    }
}

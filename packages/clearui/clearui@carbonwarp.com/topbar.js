import Clutter from 'gi://Clutter';
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import GObject from 'gi://GObject';
import Meta from 'gi://Meta';
import St from 'gi://St';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import {appsButton, pathsButton} from './menus.js';

// GNOME 45 still names the signal "actor-added"
const CHILD_ADDED = GObject.signal_lookup('child-added', Clutter.Actor)
    ? 'child-added' : 'actor-added';

// Only accept colors that are safe to paste into an inline style
const COLOR = /^(#([0-9a-f]{3,4}|[0-9a-f]{6}|[0-9a-f]{8})|rgba?\([\d\s.,%]+\)|[a-z]+)$/i;

export class TopBar {
    constructor(settings) {
        this._settings = settings;
        this._interface = new Gio.Settings({schema_id: 'org.gnome.desktop.interface'});
        this._buttons = [];
        this._windows = new Set();
        this._idles = new Map();
        this._originalStyle = Main.panel.style;

        const clock = Main.panel.statusArea.dateMenu.container;
        this._clockHome = [clock.get_parent(), clock.get_parent().get_children().indexOf(clock)];

        // No fade-in from the stock theme: the first frame is already styled
        Main.panel.add_style_class_name('clearui-instant');

        this._buildMenus();
        this._placeClock();

        this._clockText = Main.panel.statusArea.dateMenu._clockDisplay;
        this._label = new St.Label({style_class: 'clock', y_align: Clutter.ActorAlign.CENTER});
        this._clockText.get_parent().insert_child_above(this._label, this._clockText);
        this._clockText.connectObject('notify::text', () => this._updateClock(), this);
        this._syncClockTimer();

        this._connectSignals();
        this._placePanel();
        this._updateColor();

        const animate = () => this._later('animate',
            () => Main.panel.remove_style_class_name('clearui-instant'));
        if (Main.layoutManager._startingUp) {
            Main.layoutManager.connectObject('startup-complete', () => {
                this._placePanel();
                this._updateColor();
                animate();
            }, this);
        } else {
            animate();
        }
    }

    _connectSignals() {
        const color = () => this._queueColor();
        const menus = () => this._buildMenus();

        this._settings.connectObject(
            'changed::show-apps', menus,
            'changed::show-paths', menus,
            'changed::apps-width', menus,
            'changed::apps-height', menus,
            'changed::paths-menu-alignment', menus,
            'changed::clock-right', () => this._placeClock(),
            'changed::clock-offset', () => this._placeClock(),
            'changed::clock-format', () => this._syncClockTimer(),
            'changed::panel-position', () => {
                this._placePanel();
                color();
            },
            'changed::translucent', color,
            'changed::transparent', color,
            'changed::solid-on-touch', color,
            'changed::panel-opacity', color,
            'changed::dark-color', color,
            'changed::light-color', color, this);
        this._interface.connectObject('changed::color-scheme', color, this);

        Main.overview.connectObject('showing', color, 'hidden', color, this);
        Main.layoutManager.connectObject('monitors-changed', () => {
            this._placePanel();
            color();
        }, this);
        Main.layoutManager.panelBox.connectObject('notify::height', () => this._placePanel(), this);

        global.workspace_manager.connectObject('active-workspace-changed', color, this);
        global.window_manager.connectObject(
            'map', color, 'destroy', color, 'minimize', color,
            'unminimize', color, 'size-change', color, this);
        global.display.connectObject(
            'window-created', (_display, window) => this._watch(window),
            'restacked', color, this);
        global.get_window_actors().forEach(a => this._watch(a.meta_window));

        // Stay right after ArcMenu when another extension adds a button later
        Main.panel._leftBox.connectObject(CHILD_ADDED,
            () => this._later('order', () => this._order()), this);
        // Keep the clock in its slot when indicators are added later
        Main.panel._rightBox.connectObject(CHILD_ADDED,
            () => this._later('clock', () => this._placeClock()), this);
    }

    // Run once when idle, however often it is requested in between
    _later(name, callback) {
        if (this._idles.has(name))
            return;
        this._idles.set(name, GLib.idle_add(GLib.PRIORITY_DEFAULT_IDLE, () => {
            this._idles.delete(name);
            callback();
            return GLib.SOURCE_REMOVE;
        }));
    }

    _queueColor() {
        this._later('color', () => this._updateColor());
    }

    _watch(window) {
        if (!window || this._windows.has(window))
            return;
        this._windows.add(window);
        const color = () => this._queueColor();
        window.connectObject(
            'position-changed', color,
            'size-changed', color,
            'workspace-changed', color,
            'notify::minimized', color,
            'unmanaged', () => {
                window.disconnectObject(this);
                this._windows.delete(window);
                color();
            }, this);
    }

    _buildMenus() {
        this._buttons.forEach(b => b.destroy());
        this._buttons = [];
        for (const [key, name, create] of [['show-apps', 'clearui-apps', appsButton],
            ['show-paths', 'clearui-paths', pathsButton]]) {
            if (!this._settings.get_boolean(key))
                continue;
            const button = create(this._settings);
            Main.panel.addToStatusArea(name, button, this._buttons.length + 1, 'left');
            this._buttons.push(button);
        }
        this._order();
    }

    _order() {
        const box = Main.panel._leftBox;
        const arc = Main.panel.statusArea.ArcMenu?.container;
        let previous = arc?.get_parent() === box ? arc : null;
        for (const {container} of this._buttons) {
            const children = box.get_children();
            const current = children.indexOf(container);
            let target = previous ? children.indexOf(previous) + 1 : 0;
            if (current < target)
                target--;
            if (current !== target)
                box.set_child_at_index(container, target);
            previous = container;
        }
    }

    _moveClock(box, index) {
        const clock = Main.panel.statusArea.dateMenu.container;
        const inBox = clock.get_parent() === box;
        const target = Math.min(index, box.get_n_children() - (inBox ? 1 : 0));
        if (inBox && box.get_children().indexOf(clock) === target)
            return;
        clock.get_parent()?.remove_child(clock);
        box.insert_child_at_index(clock, target);
    }

    _placeClock() {
        if (this._settings.get_boolean('clock-right'))
            this._moveClock(Main.panel._rightBox, this._settings.get_int('clock-offset'));
        else
            this._moveClock(Main.panel._centerBox, 0);
    }

    _placePanel() {
        const monitor = Main.layoutManager.primaryMonitor;
        if (!monitor)
            return;
        const box = Main.layoutManager.panelBox;
        const bottom = this._settings.get_string('panel-position') === 'bottom';
        box.set_position(monitor.x, bottom ? monitor.y + monitor.height - box.height : monitor.y);
    }

    _isTouching() {
        if (Main.overview.visible)
            return false;
        const monitor = Main.layoutManager.primaryIndex;
        const bottom = this._settings.get_string('panel-position') === 'bottom';
        const workspace = global.workspace_manager.get_active_workspace();
        return workspace.list_windows().some(w => {
            if (w.minimized || w.skip_taskbar || w.get_monitor() !== monitor ||
                w.get_window_type() !== Meta.WindowType.NORMAL)
                return false;
            const frame = w.get_frame_rect();
            const area = w.get_work_area_current_monitor();
            return bottom
                ? frame.y + frame.height >= area.y + area.height - 8
                : frame.y <= area.y + 8;
        });
    }

    _color(key) {
        const value = this._settings.get_string(key).trim();
        return COLOR.test(value) ? value : this._settings.get_default_value(key).unpack();
    }

    _updateColor() {
        const dark = this._interface.get_string('color-scheme') === 'prefer-dark';
        const solid = this._settings.get_boolean('solid-on-touch') && this._isTouching();
        const transparent = !solid && this._settings.get_boolean('transparent');

        let style = null;
        if (solid)
            style = `background-color: ${this._color(dark ? 'dark-color' : 'light-color')};`;
        else if (transparent)
            style = 'background-color: transparent; box-shadow: none; border-color: transparent;';
        else if (this._settings.get_boolean('translucent'))
            style = `background-color: rgba(0, 0, 0, ${this._settings.get_double('panel-opacity')});`;

        if (Main.panel.style !== style)
            Main.panel.style = style;
        this._toggleClass('clearui-light', solid && !dark);
        this._toggleClass('clearui-transparent', transparent);
    }

    _toggleClass(name, on) {
        if (on)
            Main.panel.add_style_class_name(name);
        else
            Main.panel.remove_style_class_name(name);
    }

    // A timer is only needed for a custom format (it may show seconds)
    _syncClockTimer() {
        if (this._clockTimer)
            GLib.source_remove(this._clockTimer);
        this._clockTimer = 0;
        if (this._settings.get_string('clock-format')) {
            this._clockTimer = GLib.timeout_add_seconds(GLib.PRIORITY_DEFAULT, 1, () => {
                this._updateClock();
                return GLib.SOURCE_CONTINUE;
            });
        }
        this._updateClock();
    }

    _updateClock() {
        const format = this._settings.get_string('clock-format');
        const text = format ? GLib.DateTime.new_now_local().format(format) : null;
        this._label.visible = !!text;
        this._clockText.visible = !text;
        if (text && this._label.text !== text)
            this._label.text = text;
    }

    destroy() {
        for (const source of [this._settings, this._interface, this._clockText, Main.overview,
            Main.layoutManager, Main.layoutManager.panelBox, global.workspace_manager,
            global.window_manager, global.display, Main.panel._leftBox, Main.panel._rightBox,
            ...this._windows])
            source.disconnectObject(this);
        this._windows.clear();
        this._idles.forEach(id => GLib.source_remove(id));
        this._idles.clear();
        if (this._clockTimer)
            GLib.source_remove(this._clockTimer);
        this._clockTimer = 0;

        this._buttons.forEach(b => b.destroy());
        this._buttons = [];
        this._moveClock(...this._clockHome);

        Main.panel.style = this._originalStyle;
        for (const name of ['clearui-light', 'clearui-transparent', 'clearui-instant'])
            Main.panel.remove_style_class_name(name);

        const monitor = Main.layoutManager.primaryMonitor;
        if (monitor)
            Main.layoutManager.panelBox.set_position(monitor.x, monitor.y);

        this._label.destroy();
        this._clockText.visible = true;
    }
}

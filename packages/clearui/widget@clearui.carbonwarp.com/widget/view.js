import Clutter from 'gi://Clutter';
import GLib from 'gi://GLib';
import Meta from 'gi://Meta';
import St from 'gi://St';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import {Clock} from './clock.js';
import {Weather} from './weather.js';
import {Calendar} from './calendar.js';
import {Draggable, clamp} from './drag.js';

export class DesktopView {
    constructor(settings) {
        this._settings = settings;
        this._parts = {
            weather: new Weather(settings),
            clock: new Clock(),
            calendar: new Calendar(),
        };
        this._drags = [];
        for (const [name, {actor}] of Object.entries(this._parts)) {
            actor.reactive = true;
            global.window_group.add_child(actor);
            this._drags.push(new Draggable(actor, (x, y) =>
                settings.set_value(`${name}-position`, new GLib.Variant('(ii)', [x, y]))));
            actor.connect('notify::size', () => this._queuePlace());
            settings.connectObject(
                `changed::show-${name}`, () => this._syncParts(),
                `changed::${name}-position`, () => this._queuePlace(), this);
        }
        Main.layoutManager.connectObject('monitors-changed', () => this._queuePlace(), this);
        global.display.connectObject(
            'restacked', () => this._restack(),
            'workareas-changed', () => this._queuePlace(), this);
        // the workspace animation covers window_group, so draw copies on top of it
        Main.uiGroup.connectObject('child-added', (_group, child) => {
            if (child.constructor.name === 'MonitorGroup')
                this._cloneInto(child);
        }, this);
        this._restack();
        this._syncParts();
        this._queuePlace();
    }

    // above the wallpaper and desktop icons, below normal windows
    _restack() {
        let anchor = Main.layoutManager._backgroundGroup;
        for (const child of global.window_group.get_children()) {
            const win = child.meta_window;
            if (win && (win.get_window_type() === Meta.WindowType.DESKTOP ||
                /\bding\b/i.test(`${win.get_gtk_application_id()} ${win.get_wm_class()}`)))
                anchor = child;
        }
        for (const {actor} of Object.values(this._parts)) {
            global.window_group.set_child_above_sibling(actor, anchor);
            anchor = actor;
        }
    }

    // one copy per desktop, above its wallpaper, so it slides along with it
    _cloneInto(monitorGroup) {
        const {x, y} = monitorGroup._monitor;
        for (const group of monitorGroup._workspaceGroups) {
            for (const {actor} of Object.values(this._parts)) {
                if (actor.visible) {
                    group._background.add_child(new Clutter.Clone({
                        source: actor, x: actor.x - x, y: actor.y - y,
                    }));
                }
            }
        }
    }

    _syncParts() {
        for (const [name, part] of Object.entries(this._parts))
            part.actor.visible = this._settings.get_boolean(`show-${name}`);
        this._queuePlace();
    }

    _queuePlace() {
        this._idle ||= GLib.idle_add(GLib.PRIORITY_DEFAULT_IDLE, () => {
            this._idle = 0;
            this._place();
            return GLib.SOURCE_REMOVE;
        });
    }

    // default: weather beside clock, calendar under clock, at the top right
    _place() {
        const area = Main.layoutManager.getWorkAreaForMonitor(Main.layoutManager.primaryIndex);
        const size = a => [a.get_preferred_width(-1)[1], a.get_preferred_height(-1)[1]];
        const {weather, clock, calendar} = this._parts;
        const [clockW, clockH] = size(clock.actor);
        const column = Math.max(clockW, size(calendar.actor)[0]);
        const right = area.x + area.width - 24, top = area.y + 24;
        const defaults = {
            weather: [right - column - 12 - size(weather.actor)[0], top],
            clock: [right - column, top],
            calendar: [right - column, top + clockH + 12],
        };
        for (const [name, {actor}] of Object.entries(this._parts)) {
            let [x, y] = this._settings.get_value(`${name}-position`).deepUnpack();
            if (x < 0 || y < 0)
                [x, y] = defaults[name];
            actor.set_position(...clamp(x, y, ...size(actor)));
        }
    }

    destroy() {
        if (this._idle)
            GLib.source_remove(this._idle);
        this._settings.disconnectObject(this);
        Main.layoutManager.disconnectObject(this);
        Main.uiGroup.disconnectObject(this);
        global.display.disconnectObject(this);
        this._drags.forEach(d => d.destroy());
        for (const part of Object.values(this._parts)) {
            part.destroy();
            part.actor.destroy();
        }
    }
}

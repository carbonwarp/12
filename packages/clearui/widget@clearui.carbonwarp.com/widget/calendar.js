import Clutter from 'gi://Clutter';
import GLib from 'gi://GLib';
import St from 'gi://St';
import {card, label} from './card.js';

export class Calendar {
    constructor() {
        this.actor = card();
        this.actor.style += ' width: 280px;';
        let scrolled = 0;
        this.actor.connect('scroll-event', (_actor, event) => {
            if (event.get_flags() & Clutter.EventFlags.FLAG_POINTER_EMULATED)
                return Clutter.EVENT_STOP;
            const direction = event.get_scroll_direction();
            if (direction === Clutter.ScrollDirection.UP)
                scrolled -= 1;
            else if (direction === Clutter.ScrollDirection.DOWN)
                scrolled += 1;
            else if (direction === Clutter.ScrollDirection.SMOOTH)
                scrolled += event.get_scroll_delta()[1];
            const months = Math.trunc(scrolled);
            if (months) {
                scrolled -= months;
                this._show(this._shift + months);
            }
            return Clutter.EVENT_STOP;
        });
        const header = new St.BoxLayout();
        this._title = new St.Button({x_expand: true, style: 'font-weight: bold;'});
        this._title.connect('clicked', () => this._show(0));
        const arrow = (text, step) => {
            const button = new St.Button({label: text, style: 'padding: 0 10px; font-size: 18px;'});
            button.connect('clicked', () => this._show(this._shift + step));
            return button;
        };
        header.add_child(arrow('‹', -1));
        header.add_child(this._title);
        header.add_child(arrow('›', 1));

        this._grid = new Clutter.GridLayout({column_homogeneous: true});
        this._days = new St.Widget({layout_manager: this._grid, x_align: Clutter.ActorAlign.CENTER, x_expand: true});
        this.actor.add_child(header);
        this.actor.add_child(this._days);
        this._show(0);
        // redraw when the day changes
        this._id = GLib.timeout_add_seconds(GLib.PRIORITY_DEFAULT, 60, () => {
            if (this._today !== new Date().toDateString())
                this._show(this._shift);
            return GLib.SOURCE_CONTINUE;
        });
    }

    _show(shift) {
        this._shift = shift;
        const now = new Date();
        this._today = now.toDateString();
        const first = new Date(now.getFullYear(), now.getMonth() + shift, 1);
        const year = first.getFullYear(), month = first.getMonth();
        this._title.label = first.toLocaleDateString(undefined, {month: 'long', year: 'numeric'});
        this._days.destroy_all_children();

        const cell = (text, col, row, extra = '') =>
            this._grid.attach(label(`min-width: 28px; padding: 3px; text-align: center; ${extra}`, text), col, row, 1, 1);
        ['Mo', 'Tu', 'We', 'Th', 'Fr', 'Sa', 'Su'].forEach((d, i) => cell(d, i, 0, 'font-weight: bold;'));

        const offset = (first.getDay() + 6) % 7;
        const count = new Date(year, month + 1, 0).getDate();
        for (let day = 1; day <= count; day++) {
            const index = offset + day - 1;
            const isToday = shift === 0 && day === now.getDate();
            cell(`${day}`, index % 7, Math.floor(index / 7) + 1,
                isToday ? 'background-color: -st-accent-color; color: -st-accent-fg-color; border-radius: 99px;' : '');
        }
    }

    destroy() {
        GLib.source_remove(this._id);
    }
}

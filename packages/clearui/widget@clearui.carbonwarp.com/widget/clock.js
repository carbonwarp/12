import GLib from 'gi://GLib';
import {card, label} from './card.js';

export class Clock {
    constructor() {
        this.actor = card();
        this.actor.style += ' width: 280px;';
        this._time = label('font-size: 36px; font-weight: bold;');
        this._date = label('font-size: 14px;');
        this.actor.add_child(this._time);
        this.actor.add_child(this._date);
        this._tick();
        this._id = GLib.timeout_add_seconds(GLib.PRIORITY_DEFAULT, 1, () => this._tick());
    }

    _tick() {
        const now = GLib.DateTime.new_now_local();
        this._time.text = `${now.format('%I:%M:%S')} ${now.get_hour() < 12 ? 'AM' : 'PM'}`;
        this._date.text = now.format('%A, %e %B %Y');
        return GLib.SOURCE_CONTINUE;
    }

    destroy() {
        GLib.source_remove(this._id);
    }
}

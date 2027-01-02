import Clutter from 'gi://Clutter';
import St from 'gi://St';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';

// keep a box fully inside the work area of the monitor it is on
export function clamp(x, y, width, height) {
    const cx = x + width / 2, cy = y + height / 2;
    let index = Main.layoutManager.monitors.findIndex(m =>
        cx >= m.x && cx < m.x + m.width && cy >= m.y && cy < m.y + m.height);
    if (index < 0)
        index = Main.layoutManager.primaryIndex;
    const area = Main.layoutManager.getWorkAreaForMonitor(index);
    return [
        Math.round(Math.max(area.x, Math.min(x, area.x + area.width - width))),
        Math.round(Math.max(area.y, Math.min(y, area.y + area.height - height))),
    ];
}

export class Draggable {
    constructor(actor, onDrop) {
        this._grab = null;
        actor.connect('button-press-event', (_a, event) => {
            if (event.get_button() !== Clutter.BUTTON_PRIMARY)
                return Clutter.EVENT_PROPAGATE;
            // leave presses on buttons to the buttons, otherwise the drag cancels them
            for (let a = global.stage.get_event_actor(event); a && a !== actor; a = a.get_parent()) {
                if (a instanceof St.Button)
                    return Clutter.EVENT_PROPAGATE;
            }
            const [x, y] = event.get_coords();
            this._offset = [x - actor.x, y - actor.y];
            this._grab = global.stage.grab(actor);
            return Clutter.EVENT_STOP;
        });
        actor.connect('motion-event', (_a, event) => {
            if (!this._grab)
                return Clutter.EVENT_PROPAGATE;
            const [x, y] = event.get_coords();
            actor.set_position(...clamp(x - this._offset[0], y - this._offset[1], actor.width, actor.height));
            return Clutter.EVENT_STOP;
        });
        actor.connect('button-release-event', () => {
            if (!this._grab)
                return Clutter.EVENT_PROPAGATE;
            this.destroy();
            onDrop(Math.round(actor.x), Math.round(actor.y));
            return Clutter.EVENT_STOP;
        });
    }

    destroy() {
        this._grab?.dismiss();
        this._grab = null;
    }
}

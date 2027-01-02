import Shell from 'gi://Shell';
import St from 'gi://St';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import * as Background from 'resource:///org/gnome/shell/ui/background.js';

const BRIGHTNESS = 0.65;  // lower = darker
const BLUR = 60;          // 0 = sharp
const OPACITY = 255;      // lower (e.g. 200) = more see-through

export class GdmBackground {
    enable() {
        this._managers = [];
        this._group = new St.Widget();
        const parent = Main.screenShield._lockDialogGroup;
        parent.insert_child_at_index(this._group, 0);
        this._monitorsId = Main.layoutManager.connect(
            'monitors-changed', () => this._rebuild());
        this._rebuild();
    }

    _clear() {
        this._managers.forEach(m => m.destroy());
        this._managers = [];
        this._group.destroy_all_children();
    }

    _rebuild() {
        this._clear();
        const scale = St.ThemeContext.get_for_stage(global.stage).scale_factor;

        Main.layoutManager.monitors.forEach((monitor, i) => {
            const widget = new St.Widget({
                x: monitor.x,
                y: monitor.y,
                width: monitor.width,
                height: monitor.height,
                opacity: OPACITY,
            });
            const blur = new Shell.BlurEffect({
                brightness: BRIGHTNESS,
                mode: Shell.BlurMode.ACTOR,
            });
            if ('radius' in blur)
                blur.radius = BLUR * scale;   // GNOME 46+
            else
                blur.sigma = BLUR * scale / 2; // GNOME 45
            widget.add_effect(blur);

            this._managers.push(new Background.BackgroundManager({
                container: widget,
                monitorIndex: i,
                controlPosition: false,
            }));
            this._group.add_child(widget);
        });
    }

    disable() {
        Main.layoutManager.disconnect(this._monitorsId);
        this._clear();
        this._group.destroy();
        this._group = null;
    }
}

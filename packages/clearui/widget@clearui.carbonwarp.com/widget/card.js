import Clutter from 'gi://Clutter';
import St from 'gi://St';

export function card(extra = {}) {
    const box = new St.BoxLayout({
        style: 'background-color: rgba(25,25,30,0.78); color: white; border-radius: 18px; padding: 16px; spacing: 6px;',
        ...extra,
    });
    box.layout_manager.orientation = Clutter.Orientation.VERTICAL;
    return box;
}

export function label(style, text = '') {
    return new St.Label({text, style, x_align: Clutter.ActorAlign.CENTER});
}

import Clutter from 'gi://Clutter';
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import Soup from 'gi://Soup?version=3.0';
import St from 'gi://St';
import {ModalDialog} from 'resource:///org/gnome/shell/ui/modalDialog.js';

let dialog = null;

export function closeLocationDialog() {
    dialog?.close();
}

export function askLocation(settings) {
    if (dialog)
        return;
    const current = dialog = new ModalDialog();
    const session = new Soup.Session({timeout: 15});
    let timer = 0, cancel = null, first = null;

    const entry = new St.Entry({hint_text: 'Type a city name', style: 'width: 360px;', can_focus: true});
    const list = new St.BoxLayout({style: 'spacing: 4px; padding-top: 8px;'});
    list.layout_manager.orientation = Clutter.Orientation.VERTICAL;
    current.contentLayout.add_child(entry);
    current.contentLayout.add_child(list);

    const message = text => {
        list.destroy_all_children();
        list.add_child(new St.Label({text}));
    };
    const choose = place => {
        settings.set_double('latitude', place.latitude);
        settings.set_double('longitude', place.longitude);
        settings.set_string('location-name', place.name);
        current.close();
    };
    const show = places => {
        first = places[0] ?? null;
        if (!first)
            return message('No places found');
        list.destroy_all_children();
        for (const place of places) {
            const text = [place.name, place.admin1, place.country].filter(Boolean).join(', ');
            const row = new St.Button({label: text, style_class: 'button', can_focus: true, x_expand: true});
            row.connect('clicked', () => choose(place));
            list.add_child(row);
        }
    };
    const search = name => {
        cancel = new Gio.Cancellable();
        const request = cancel;
        const url = `https://geocoding-api.open-meteo.com/v1/search?count=6&name=${encodeURIComponent(name)}`;
        session.send_and_read_async(Soup.Message.new('GET', url), GLib.PRIORITY_DEFAULT, request, (s, result) => {
            try {
                const bytes = s.send_and_read_finish(result);
                if (!request.is_cancelled())
                    show(JSON.parse(new TextDecoder().decode(bytes.get_data())).results ?? []);
            } catch {
                if (!request.is_cancelled())
                    message('Search failed');
            }
        });
    };
    const stop = () => {
        if (timer)
            GLib.source_remove(timer);
        timer = 0;
        cancel?.cancel();
    };

    entry.clutter_text.connect('text-changed', () => {
        stop();
        first = null;
        list.destroy_all_children();
        const name = entry.get_text().trim();
        if (name.length < 2)
            return;
        timer = GLib.timeout_add(GLib.PRIORITY_DEFAULT, 350, () => {
            timer = 0;
            search(name);
            return GLib.SOURCE_REMOVE;
        });
    });
    entry.clutter_text.connect('activate', () => first && choose(first));

    current.setButtons([{label: 'Cancel', action: () => current.close(), key: Clutter.KEY_Escape}]);
    current.setInitialKeyFocus(entry.clutter_text);
    current.connect('closed', () => {
        stop();
        session.abort();
        dialog = null;
    });
    current.open();
}

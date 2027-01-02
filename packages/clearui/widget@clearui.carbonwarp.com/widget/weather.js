import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import Soup from 'gi://Soup?version=3.0';
import St from 'gi://St';
import {card, label} from './card.js';
import {askLocation} from './location.js';

function describe(code) {
    if (code === 0) return ['Clear', 'weather-clear'];
    if (code <= 2) return ['Partly cloudy', 'weather-few-clouds'];
    if (code === 3) return ['Overcast', 'weather-overcast'];
    if (code <= 48) return ['Fog', 'weather-fog'];
    if (code <= 67) return ['Rain', 'weather-showers'];
    if (code <= 77) return ['Snow', 'weather-snow'];
    if (code <= 82) return ['Showers', 'weather-showers-scattered'];
    if (code <= 86) return ['Snow showers', 'weather-snow'];
    return ['Thunderstorm', 'weather-storm'];
}

export class Weather {
    constructor(settings) {
        this._settings = settings;
        this._session = new Soup.Session({timeout: 15});
        this.actor = card();
        this._icon = new St.Icon({icon_name: 'weather-overcast-symbolic', icon_size: 40});
        this._temp = label('font-size: 26px; font-weight: bold;', '--°C');
        this._text = label('font-size: 13px;', 'Loading…');
        this._place = new St.Button({style: 'font-size: 12px; text-decoration: underline;'});
        this._place.connect('clicked', () => askLocation(settings));
        for (const child of [this._icon, this._temp, this._text, this._place])
            this.actor.add_child(child);
        for (const key of ['latitude', 'longitude', 'location-name'])
            settings.connectObject(`changed::${key}`, () => this._fetch(), this);
        this._fetch();
        this._id = GLib.timeout_add_seconds(GLib.PRIORITY_DEFAULT, 900, () => this._fetch());
    }

    _fetch() {
        this._cancel?.cancel();
        const cancel = this._cancel = new Gio.Cancellable();
        this._place.label = this._settings.get_string('location-name');
        const url = 'https://api.open-meteo.com/v1/forecast' +
            `?latitude=${this._settings.get_double('latitude')}` +
            `&longitude=${this._settings.get_double('longitude')}` +
            '&current=temperature_2m,weather_code';
        this._session.send_and_read_async(Soup.Message.new('GET', url),
            GLib.PRIORITY_DEFAULT, cancel, (session, result) => {
                try {
                    const bytes = session.send_and_read_finish(result);
                    if (cancel.is_cancelled()) return;
                    const {current} = JSON.parse(new TextDecoder().decode(bytes.get_data()));
                    const [text, icon] = describe(current.weather_code);
                    this._temp.text = `${Math.round(current.temperature_2m)}°C`;
                    this._text.text = text;
                    this._icon.icon_name = `${icon}-symbolic`;
                } catch {
                    if (!cancel.is_cancelled())
                        this._text.text = 'Unavailable';
                }
            });
        return GLib.SOURCE_CONTINUE;
    }

    destroy() {
        GLib.source_remove(this._id);
        this._cancel?.cancel();
        this._settings.disconnectObject(this);
        this._session.abort();
    }
}

import {Extension} from 'resource:///org/gnome/shell/extensions/extension.js';
import {DesktopWidget} from './widget/index.js';

export default class DesktopWidgetExtension extends Extension {
    enable() {
        this._widget = new DesktopWidget(this.path);
    }

    disable() {
        this._widget?.destroy();
        this._widget = null;
    }
}

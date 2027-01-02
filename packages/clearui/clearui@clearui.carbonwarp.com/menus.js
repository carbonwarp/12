import Clutter from 'gi://Clutter';
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import Shell from 'gi://Shell';
import St from 'gi://St';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import * as PanelMenu from 'resource:///org/gnome/shell/ui/panelMenu.js';
import * as PopupMenu from 'resource:///org/gnome/shell/ui/popupMenu.js';

const CATEGORIES = [
    ['Accessories', 'Utility'], ['Development', 'Development'], ['Education', 'Education'],
    ['Games', 'Game'], ['Graphics', 'Graphics'], ['Internet', 'Network'],
    ['Office', 'Office'], ['Science', 'Science'], ['Sound & Video', 'AudioVideo'],
    ['Settings', 'Settings'], ['System Tools', 'System'],
];

function panelButton(name, alignment = 0.0) {
    const button = new PanelMenu.Button(alignment, name);
    button.add_child(new St.Label({text: name, y_align: Clutter.ActorAlign.CENTER}));
    return button;
}

function column(width, height) {
    const box = new St.BoxLayout();
    box.layout_manager.orientation = Clutter.Orientation.VERTICAL;
    const scroll = new St.ScrollView({style: `width: ${width}px; height: ${height}px;`});
    if (scroll.add_actor)
        scroll.add_actor(box);
    else
        scroll.child = box;
    return [scroll, box];
}

function row(text, gicon, onClick) {
    const content = new St.BoxLayout({style: 'spacing: 8px;'});
    if (gicon)
        content.add_child(new St.Icon({gicon, icon_size: 20}));
    content.add_child(new St.Label({text, y_align: Clutter.ActorAlign.CENTER}));
    const button = new St.Button({
        child: content, style_class: 'clearui-row', can_focus: true,
        track_hover: true, x_expand: true,
    });
    content.x_align = Clutter.ActorAlign.START;
    content.x_expand = true;
    button.connect('clicked', onClick);
    return button;
}

export function appsButton(settings) {
    const button = panelButton('Apps');
    const section = new PopupMenu.PopupMenuSection();
    const layout = new St.BoxLayout({style: 'spacing: 8px;'});
    // Never taller than the screen, whatever is configured
    const area = Main.layoutManager.getWorkAreaForMonitor(Main.layoutManager.primaryIndex);
    const scale = St.ThemeContext.get_for_stage(global.stage).scale_factor;
    const height = Math.min(settings.get_int('apps-height'), Math.floor(area.height / scale) - 60);
    const [leftScroll, left] = column(180, height);
    const [rightScroll, right] = column(Math.max(200, settings.get_int('apps-width') - 180), height);
    button.menu.actor.add_style_class_name('clearui-flush');
    layout.add_child(leftScroll);
    layout.add_child(rightScroll);
    section.actor.add_child(layout);
    button.menu.addMenuItem(section);

    let apps = [];
    const show = category => {
        right.destroy_all_children();
        apps.filter(a => !category ||
                (a.get_app_info().get_categories() ?? '').split(';').includes(category))
            .forEach(a => right.add_child(row(a.get_name(), a.get_app_info().get_icon(), () => {
                button.menu.close();
                a.activate();
            })));
    };

    // Rebuilt on every open, so newly installed apps appear
    button.menu.connect('open-state-changed', (_menu, open) => {
        if (!open)
            return;
        // Anchor to the panel's left end, so the menu starts at the screen edge
        const system = Shell.AppSystem.get_default();
        apps = system.get_installed()
            .filter(info => info.should_show())
            .map(info => system.lookup_app(info.get_id()))
            .filter(Boolean)
            .sort((a, b) => a.get_name().localeCompare(b.get_name()));

        left.destroy_all_children();
        for (const [label, category] of [['All Apps', null], ...CATEGORIES]) {
            const item = row(label, null, () => show(category));
            item.connect('notify::hover', () => item.hover && show(category));
            left.add_child(item);
        }
        show(null);
        // Panel's left end as the anchor (source alignment defaults to the middle)
        button.menu.actor.setSourceAlignment(0);
        button.menu.actor.setPosition(Main.panel, 0);
    });
    return button;
}

export function pathsButton(settings) {
    const button = panelButton('Paths', settings.get_double('paths-menu-alignment'));
    const add = (name, icon, uri) => button.menu.addAction(name, () => {
        try {
            Gio.AppInfo.launch_default_for_uri(uri, global.create_app_launch_context(0, -1));
        } catch (error) {
            Main.notifyError(`Could not open ${name}`, error.message);
        }
    }, icon);
    const addFile = (name, icon, path) => add(name, icon, Gio.File.new_for_path(path).get_uri());
    const separator = () => button.menu.addMenuItem(new PopupMenu.PopupSeparatorMenuItem());
    const fill = () => {
        button.menu.removeAll();
        const home = GLib.get_home_dir();
        addFile('Home', 'user-home-symbolic', home);
        for (const [dir, icon] of [['DOCUMENTS', 'folder-documents'], ['DOWNLOAD', 'folder-download'],
            ['MUSIC', 'folder-music'], ['PICTURES', 'folder-pictures'], ['VIDEOS', 'folder-videos']]) {
            const path = GLib.get_user_special_dir(GLib.UserDirectory[`DIRECTORY_${dir}`]);
            if (path && path !== home)
                addFile(GLib.path_get_basename(path), `${icon}-symbolic`, path);
        }
        separator();
        try {
            const [, bytes] = GLib.file_get_contents(`${GLib.get_user_config_dir()}/gtk-3.0/bookmarks`);
            for (const line of new TextDecoder().decode(bytes).split('\n').filter(Boolean)) {
                const [uri, ...label] = line.split(' ');
                add(label.join(' ') || Gio.File.new_for_uri(uri).get_basename(), 'folder-symbolic', uri);
            }
        } catch {
            // no bookmarks file yet
        }
        for (const mount of Gio.VolumeMonitor.get().get_mounts())
            add(mount.get_name(), 'drive-harddisk-symbolic', mount.get_root().get_uri());
        separator();
        add('Computer', 'computer-symbolic', 'computer:///');
        add('Network', 'network-workgroup-symbolic', 'network:///');
        add('Trash', 'user-trash-symbolic', 'trash:///');
    };
    fill();
    button.menu.connect('open-state-changed', (_menu, open) => {
        if (!open)
            return;
        fill();
        // Position again now that the menu has its real width
        const alignment = settings.get_double('paths-menu-alignment');
        button.menu.actor.setSourceAlignment(0.5);
        button.menu.actor.setPosition(button, alignment);
    });
    return button;
}

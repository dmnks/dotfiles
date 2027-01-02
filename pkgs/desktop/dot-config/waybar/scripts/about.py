#!/usr/bin/python3
"""About This Computer for the Fedora menu."""
import os
import platform
import re
import shlex
import shutil
import subprocess
from pathlib import Path

import gi
gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, Gio, GLib, Gtk, Pango


def read(path):
    try:
        return Path(path).read_text(errors="replace").strip()
    except OSError:
        return ""


def output(*args):
    try:
        return subprocess.check_output(
            args, text=True, errors="replace", stderr=subprocess.DEVNULL,
            timeout=1, env={**os.environ, "LC_ALL": "C"},
        ).strip()
    except (OSError, subprocess.SubprocessError):
        return ""


def compositor():
    desktop = os.getenv("XDG_CURRENT_DESKTOP", "").partition(":")[0].lower()
    return output("rpm", "-q", "--qf", "%{NAME} %{VERSION}", "--", desktop) or "Unknown"


def graphics():
    cards = []
    for line in output("lspci", "-mm").splitlines():
        fields = shlex.split(line)
        if len(fields) < 4 or not fields[1].startswith(("VGA ", "3D ", "Display ")):
            continue
        vendor = fields[2].partition(" ")[0]
        if "[AMD/ATI]" in fields[2]:
            vendor = "AMD"
        # PCI names often include a codename followed by the retail name.
        name = re.search(r"\[([^]]+)\]", fields[3])
        device = name[1] if name else fields[3]
        cards.append(device if device.startswith(vendor) else f"{vendor} {device}")
    if not cards:
        for driver in Path("/sys/class/drm").glob("card[0-9]*/device/driver"):
            cards.append(driver.resolve().name + " driver")
    return "\n".join(dict.fromkeys(cards)) or "Unknown"


def uptime():
    try:
        minutes = int(float(read("/proc/uptime").split()[0])) // 60
    except (ValueError, IndexError):
        return "Unknown"
    days, minutes = divmod(minutes, 1440)
    hours, minutes = divmod(minutes, 60)
    return (f"{days}d " if days else "") + f"{hours}h {minutes}m"


def details():
    dmi = "/sys/class/dmi/id/"
    model = read(dmi + "product_name")
    version = read(dmi + "product_version")
    if version.startswith(("ThinkPad", "ThinkBook", "IdeaPad")):
        model = version
    if model.lower() in ("", "system product name", "default string", "to be filled by o.e.m."):
        model = platform.node()

    cpu = re.search(r"^model name\s*:\s*(.+)", read("/proc/cpuinfo"), re.M)
    cpu = cpu[1].split(" @")[0] if cpu else platform.machine()
    cpu = re.sub(r"^(\d+\w+ Gen )|\((R|TM)\)| CPU$", "", cpu)
    mem = re.search(r"MemTotal:\s+(\d+)", read("/proc/meminfo"))
    disk = shutil.disk_usage(Path.home())
    return model, {
        "Processor": cpu,
        "Graphics": graphics(),
        "Memory": f"{int(mem[1]) / 2**20:.1f} GiB" if mem else "Unknown",
        "Storage": f"{disk.free / 2**30:.1f} GiB free of {disk.total / 2**30:.1f} GiB",
        "Compositor": compositor(),
        "Kernel": f"{platform.release()} ({platform.machine()})",
        "Uptime": uptime(),
    }


def style(scheme):
    if scheme == "default":
        bg, fg, muted, edge, button = "#f2e5bc", "#3c3836", "#655c54", "#c4ba99", "#fbf1c7"
    else:
        bg, fg, muted, edge, button = "#32302f", "#ebdbb2", "#bdae93", "#504e4d", "#45403d"
    wallpaper = Path.home() / ".config/gtklock/wallpaper"
    image = f'url("{wallpaper.as_uri()}")' if wallpaper.is_file() else "linear-gradient(135deg, #155f67, #3584e4, #d3869b)"
    css = Gtk.CssProvider()
    css.load_from_data(f"""
        #about {{ background: {bg}; }}
        #about label {{ font: 16px "Adwaita Sans", sans-serif; color: {fg}; text-shadow: none; }}
        #about #model {{ font-size: 25px; font-weight: 700; }}
        #about #muted {{ color: {muted}; }}
        #about separator {{ background: {edge}; min-height: 1px; }}
        #screen {{ background: #155f67; background-image: {image};
                   background-size: cover; background-position: center;
                   border: 5px solid #201f20; border-radius: 9px 9px 0 0; }}
        #base {{ background: linear-gradient(#bcbcbc, #777); border-radius: 1px 1px 8px 8px; }}
        #about button {{ background: {button}; border: 1px solid {edge};
                         border-radius: 8px; padding: 3px 17px; box-shadow: none; }}
        #about button:hover {{ background: {edge}; }}
    """.encode())
    return css


def main():
    window = Gtk.Window(title="About This Computer", name="about", resizable=False)
    window.set_icon_name("computer")
    window.connect("destroy", Gtk.main_quit)
    window.connect("key-press-event", lambda w, e: e.keyval == Gdk.KEY_Escape and w.close())
    scheme = Gio.Settings.new("org.gnome.desktop.interface").get_string("color-scheme")
    Gtk.StyleContext.add_provider_for_screen(window.get_screen(), style(scheme), 600)
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, margin=26)
    window.add(box)

    def label(text, name="value", width=34, **kwargs):
        widget = Gtk.Label(label=text, name=name, **kwargs)
        widget.set_max_width_chars(width)
        widget.set_line_wrap(True)
        widget.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
        return widget

    for name, width, height in (("screen", 174, 108), ("base", 204, 7)):
        part = Gtk.EventBox(name=name, halign=Gtk.Align.CENTER)
        part.set_size_request(width, height)
        box.add(part)

    model, rows = details()
    system = GLib.get_os_info("PRETTY_NAME") or "Linux"
    box.add(label(model, "model", 28, margin_top=16, justify=Gtk.Justification.CENTER))
    box.add(label(system, "muted", margin_top=3, justify=Gtk.Justification.CENTER))
    box.add(Gtk.Separator(margin_top=18, margin_bottom=16))
    grid = Gtk.Grid(column_spacing=16, row_spacing=8, halign=Gtk.Align.CENTER)
    box.add(grid)
    for i, (key, value) in enumerate(rows.items()):
        grid.attach(label(key, "muted", xalign=1, valign=Gtk.Align.START), 0, i, 1, 1)
        grid.attach(label(value, width=28, xalign=0), 1, i, 1, 1)

    def copy(button):
        clipboard = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
        lines = [model, system] + [f"{k}: {v}" for k, v in rows.items()]
        clipboard.set_text("\n".join(lines), -1)
        clipboard.store()
        button.set_label("Copied")
        GLib.timeout_add(1600, lambda: button.set_label("Copy Details"))

    button = Gtk.Button(label="Copy Details", halign=Gtk.Align.CENTER, margin_top=22)
    button.connect("clicked", copy)
    box.add(button)
    window.show_all()
    Gtk.main()


if __name__ == "__main__":
    main()

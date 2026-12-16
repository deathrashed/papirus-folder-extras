"""Install the bundled tray widget for the current Plasma user."""
import json
import shlex
import shutil
import subprocess
import zlib
from pathlib import Path
from tempfile import TemporaryDirectory

from .install_app import ROOT, data_home

ASSETS = ROOT / "assets/tray"
# Plasma caches loaded QML and native modules by URL for the life of the shell.
LEGACY_WIDGET = "net.local.papirusfolderextras.tray"
WIDGET = "net.local.papirusfolderextras.traystyle"
PLUGIN = "libpfetray.so"


def build_plugin(output):
    def run(*args):
        result = subprocess.run(args, text=True, capture_output=True, check=False)
        if result.returncode:
            raise ValueError("Building the tray widget requires Qt 6 Base and Declarative development files. "
                             + result.stderr[:350])
        return result.stdout.strip()

    with TemporaryDirectory() as temporary:
        moc = Path(run("pkg-config", "--variable=libexecdir", "Qt6Core")) / "moc"
        flags = shlex.split(run("pkg-config", "--cflags", "--libs", "Qt6Gui", "Qt6Qml"))
        source = ASSETS / "plugin.cpp"
        run(moc, *(arg for arg in flags if arg.startswith("-I")), source, "-o", Path(temporary) / "plugin.moc")
        run("c++", "-std=c++17", "-shared", "-fPIC", "-O2", "-I" + temporary, source, *flags, "-o", output)


def _style_path():
    return data_home() / "papirus-folder-extras/kde-style"


def kde_style():
    path = _style_path()
    return path.is_file() and not path.is_symlink()


def set_kde_style(on):
    path = _style_path()
    if on:
        configure(True)
        if not kde_style():
            path.touch(exist_ok=False)
    elif kde_style():
        path.unlink()
    return kde_style()


def install():
    target = data_home() / "plasma/plasmoids" / WIDGET
    if target.is_symlink() or not target.parent.resolve().is_relative_to(data_home().resolve()):
        raise ValueError("Cannot install into a linked Plasma package.")
    _style_path().parent.mkdir(parents=True, exist_ok=True)
    if target.exists():
        if (target / "metadata.json").read_bytes() != (ASSETS / "metadata.json").read_bytes():
            raise ValueError(f"Another widget already exists at {target}.")
        if not (target / "contents/ui/native" / PLUGIN).is_file():
            raise ValueError(f"Missing native component in {target}.")
        return target
    target.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=target.parent) as tmp:
        package = Path(tmp) / WIDGET
        ui = package / "contents/ui"
        native = ui / "native"
        native.mkdir(parents=True)
        shutil.copyfile(ASSETS / "metadata.json", package / "metadata.json")
        shutil.copyfile(ASSETS / "main.qml", ui / "main.qml")
        (native / "qmldir").write_text("module net.local.papirusfolderextras.traystyle.native\nplugin pfetray\n")
        bundled = ASSETS / (PLUGIN + ".z")
        if bundled.is_file():
            (native / PLUGIN).write_bytes(zlib.decompress(bundled.read_bytes()))
        else:
            build_plugin(native / PLUGIN)
        package.rename(target)
    return target


def _panels(action="read"):
    script = f"""
    var count = 0, active = 0;
    panels().forEach(function(panel) {{
        var widgets = panel.widgets();
        var ours = widgets.filter(w => w.type === "{WIDGET}" || w.type === "{LEGACY_WIDGET}");
        if ("{action}" === "disable") ours.forEach(w => w.remove());
        if (!widgets.some(w => w.type === "org.kde.plasma.systemtray")) return;
        count++;
        var current = ours.some(w => w.type === "{WIDGET}");
        if ("{action}" === "enable") {{
            if (!current) current = !!panel.addWidget("{WIDGET}");
            if (current) ours.filter(w => w.type === "{LEGACY_WIDGET}").forEach(w => w.remove());
        }}
        if (current || ("{action}" === "read" && ours.length)) active++;
    }});
    print(JSON.stringify([count, active]));
    """
    try:
        result = subprocess.run(
            ["busctl", "--user", "--json=short", "--timeout=5s", "--auto-start=no", "call",
             "org.kde.plasmashell", "/PlasmaShell", "org.kde.PlasmaShell", "evaluateScript", "s", script],
            text=True, capture_output=True, timeout=7, check=True)
        return json.loads(json.loads(result.stdout)["data"][0])
    except (OSError, subprocess.SubprocessError, ValueError, KeyError, IndexError) as error:
        raise ValueError("Could not access Plasma. Check that Plasma 6 and busctl are available.") from error


def enabled():
    try:
        count, active = _panels()
        return count > 0 and count == active
    except ValueError:
        return False


def configure(enable):
    if enable:
        if not _panels()[0]:
            raise ValueError("Add a System Tray to a Plasma panel first.")
        install()
    _panels("enable" if enable else "disable")
    count, active = _panels("verify" if enable else "read")
    if (enable and (not count or count != active)) or (not enable and active):
        raise ValueError("Plasma could not update every tray panel. Check the panel widgets and refresh.")
    return enable

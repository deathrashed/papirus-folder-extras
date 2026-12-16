<div align="center">

<p align="center"><img src="docs/images/hero.svg" width="100%" alt="Papirus Folder Extras. Yellow app icon surrounded by Ghostty, Claude, YouTube and Spotify folders."></p>

<p align="center"><strong>Turn SVGs into Papirus folder icons and build a matching icon theme for your Linux desktop.</strong></p>

<p align="center">
  <a href="#linux-download"><img src="docs/images/badge-linux.svg" height="28" alt="Linux"></a>
  <a href="#customisation"><img src="docs/images/badge-papirus.svg" height="28" alt="Papirus"></a>
  <a href="#tray-icons"><img src="docs/images/badge-plasma.svg" height="28" alt="Optional KDE Plasma tray integration"></a>
  <a href="#run-from-source"><img src="docs/images/badge-python.svg" height="28" alt="Python"></a>
  <a href="LICENSE"><img src="docs/images/badge-gpl.svg" height="28" alt="GPL 3.0"></a>
</p>

<p align="center"><a href="#linux-download"><b>Download</b></a> · <a href="#desktop-support">Desktop Support</a> · <a href="#first-folder">First Folder</a> · <a href="#customisation">Customisation</a> · <a href="#theme-tools">Theme Tools</a> · <a href="#commands">CLI</a> · <a href="#help">Help</a></p>

</div>

Search for a logo, import your own SVG or browse a local icon collection. Preview a whole set of folders, fine-tune each emblem and save them to a personal theme. You can also export individual SVGs without changing your desktop.

<p align="center"><img src="docs/images/installed.png" width="100%" alt="The Installed tab shows a grid of yellow Papirus folders with dark emblems, including Python, Docker and Spotify."></p>

<a name="quick-start"></a>
<a name="linux-download"></a>

## <img src="docs/images/download.svg" height="24" align="absmiddle" alt=""> Quick Start

**Linux x86-64 · [0.1.0rc1 pre-release](https://github.com/deathrashed/papirus-folder-extras/releases/tag/v0.1.0rc1)**

Install the [Papirus icon theme](https://github.com/PapirusDevelopmentTeam/papirus-icon-theme#third-party-packages) from your distribution first. The downloads include Python and Qt. Run the app as your regular user.

| Download | Choose This If You Want |
| --- | --- |
| [**AppImage**](https://github.com/deathrashed/papirus-folder-extras/releases/download/v0.1.0rc1/papirus-folder-extras-0.1.0rc1-linux-x86_64.AppImage) | One portable file with all features, including optional Plasma tray controls. |
| [**Flatpak**](https://github.com/deathrashed/papirus-folder-extras/releases/download/v0.1.0rc1/papirus-folder-extras-0.1.0rc1-linux-x86_64.flatpak) | A sandboxed theme editor with an application menu entry. The Tray tab is disabled. |
| [**Linux Archive**](https://github.com/deathrashed/papirus-folder-extras/releases/download/v0.1.0rc1/papirus-folder-extras-0.1.0rc1-linux-x86_64.tar.gz) | The standalone executable, documentation and licences. Works without FUSE. |

### Download With curl

From an empty directory, download the AppImage and verify its [SHA-256 checksum](https://github.com/deathrashed/papirus-folder-extras/releases/download/v0.1.0rc1/SHA256SUMS) before launching it.

```sh
release=https://github.com/deathrashed/papirus-folder-extras/releases/download/v0.1.0rc1
file=papirus-folder-extras-0.1.0rc1-linux-x86_64.AppImage
curl -fL "$release/$file" -o "$file" &&
curl -fsSL "$release/SHA256SUMS" | grep -F "  $file" | sha256sum --check - &&
chmod +x "$file" && "./$file"
```

<details>
<summary><b>Install the Flatpak</b></summary>

Install [Flatpak](https://flatpak.org/setup/) and enable Flathub for the GNOME 51 runtime. You can use this runtime on other desktops. The app comes directly from GitHub.

```sh
release=https://github.com/deathrashed/papirus-folder-extras/releases/download/v0.1.0rc1
file=papirus-folder-extras-0.1.0rc1-linux-x86_64.flatpak
curl -fL "$release/$file" -o "$file" &&
curl -fsSL "$release/SHA256SUMS" | grep -F "  $file" | sha256sum --check - &&
flatpak install --user --bundle "./$file" &&
flatpak run io.github.deathrashed.PapirusFolderExtras
```

The app can write to your user icon directory and uses the network for Iconify. Imported artwork and settings stay in the sandbox. Use the file chooser to grant access to other files. If your desktop portal limits folder access, use the AppImage to apply an icon directly.

</details>

<details>
<summary><b>Extract the Linux Archive</b></summary>

After downloading the archive and checking it against the release checksums, run these commands from your download directory.

```sh
tar -xzf papirus-folder-extras-0.1.0rc1-linux-x86_64.tar.gz
cd papirus-folder-extras-0.1.0rc1-linux-x86_64
./papirus-folder-extras
```

</details>

<details>
<summary><b>Add the App to Your Application Menu</b></summary>

Keep the AppImage or extracted executable in a permanent location. Run it with `--install-desktop` to register that path and the app icon for your user. For example, after downloading the AppImage and making it executable, run the following command.

```sh
./papirus-folder-extras-0.1.0rc1-linux-x86_64.AppImage --install-desktop
```

Search for **Papirus Folder Extras** in your launcher. Flatpak handles registration automatically.

</details>

<a name="desktop-support"></a>

## <img src="docs/images/package.svg" height="24" align="absmiddle" alt=""> Desktop Support

Papirus Folder Extras creates Linux icon themes. **KDE Plasma is optional.** You can use the themes on desktops that support Papirus, including Xfce, GNOME, Cinnamon, MATE and Plasma. The app has been tested on Fedora KDE Plasma with Wayland.

| Feature | What You Need |
| --- | --- |
| Create and export folders | An installed Papirus-compatible theme. Choose **Base Theme** manually if **Desktop** detects the wrong one. |
| Create a complete theme | Papirus Dark or Light installed and about 220 MiB of free space per theme. Select the result in your desktop’s icon settings. |
| Apply an icon to one folder | A file manager that reads the `Icon` entry in `.directory`. Other file managers may offer their own custom icon picker. |
| Dynamic tray icons and KDE Style | Plasma 6, `busctl` and the AppImage, Linux archive or [source install](#run-from-source). |

<a name="first-folder"></a>

## <img src="docs/images/rocket.svg" height="24" align="absmiddle" alt=""> First Folder

Give a Python project its own icon without changing the system theme.

1. In **Catalogue**, choose **Search all**, search for `Python` and tick an emblem. To work offline, choose **Import SVG…**.
2. Choose **Single**. To match the screenshots, set **Face** to `#FFDA21`, **Tab** to `#A07E00` and **Emblem** to `#302713`.
3. Click **Save as New Theme…**, enter `Solar Gold` and choose **Dark** or **Light**. If you already have a writable user theme, select it under **Install Target** and click **Add Icons** instead.
4. Select **Papirus Solar Gold** in your desktop’s icon settings. On [Xfce](https://docs.xfce.org/xfce/xfce4-settings/appearance), open **Appearance → Icons**. On Plasma, open **System Settings → Colours & Themes → Icons**.
5. In **Installed**, select your theme and the Python icon. Click **Apply to Folder…** or drop a local folder onto the icon.

**Add Icons** saves artwork in a theme. **Apply to Folder** updates that folder’s hidden `.directory` file and leaves the folder and its contents in place.

<a name="customisation"></a>

## <img src="docs/images/palette.svg" height="24" align="absmiddle" alt=""> Customisation

Use **Grid** to compare designs across several folders. Switch to **Single** to fine-tune one emblem. Each keeps its own adjustments while you browse.

| To change | Control |
| --- | --- |
| Folder shape | **Default** centres the emblem. **Dark Paper** darkens the sheet behind it. **Alternative** puts it in the lower right. **Minimal** gives it more room. |
| Colours | Choose a preset or edit **Face**, **Tab** and **Emblem**. **Monochrome** appears for coloured artwork. |
| Size and position | Expand **Placement**. Use **Fit** to ignore transparent padding, then adjust **Zoom**, **X**, **Y** or **Rotate**. **Reset** restores this emblem. |
| Icon name | Click the name below the preview. Clear it and press <kbd>Enter</kbd> to restore the original. |
| Small icons | At 16×16, the theme shows just the emblem. For older installs, select icons in **Installed** and click **Add 16×16**. |
| Saved icons | In **Installed**, choose **Edit**, **Rename**, **Duplicate** or **Remove**. **Match Emblem Colour** applies the selected theme’s ink to older icons. |

<p align="center"><img src="docs/images/placement.png" width="100%" alt="Python at 115% zoom with Placement expanded in the yellow Papirus Folder Extras theme."></p>

<details>
<summary><img src="docs/images/sliders-horizontal.svg" height="14" align="absmiddle" alt=""> <b>Catalogues and Filters</b></summary>

**Import SVG…** copies artwork into **My SVGs**. For a local collection, select its catalogue and click **Open…**. The [user guide](docs/usage.md#open-a-local-catalogue) lists the folders for Lobe Icons, theSVG, Simple Icons, Dashboard Icons and Iconify collections.

**Dark** and **Light** match named variants. **Color** finds colour variants and coloured artwork. Switch back to **All variants** if an emblem disappears.

</details>

> [!NOTE]
> **Search all** sends your search text to Iconify. Choose **My SVGs** or a local catalogue to keep searches on your computer.

<a name="theme-tools"></a>

## <img src="docs/images/folders.svg" height="24" align="absmiddle" alt=""> Theme Tools

### System Icons

A [complete theme](docs/usage.md#create-a-complete-theme) includes the installed Papirus variant’s applications, devices, file types and HiDPI icons. Allow about 220 MiB per theme. Home and Desktop follow your folder colours. Custom empty and full Trash icons from the base theme keep their own colours.

Open **System** to replace a place, drive or application icon. Choose a user theme, select an icon and search for a replacement or open an SVG. Compare both previews before you click **Apply Icon**. **Reset** restores the original.

<p align="center"><img src="docs/images/system.png" width="100%" alt="System compares the current Home icon with a Python folder in the yellow Papirus Folder Extras theme."></p>

### Tray Icons

In the AppImage, archive or source build, open **Tray** while the apps you want to customise are running. Click **Refresh** to see their current icons. Plasma 6 and `busctl` are required.

- To **match the panel**, click **Enable Tray…** and tick **KDE Style**. This option is off by default. The bundled widget follows the panel’s light or dark text colour and lets Plasma show separate alerts and named badges. It keeps complex artwork in colour when needed. You can close Papirus Folder Extras.
- To **customise a changing icon**, set a messenger’s idle icon, wait for an unread message, then click **Refresh** and set the unread icon. Named icons use the active theme. For file and embedded icons, enable the widget and choose **This Image** for each state. **All States** can hide new badges or progress changes.
- To **restore the previous appearance**, clear **KDE Style**. Your saved replacements stay in place. **Disable Tray…** removes the widget from your panels and keeps your rules.

The widget works without Panel Colorizer. Source installs need [Qt development files](docs/building.md#building-and-testing) the first time you enable it. See the [tray guide](docs/usage.md#tray-icons) for rule priority, reset instructions and limits on badges drawn into the icon itself.

### Theme Health and Export

In **Themes**, use **Check Health** to find broken links, damaged SVGs and missing sizes. **Repair…** and **Update…** rebuild app-created themes from installed Papirus and back up the previous copy. **Export…** saves a complete `.tar.gz` archive without local tray rules or caches. See [Theme Health and Export](docs/usage.md#theme-health-and-export).

<a name="commands"></a>

## <img src="docs/images/terminal.svg" height="24" align="absmiddle" alt=""> Commands

Export SVGs without changing your desktop theme. With Papirus Dark installed, put your own `python.svg` in a `logos` directory next to the AppImage and run the following command.

```sh
./papirus-folder-extras-0.1.0rc1-linux-x86_64.AppImage --generate --custom-icons ./logos --output ./out
```

Open `out/48x48/places/folder-extra-custom-python.svg` to see the result. Use `--generate --help` for all options. The [command guide](docs/usage.md#generate-icons-from-the-terminal) covers other base themes, colours and installation checks.

<a name="help"></a>

## <img src="docs/images/wrench.svg" height="24" align="absmiddle" alt=""> Help

| Problem | What to Try |
| --- | --- |
| **Add Icons** is unavailable | Tick an emblem and choose a writable user theme. Use **Save as New Theme…** if your only theme is system-wide. |
| A new theme is missing | Reopen your desktop’s icon settings. Themes are saved in `$XDG_DATA_HOME/icons`, usually `~/.local/share/icons`. Check **Themes → Check Health**. |
| A folder still looks unchanged | Refresh the file manager. If it ignores `.directory`, [export the SVG](#commands) and use its own icon picker if available. |
| The AppImage cannot mount | Run it with `--appimage-extract-and-run` or use the Linux archive. |

### Updates and Removal

Download a newer build from [Releases](https://github.com/deathrashed/papirus-folder-extras/releases). Replace the AppImage or executable and run `--install-desktop` again if its path changed. For a sideloaded Flatpak, uninstall the previous build without deleting its data, then install the new bundle.

If you enabled the Plasma widget, choose **Tray → Disable Tray…** before removing the app. Delete the AppImage or extracted directory, or run `flatpak uninstall --user io.github.deathrashed.PapirusFolderExtras`. For a manually registered launcher, remove `applications/net.local.papirus-folder-extras.desktop` and `icons/hicolor/scalable/apps/net.local.papirus-folder-extras.svg` under your user data directory.

Your themes and folder assignments remain. Switch to another theme before deleting a custom one. Folders that reference removed icons may need a new assignment.

### Report a Problem

Check the [user guide](docs/usage.md) or [open an issue](https://github.com/deathrashed/papirus-folder-extras/issues). Include the app version, package format, distribution, desktop, file manager and the steps to reproduce the problem. Remove private paths from logs and screenshots.

<a name="development"></a>
<a name="run-from-source"></a>

## <img src="docs/images/hammer.svg" height="24" align="absmiddle" alt=""> Run From Source

With Git and [uv](https://docs.astral.sh/uv/) installed, run the following commands.

```sh
git clone https://github.com/deathrashed/papirus-folder-extras.git
cd papirus-folder-extras
uv run --locked --python 3.12 python -m papirus_folder_extras
```

With Python 3.10+ and PySide6 Essentials 6.10+ installed, use `python3 gui.py`. The standalone generator needs only Python and the theme files. Try `python3 generate.py --help`.

Contributions are welcome. See [Building and Testing](docs/building.md) for dependencies, tests and local builds.

<details>
<summary><b>Repository Structure</b></summary>

```text
papirus-folder-extras/
├── papirus_folder_extras/   # Desktop app, generator and Plasma widget
├── packaging/               # Desktop entry and AppStream metadata
├── scripts/                 # Builds, package checks and screenshots
├── tests/                   # GUI, generator and installer tests
└── docs/                    # User guide, build instructions and glossary
```

</details>

<a name="credits-and-licence"></a>
<a name="license"></a>

## <img src="docs/images/scale.svg" height="24" align="absmiddle" alt=""> Credits and Licence

See the [third-party notices](NOTICE.md) for folder designs, artwork and runtime credits.

<div align="center">

[**GNU General Public License v3.0 only**](LICENSE)

<a href="LICENSE"><img src="docs/images/gpl.svg" alt="GNU GPL licence" width="180"></a>

</div>

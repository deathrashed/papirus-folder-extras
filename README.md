<div align="center">

<p align="center"><img src="docs/images/hero.svg" width="100%" alt="Papirus Folder Extras. Yellow app icon surrounded by Ghostty, Claude, YouTube and Spotify folders."></p>

<p align="center"><strong>Create custom folders, build complete Papirus themes and style your KDE Plasma tray.</strong></p>

<p align="center">
  <a href="#linux-download"><img src="docs/images/badge-linux.svg" height="28" alt="Linux"></a>
  <a href="#first-folder"><img src="docs/images/badge-plasma.svg" height="28" alt="KDE Plasma"></a>
  <a href="LICENSE"><img src="docs/images/badge-gpl.svg" height="28" alt="GPL 3.0"></a>
  <a href="#run-from-source"><img src="docs/images/badge-python.svg" height="28" alt="Python"></a>
  <a href="#customisation"><img src="docs/images/badge-papirus.svg" height="28" alt="Papirus"></a>
</p>

<p align="center"><a href="#quick-start">Quick Start</a> | <a href="#first-folder">First Folder</a> | <a href="#customisation">Customisation</a> | <a href="#theme-tools">Theme Tools</a> | <a href="#tray-icons">Tray Icons</a> | <a href="#commands">Commands</a> | <a href="#development">Development</a></p>

</div>

<a name="quick-start"></a>

## <img src="docs/images/rocket.svg" height="24" align="absmiddle" alt=""> Quick Start

**Pre-release 0.1.0rc1** · Tested on Fedora KDE Plasma with Wayland.

Install the [Papirus icon theme](https://github.com/PapirusDevelopmentTeam/papirus-icon-theme) from your distribution. You can use an existing Papirus-compatible theme or create your own from Papirus Dark or Light.

[Download the Linux build](#linux-download) or run from source with Git and [uv](https://docs.astral.sh/uv/).

```sh
git clone https://github.com/deathrashed/papirus-folder-extras.git
cd papirus-folder-extras
uv run --locked --python 3.12 python -m papirus_folder_extras
```

<a name="linux-download"></a>

### <img src="docs/images/download.svg" height="20" align="absmiddle" alt=""> Linux Download

The Linux x86-64 build includes Python, Qt and the Plasma 6 tray widget.

1. Sign in to GitHub and open the latest successful [Linux Build](https://github.com/deathrashed/papirus-folder-extras/actions/workflows/linux.yml) on `main`.
2. Under **Artifacts**, download `papirus-folder-extras-linux-x86_64` and unzip it.
3. Open a terminal in the unzipped directory and run these commands.

```sh
sha256sum --check SHA256SUMS
tar -xzf papirus-folder-extras-*-linux-x86_64.tar.gz
cd papirus-folder-extras-*-linux-x86_64
./papirus-folder-extras
```

Build artifacts expire. You can also [run from source](#run-from-source) or [build the executable](#development).

<details>
<summary><img src="docs/images/package.svg" height="14" align="absmiddle" alt=""> <b>KDE Application Menu</b></summary>

These commands copy the executable to your home directory and register it with KDE. They replace any previous copy at that path and your existing Papirus Folder Extras launcher.

```sh
install -Dm755 papirus-folder-extras "$HOME/.local/bin/papirus-folder-extras"
"$HOME/.local/bin/papirus-folder-extras" --install-desktop
```

Search for **Papirus Folder Extras** in KRunner or the application menu.

</details>

<a name="first-folder"></a>

## <img src="docs/images/folder-open.svg" height="24" align="absmiddle" alt=""> First Folder

Give a Python project its own folder icon.

1. In **Catalogue**, choose **Search all**, type `Python` and tick an emblem. To work offline, use **Import SVG…** or [open a local catalogue](docs/usage.md#open-a-local-catalogue).
2. Choose **Single** to preview the result. For the yellow theme shown below, set **Face** to `#FFDA21`, **Tab** to `#A07E00` and **Emblem** to `#302713`.
3. Choose how to save your icons.
   - For an **existing theme**, select a writable user theme under **Install Target** and click **Add Icons**.
   - For a **new theme**, click **Save as New Theme…**, enter `Solar Gold` and choose **Dark** or **Light**. Select **Papirus Solar Gold** in **System Settings → Colours & Themes → Icons** and click **Apply**.
4. Open **Installed** and select the theme you saved to. Drag the project folder from your file manager onto the Python icon, or select the icon and click **Apply to Folder…**.

<p align="center"><img src="docs/images/installed.png" width="100%" alt="The Installed tab shows the saved SVGs in a folder grid, with Apply to Folder below the list."></p>

**Add Icons** saves artwork in your theme. **Apply to Folder** changes the icon setting in one folder’s hidden `.directory` file. File managers that read this setting show the new icon. Your project stays where it is.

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

Open **Tray** while the apps you want to customise are running. Click **Refresh** to see their current icons. Plasma 6 and `busctl` are required.

- To **match the panel**, click **Enable Tray…** and tick **KDE Style**. This option is off by default. The bundled widget follows the panel’s light or dark text colour and lets Plasma show separate alerts and named badges. It keeps complex artwork in colour when needed. You can close Papirus Folder Extras.
- To **customise a changing icon**, set a messenger’s idle icon, wait for an unread message, then click **Refresh** and set the unread icon. Named icons use the active theme. For file and embedded icons, enable the widget and choose **This Image** for each state. **All States** can hide new badges or progress changes.
- To **restore the previous appearance**, clear **KDE Style**. Your saved replacements stay in place. **Disable Tray…** removes the widget from your panels and keeps your rules.

The widget works without Panel Colorizer. Source installs need [Qt development files](docs/building.md#building-and-testing) the first time you enable it. See the [tray guide](docs/usage.md#tray-icons) for rule priority, reset instructions and limits on badges drawn into the icon itself.

### Theme Health and Export

In **Themes**, use **Check Health** to find broken links, damaged SVGs and missing sizes. **Repair…** and **Update…** rebuild app-created themes from installed Papirus and back up the previous copy. **Export…** saves a complete `.tar.gz` archive without local tray rules or caches. See [Theme Health and Export](docs/usage.md#theme-health-and-export).

<a name="commands"></a>

## <img src="docs/images/terminal.svg" height="24" align="absmiddle" alt=""> Commands

Export SVGs without changing your desktop theme. With Papirus Dark installed, put your own `python.svg` in a `logos` directory next to the extracted executable and run the following command.

```sh
./papirus-folder-extras --generate --custom-icons ./logos --output ./out
```

Open `out/48x48/places/folder-extra-custom-python.svg` to see the result. Use `--generate --help` for all options. The [command guide](docs/usage.md#generate-icons-from-the-terminal) covers other base themes, colours and installation checks.

<a name="run-from-source"></a>

### <img src="docs/images/wrench.svg" height="20" align="absmiddle" alt=""> Run From Source

With Python 3.10+ and PySide6 Essentials 6.10+ already installed, run `python3 gui.py`. Use `python3 install_app.py` to register this checkout in KDE. Keep the checkout in place while you use that launcher.

The generator runs without Qt. From the checkout, point it at a directory of SVGs.

```sh
python3 generate.py --custom-icons ./logos --output ./out
```

<a name="development"></a>

## <img src="docs/images/hammer.svg" height="24" align="absmiddle" alt=""> Development

Install [the build dependencies](docs/building.md#building-and-testing) and use uv to build the Linux x86-64 executable, release archive, source archive and Python wheel. The build runs the tests and checks the executable in a temporary profile.

```sh
./scripts/build-release.sh
(cd dist && sha256sum --check SHA256SUMS)
```

<details>
<summary><img src="docs/images/folders.svg" height="14" align="absmiddle" alt=""> <b>Repository Structure</b></summary>

```text
papirus-folder-extras/
├── papirus_folder_extras/   # Desktop app and SVG generator
│   └── assets/              # App icon, folder templates and Qt styling
├── tests/                   # GUI, installer and generator tests
├── scripts/                 # Builds, checks and screenshots
└── docs/                    # User guide and build instructions
```

See [Building and Testing](docs/building.md) for the test command, screenshot instructions and release checklist.

</details>

<a name="credits-and-licence"></a>
<a name="license"></a>

## <img src="docs/images/scale.svg" height="24" align="absmiddle" alt=""> Credits and Licence

See the [third-party notices](NOTICE.md) for folder designs, artwork and runtime credits.

<div align="center">

[**GNU General Public License v3.0 only**](LICENSE)

<a href="LICENSE"><img src="docs/images/gpl.svg" alt="GNU GPL licence" width="180"></a>

</div>

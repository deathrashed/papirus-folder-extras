# Using Papirus Folder Extras

## Choose and Install Icons

1. Choose **Search all** to search every available local catalogue and send the query to Iconify. Local results stay available if Iconify is offline. Choose a single local catalogue for offline browsing. **Iconify · Search all** searches just [Iconify](https://iconify.design/docs/api/search.html) and accepts scoped names such as `tabler:server`. **More Results** expands the online search.
2. Highlight a row to preview it. **Dark** and **Light** filter by the variant names supplied by each project. **Color** includes named colour variants, local SVGs with non-grey hex colours in fills, strokes or gradients, and online sets marked as coloured. **All variants** also shows monochrome and unlabelled artwork. A filter can be empty when the source has no matching variant.
3. Check icons across searches. **Search all** lets you install results from different catalogues together. **Select Results** checks visible matches. **Select All**, where offered, includes hidden rows too. **Clear** also clears checks from previous searches in that view.
4. Under **Folder Colours**, choose a **Base Theme** and **Design**. **Desktop** reads the icon theme from KDE settings or Qt. If the preview uses the wrong theme, select a specific **Base Theme**. Changing the base theme loads its design and palette. Switching designs keeps the colours. All designs work with a standard Papirus base. You can also choose a preset, edit the three `#RRGGBB` fields or preview **KDE accent**.
5. Expand **Placement** below **Folder Preview**. Drag the sliders or type values for **Zoom**, **X**, **Y** and **Rotate**. Positive X moves right, positive Y moves down, and positive angles rotate clockwise around the emblem. Each emblem keeps its own settings while the app is open. **Reset** restores only the highlighted emblem to the current design’s default placement.
6. Select a writable user theme under **Install Target** and click **Add Icons**. The app preserves stock artwork and adds any missing 16×16 Places entries to the theme index.
7. To create a separate theme, click **Save as New Theme…**. You can save with the current colours and no checked icons.

### Create a Complete Theme

1. Choose **Base Theme** for the folder design, colours and any previously saved emblems. You can use an older folder-only theme here.
2. Click **Save as New Theme…** and enter a name such as `Solar Gold`. The app adds the prefix once and uses **Papirus Solar Gold** for both the directory and the theme name.
3. Pick **Dark** for dark desktop backgrounds or **Light** for light ones. This selects the installed Papirus variant for toolbar, panel and small icons. **Dark Paper** only changes the sheet inside the folder.
4. Click **Save**. Select the theme in your desktop’s icon settings. On Xfce, use **Appearance → Icons**. On Plasma, use **System Settings → Colours & Themes → Icons** and click **Apply**. Reopen the settings window if the list is stale.

The app copies the chosen Papirus variant into `${XDG_DATA_HOME:-$HOME/.local/share}/icons/` and includes your checked icons. It keeps applications, file types, devices, actions, symbolic icons, HiDPI sizes and all other directories supplied by that variant. The copy includes artwork normally shared with Papirus. It keeps the variant’s Breeze and hicolor fallbacks for missing icons.

If your base theme supplies custom empty and full Trash icons in `scalable/places`, the app copies them into the new theme at every regular Places size. It also checks inherited themes for these icons. Trash keeps its original colours. Symbolic icons and the Empty Trash toolbar action follow the chosen Dark or Light variant.

Allow about 220 MiB per theme, depending on the installed Papirus version. Existing themes and the active desktop setting stay unchanged. To pick up a later Papirus release, install the update and use **Themes → Update…**.

### System Icons

Home and Desktop use the saved folder palette. The small 16×16 icons follow the desktop text colour. If an older folder overlay inherits differently coloured Home or Desktop icons, run **Themes → Check Health**. **Repair…** expands an app-created overlay into a complete theme and saves a backup. An explicit System replacement takes priority until you click **Reset**.

Select a writable user theme in **System**. Choose **System Icons** for places and devices, or **Applications** for desktop launchers, including Flatpak and Steam entries that supply an icon name. Launchers with an absolute icon path are read-only. The app leaves launchers and application files untouched.

Search by icon name or select **Choose SVG…**. **Apply Icon** registers a scalable replacement under the theme’s `pfe/` directory. **Reset** removes the replacement. If the icon looks stale after you activate the theme, restart the affected app.

### Tray Icons

Tray controls require KDE Plasma 6 and the AppImage, Linux archive or a source install. The Flatpak keeps the Tray tab disabled.

Open **Tray** while the app is running. **Refresh** reads the current icons from Plasma over the session bus using `busctl`. The preview shows the app’s status. If the app advertises separate **Attention** or **Overlay** icons, they appear in their own rows. An embedded overlay is read-only.

For example, to customise a messenger with separate idle and unread icons, set its idle replacement, receive a message and click **Refresh**. Select the unread icon and apply a second replacement. Plasma switches icons as the app changes state. You can close Papirus Folder Extras.

- **Theme** replaces the exact icon name. Other names stay unchanged. Apps sharing that name share the replacement.
- **File** and **Embedded** default to **This Image** when a preview is available. Each different picture can have a separate replacement. **All States** matches the exact app name or title and acts as a fallback. This can hide new notifications or progress updates. Leave the fallback unset to keep unfamiliar states visible.
- To reset one image, show that state, click **Refresh**, select **This Image** and click **Reset**. To remove the fallback, reset **All States** separately.

For **File** and **Embedded** icons, click **Enable Tray…** and confirm. This adds a hidden Papirus Folder Extras widget to each Plasma 6 panel with a System Tray. It reads the rules in the active icon theme. Select that theme in **System Settings → Icons** to see your changes. If you previously imported rules into Panel Colorizer, disable its tray replacements to avoid two widgets changing the same icon.

**KDE Style** is off by default. Once the tray widget is enabled, tick the box beside the icon count to match third-party icons to the panel text colour. It applies to the panel and overflow on all tray panels, across icon themes. Native Plasma widgets keep their own styling. If you have the earlier widget, your first click upgrades the panel component and leaves its old files on disk.

Saved replacements take priority for normal states. When an app requests attention or supplies a named overlay, KDE Style lets Plasma show the original alert or badge. The widget also keeps colour accents and falls back to original artwork for complex multicolour images. Badges baked into a picture can be difficult to distinguish from the logo. Clear **KDE Style** to return to the previous appearance without losing your rules.

**Disable Tray…** removes the widget from the panels. It leaves the saved rules, named icon replacements and installed widget package in place. You can enable it again later.

The Linux executable includes the widget. Source and wheel installs need [Qt development files](building.md#building-and-testing) on first enable. The widget uses Plasma’s tray layout, which can change between releases. Animated progress indicators can produce a different image on every frame.

### Theme Health and Export

Select a base in **Themes**. **New Theme…** creates a complete Dark or Light theme with the base’s palette, folder design and saved icons. **Duplicate…** copies the selected theme under a new name, keeping an overlay as an overlay. **Refresh** detects themes added outside the app.

- **Check Health** checks registered directories, SVG structure, links and custom icon sizes. It also compares complete app-created themes with installed Papirus. Missing stock icons can indicate a newer installed version.
- **Repair…** and **Update…** both rebuild a writable app-created theme using the installed variant. Use Repair for damaged or missing files and Update after upgrading Papirus. Both keep recoverable custom folders, System and Tray replacements and local tray rules. Manual edits to stock icons may be replaced. The previous directory stays in `.pfe-backups/` beside your themes. Allow space for the new copy and each backup.
- **Export…** saves a theme archive under an unused filename. Folder overlays are expanded using installed Papirus. The archive includes the custom artwork and omits local tray rules and caches. To use it elsewhere, extract the top-level theme folder into `~/.local/share/icons/` and select it in your desktop’s icon settings.

### Folder Designs

| Design | Appearance |
| --- | --- |
| Default | Classic Papirus folder with a centred emblem |
| Dark Paper | Default folder with a charcoal (`#2C2C2C`) sheet behind the face |
| Alternative | Folded MX-style folder with a lower-right emblem, built in so you can use it without installing an MX theme |
| Minimal | Flat folder with a larger centred emblem |

Stock folders with a recognisable Papirus emblem use the new design. Other specialised artwork keeps its original shape.

### Browse Available Folders

Choose **Catalogue → Grid** to see the current design, colours and emblem placements on folders missing from **Install Target**. Use **Search all** with an empty search to browse all local catalogues. Enter a query to include online Iconify results. The grid renders thumbnails as they scroll into view.

Click a tile or press Space to check or uncheck it. The list and grid share their checks. **Select Grid** checks every filtered result, including those below the visible rows. Choose **Single** to adjust a folder or revisit an installed emblem.

In **Single**, coloured SVGs show a **Monochrome** checkbox beside **Placement**. Check it to use the **Emblem** colour for that icon in previews and installs. Uncheck it to restore the original colours. Each icon keeps its setting while the app is open. The source SVG stays unchanged.

### Fit an Emblem

Expand **Placement** and open **Fit**. The app measures the visible artwork at its current rotation and ignores transparent padding.

| Action | Result |
| --- | --- |
| Auto Centre | Centres the artwork at its current size |
| Fit to Area | Fits the entire emblem inside the design’s emblem area |
| Fit to Width | Matches the available width, even if the artwork extends above or below the area |
| Fit to Height | Matches the available height, even if the artwork extends beyond the sides |

Fitting preserves proportions and centres the result. **Zoom** adjusts the fitted size. Choose **Reset** to clear fitting and manual placement for this emblem.

### Name a Folder Icon

In **Catalogue → Single**, click the name below the folder and type a new one. Clear it and press Enter to restore the default. Each emblem keeps its own draft name while the app is open. Check the emblem to include it in an install.

For example, **Writing HQ** saves as `folder-writing-hq.svg` and appears as **Writing HQ** in the Installed grid. A different filename creates another icon. This leaves existing icons and directories on disk in place. The installer checks for conflicts before writing the batch.

### Small Icons

**Add Icons** and **Save as New Theme…** create a standalone emblem in `16x16/places/` under the same filename as the full folder. Themes with double-resolution directories also get `16x16@2x/places/`. These small SVGs use the theme’s text colour. The folder design and placement adjustments only affect larger sizes.

To update older icons, open **Installed**, select the icons in the list and click **Add 16×16**. Use Ctrl+A in the list to select all visible icons. The app uses each saved emblem and skips existing small files. You can do this without the original catalogue.

Size selection works when the file manager looks up an icon by name. A folder linked to a specific SVG file always uses that file.

### Manage Installed Icons

Open **Installed** and choose a **Theme**. The **Grid** in **Folder Preview** shows saved icons with their names. Search by name or filename to filter both the list and the grid. Select a folder and choose **Single** or press Enter to see the full preview of its saved SVG. Each name appears once across sizes. Switching back to **Catalogue** keeps the current search, checks and adjustments.

To assign an icon, drag one local folder from your file manager onto its icon in the **Installed** grid, list or **Single** preview. You can also right-click the icon and choose **Apply to Folder…**, or select it and use the button below the list.

The app updates the icon setting in the folder’s hidden `.directory` file. File managers that read the `Icon` entry in this file display the change. The folder stays where it is. For the active theme, the app saves the icon name. For another theme, it saves the full path to the selected SVG. If you rename or remove the icon, you may need to assign another one.

To repair older icons that kept a previous theme’s colour, select them and click **Match Emblem Colour**. This updates the saved emblem ink, including strokes and inherited fills, while keeping placement and other artwork colours. The standalone 16×16 emblems keep the text colour.

To change the installed artwork itself, select an icon in either view. Changes apply across the selected theme’s folder sizes.

- **Edit** changes the saved artwork without needing the original catalogue. Change the face or tab colour, adjust placement, or choose an emblem colour to make the artwork monochrome. **Restore Defaults** resets placement and uses the theme colours when available. Review the preview before saving.
- **Rename** changes the icon name and filename. Folders that refer to its old filename may need the icon assigned again.
- **Duplicate** opens a copy for editing and requires a new name. The original stays intact.
- **Remove** permanently deletes the selected icons after confirmation. Use Ctrl or Shift to select several. Only visible selections are included.

The app checks for conflicts before writing. Stock icons and symbolic links are protected. Older app icons with a separate emblem can be edited even when they have no recorded catalogue source.

### Open a Local Catalogue

Choose a local catalogue and use **Open…** to load a checkout or the directory listed below. For Iconify, open a collection JSON file.

| Catalogue | SVG directory inside the checkout |
| --- | --- |
| [Lobe Icons](https://github.com/lobehub/lobe-icons) | `packages/static-svg/icons/` or the static SVG package’s `icons/` |
| [theSVG](https://github.com/glincker/thesvg) | `public/icons/` with a subdirectory for each brand |
| [Simple Icons](https://github.com/simple-icons/simple-icons) | `icons/` |
| Dashboard Icons | `svg/` |

Use **Import SVG…** for your own artwork. The app copies it into **My SVGs**, positions it for the chosen design and scales it proportionally across the theme’s icon sizes. Select **Add Icons** to install it.

The app detects local catalogues under `${XDG_DATA_HOME:-$HOME/.local/share}/papirus-folder-extras/`. Lobe Icons and theSVG use `lobe-icons/` and `thesvg/` respectively. Simple Icons uses `simple-icons/icons/`, Dashboard Icons uses `dashboard-icons/svg/`, and the Iconify Lucide and Material Design options use `iconify/lucide/icons.json` and `iconify/mdi/icons.json`. Get files from the [Dashboard Icons project](https://github.com/homarr-labs/dashboard-icons) or [Iconify’s individual collection packages](https://iconify.design/docs/icons/json.html).

## Generate Icons From the Terminal

The examples use Python 3.10 or later and an installed Papirus theme. Run them from the source directory. Put your SVGs in a directory called `logos`. The first command uses `python.svg` and the second uses every SVG in that directory. With the Linux executable, replace `python3 generate.py` with `./papirus-folder-extras --generate`.

```sh
python3 generate.py --custom-icons ./logos --output ./out --select python
python3 generate.py --custom-icons ./logos --output ./out
```

The SVGs are grouped by theme directory, for example `out/48x48/places/folder-extra-custom-python.svg`. You can choose an exported SVG directly in a file manager that supports per-folder icons.

For Lobe Icons use the SVG filename without its extension. For theSVG, `python/default.svg` becomes `python` and `github/dark.svg` becomes `github-dark`. The generator detects the folder design from the base theme. Override it with `--design default`, `--design dark-paper`, `--design alternative` or `--design minimal`.

```sh
python3 generate.py --lobe-icons /path/to/lobe-icons --select claude-color openai --output ./lobe-out
python3 generate.py --thesvg /path/to/thesvg --select github-dark python --output ./thesvg-out
python3 generate.py --custom-icons ./logos --design alternative --fixed --select python --output ./mx-out
```

To save a complete theme from the terminal, choose `--theme-variant dark` or `--theme-variant light`. The destination must be unused.

```sh
python3 generate.py --base-theme /usr/share/icons/Papirus-Light \
  --save-theme "${XDG_DATA_HOME:-$HOME/.local/share}/icons/Papirus Solar Gold" \
  --theme-name "Solar Gold" --theme-variant light \
  --palette '#ffda21' '#a07e00' '#302713'
```

## Add Icons to Your Theme

Use an existing, writable user theme. Point `--base-theme` to that theme when you want its folder shape and fallback palette. This example uses a user theme called Papirus-Fedora-dark.

```sh
theme="${XDG_DATA_HOME:-$HOME/.local/share}/icons/Papirus-Fedora-dark"
python3 generate.py --custom-icons ./logos --base-theme "$theme" --install "$theme" --check
python3 generate.py --custom-icons ./logos --base-theme "$theme" --install "$theme"
```

The first command validates the inputs and plans the writes in memory. Installation can replace an icon previously generated from the same source. The generator stops if a name conflicts with existing stock artwork. The command prints the installed names. Open a new file-manager window if its icon picker still shows the previous cache.

Compatible KDE icon loaders can recolour the folder with the current accent. The emblems keep a single light colour by default. Choose `--ink dark` for lighter folder accents, or use `--fixed` to preserve the exact base palette. Dynamic mode recognizes the stock blue and Fedora blue bases.

## Build the Simple Icons Catalogue

Clone [Simple Icons](https://github.com/simple-icons/simple-icons) or unpack a release. Pass the path to its `icons` directory.

```sh
python3 generate.py --simple-icons /path/to/simple-icons/icons --output ./simple-icons-out
python3 generate.py --simple-icons /path/to/simple-icons/icons --output ./out --select rust fedora
```

Catalogue files use `folder-extra-<simple-icons-slug>.svg`. The generator works from your local checkout, so you can choose its release and select individual marks. Check each mark's terms before distributing generated icons. The Simple Icons project explains the distinction between its project licence and individual marks in its [disclaimer](https://github.com/simple-icons/simple-icons/blob/develop/DISCLAIMER.md).

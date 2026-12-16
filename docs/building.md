# Building and Testing

Use Linux x86-64 with [uv](https://docs.astral.sh/uv/), a Papirus theme and
the usual Qt desktop libraries. The release build uses Python 3.12 and the
dependencies pinned in `uv.lock`.

The tray widget runs in Plasma and uses the desktop’s Qt 6 libraries. Building the
Linux executable or enabling the widget from source requires a C++17 compiler,
pkg-config and the Qt 6 Base and Declarative development packages. On Fedora,
install `gcc-c++ pkgconf-pkg-config qt6-qtbase-devel qt6-qtdeclarative-devel`.
Build on the oldest supported Qt 6 version. A desktop with an older Qt minor
version may refuse to load the plugin. The native integration test also needs
the Qt 6 `qml` runner and Qt Quick.

## Run Tests

```sh
uv run --locked --python 3.12 --group release --no-install-project python -B -m unittest discover -s tests
```

The GUI tests run offscreen. They create temporary themes and use a local
HTTP fixture for online searches.

## README Screenshots

From the project root, regenerate the **Placement**, **Installed** and **System** screenshots with the release version of Qt and a local [Simple Icons](https://github.com/simple-icons/simple-icons) checkout.

```sh
uv run --locked --python 3.12 --group release python -m scripts.capture_readme /path/to/simple-icons/icons
```

The script uses the installed Papirus-Dark theme to build a yellow Papirus Folder Extras theme in a temporary
profile, installs sample icons and captures the app at double resolution.
Review all three PNGs in `docs/images/` before sharing them. The banner (`hero.svg`),
Lucide heading icons and white-framed badges live alongside the screenshots.

## Build a Release Candidate

```sh
./scripts/build-release.sh
(cd dist && sha256sum --check SHA256SUMS)
```

The script runs the tests, builds a single Linux executable, checks startup,
desktop registration and icon generation in an isolated profile, then creates
the downloads in `dist/`.

| File | Purpose |
| --- | --- |
| `papirus-folder-extras` | Executable for a local launch |
| `*-linux-x86_64.tar.gz` | Executable with instructions, credits and licences |
| `papirus_folder_extras-*.tar.gz` | Matching source with tests, lockfile and build scripts |
| `*.whl` | Installable Python package |
| `SHA256SUMS` | Checksums for the four files |

Set the version in `papirus_folder_extras/__init__.py` and run `uv lock` when
cutting a new version. Build from a clean checkout on the oldest desktop you
intend to support. Test the extracted binary on each target desktop, including
**Add Icons** in a disposable theme and **Apply to Folder** on a test folder.
Review the [notices](../NOTICE.md), individual artwork terms and bundled
runtime licences before publishing. Distribute the corresponding source with
the binary. The workflow builds downloadable artifacts without publishing a release.

## AppImage and Flatpak

After the release build, install Flatpak, squashfs-tools, desktop-file-utils, AppStream and curl. Use the GNOME 51 runtime for Qt Network’s Kerberos dependency. Run these commands with Flathub configured.

```sh
flatpak install flathub org.gnome.Platform//51
./scripts/package-linux.sh
```

The script checks the AppImage runtime against a pinned hash, adds the AppImage and Flatpak bundle to `dist/` and updates `SHA256SUMS`.

## Repository Layout

```text
papirus_folder_extras/     Python package, desktop UI and SVG generator
└── assets/                Folder templates, app icon and Qt styling
tests/                     Generator, desktop, installation and GUI tests
scripts/                   Linux builds, packaging and binary smoke checks
packaging/                 Desktop entry and AppStream metadata
docs/                      User guide, build instructions and glossary
licenses/                  Third-party licence texts
```

Keep new runtime files inside the package and include new asset types in
`pyproject.toml`. The generator uses the standard library and can run without
Qt. The three Python files at the repository root preserve existing checkout
launchers and command-line usage.

#!/usr/bin/env bash
# Package the tested release archive without rebuilding Python or Qt.
set -euo pipefail
cd "$(dirname "$0")/.."
[[ $(uname -sm) == 'Linux x86_64' ]] || { echo 'Build on Linux x86-64.' >&2; exit 1; }
id=io.github.deathrashed.PapirusFolderExtras
app=papirus-folder-extras
version=$(python3 -c 'from papirus_folder_extras import __version__; print(__version__)')
name=$app-$version-linux-x86_64
stage=$(mktemp -d)
trap 'rm -rf "$stage"' EXIT
desktop-file-validate "packaging/$id.desktop"
appstreamcli validate --no-net "packaging/$id.metainfo.xml"
(cd dist && sha256sum --check SHA256SUMS)
tar -xzf "dist/$name.tar.gz" -C "$stage"
prefix=$stage/AppDir/usr
install -Dm755 "$stage/$name/$app" "$prefix/bin/$app"
install -Dm644 "packaging/$id.desktop" "$prefix/share/applications/$id.desktop"
install -Dm644 "packaging/$id.metainfo.xml" "$prefix/share/metainfo/$id.metainfo.xml"
install -Dm644 papirus_folder_extras/assets/icon.svg "$prefix/share/icons/hicolor/scalable/apps/$id.svg"
mkdir -p "$prefix/share/doc/$id"
cp -r "$stage/$name"/{LICENSE,NOTICE.md,licenses} "$prefix/share/doc/$id/"
ln -s "usr/bin/$app" "$stage/AppDir/AppRun"
ln -s "usr/share/applications/$id.desktop" "$stage/AppDir/$id.desktop"
ln -s "usr/share/icons/hicolor/scalable/apps/$id.svg" "$stage/AppDir/$id.svg"
ln -s "$id.svg" "$stage/AppDir/.DirIcon"

# Pin the upstream type-2 runtime. A newer continuous build needs a reviewed hash.
runtime=${APPIMAGE_RUNTIME:-$stage/runtime}
if [[ -z ${APPIMAGE_RUNTIME:-} ]]; then
    curl -fLsS https://github.com/AppImage/type2-runtime/releases/download/continuous/runtime-x86_64 -o "$runtime"
fi
echo "617aa77314d57c8b8e4fae9c3f0b35af7b30d5529cb69e98f64f92510ed98a46  $runtime" | sha256sum -c -
mksquashfs "$stage/AppDir" "$stage/fs" -noappend -all-root -no-xattrs -no-progress -quiet
cat "$runtime" "$stage/fs" > "$stage/$name.AppImage"
chmod +x "$stage/$name.AppImage"
"$stage/$name.AppImage" --appimage-extract-and-run --version

# No compilation in the sandbox. Use the installed runtime to stage the binary.
flatpak build-init "$stage/build" "$id" org.gnome.Platform org.gnome.Platform 51
cp -r "$prefix"/{bin,share} "$stage/build/files/"
flatpak build-finish "$stage/build" --command="$app" --sdk=org.gnome.Sdk/x86_64/51 \
    --share=network --share=ipc --socket=wayland --socket=fallback-x11 --device=dri \
    --filesystem=xdg-data/icons:create --env=QT_QPA_PLATFORMTHEME=xdgdesktopportal
flatpak build-export "$stage/repo" "$stage/build" beta
flatpak build-bundle "$stage/repo" "$stage/$name.flatpak" "$id" beta \
    --runtime-repo=https://dl.flathub.org/repo/flathub.flatpakrepo
mv "$stage/$name.AppImage" "$stage/$name.flatpak" dist/
cd dist
sha256sum "$app" "$name.tar.gz" "papirus_folder_extras-$version.tar.gz" \
    "papirus_folder_extras-$version-py3-none-any.whl" "$name.AppImage" "$name.flatpak" > SHA256SUMS
sha256sum --check SHA256SUMS

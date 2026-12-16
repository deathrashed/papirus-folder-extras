"""Set a local folder's icon while preserving its other .directory settings."""
from PySide6.QtCore import QIODevice, QSaveFile, QUrl
from PySide6.QtDBus import QDBusConnection, QDBusMessage


def set_folder_icon(folder, icon):
    if not folder.is_absolute() or not folder.is_dir():
        raise ValueError("Choose an existing local folder.")
    if not icon or not icon.isprintable():
        raise ValueError("Invalid folder icon name.")
    path = folder / ".directory"
    if path.is_symlink() or (path.exists() and not path.is_file()):
        raise ValueError(f"Refusing to replace a link or special file: {path}")
    original = path.read_bytes() if path.exists() else b""
    newline = b"\r\n" if b"\r\n" in original else b"\n"
    value = icon.replace("\\", "\\\\").encode() + newline
    # Keep comments, key case and other groups byte-for-byte.
    lines = original.splitlines(keepends=True)
    header = b"[Desktop Entry]"
    section = next((i for i, line in enumerate(lines) if line.strip() == header), None)
    if section is None:
        if original and not original.endswith(b"\n"):
            lines.append(newline)
        section = len(lines)
        lines.append(header + newline)
    found = False
    for index in range(section + 1, len(lines)):
        line = lines[index].strip()
        if line.startswith(b"["):
            break
        key, sep, _ = line.partition(b"=")
        key = key.strip()
        if sep and key in (b"Icon", b"EmptyIcon"):
            lines[index] = key + b"=" + value
            found |= key == b"Icon"
    if not found:
        if not lines[section].endswith(b"\n"):
            lines[section] += newline
        lines.insert(section + 1, b"Icon=" + value)
    data = b"".join(lines)
    if data == original:
        return
    output = QSaveFile(str(path))
    if not output.open(QIODevice.OpenModeFlag.WriteOnly) or output.write(data) != len(data) or not output.commit():
        raise OSError(f"Could not save {path}: {output.errorString()}")
    message = QDBusMessage.createSignal("/", "org.kde.KDirNotify", "FilesChanged")
    message.setArguments([[QUrl.fromLocalFile(str(folder)).toString()]])
    QDBusConnection.sessionBus().send(message)

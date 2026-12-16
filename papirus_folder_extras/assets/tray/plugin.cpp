// SPDX-License-Identifier: GPL-3.0-only
#include <algorithm>
#include <QCryptographicHash>
#include <QDir>
#include <QFileSystemWatcher>
#include <QIcon>
#include <QPixmap>
#include <QImageReader>
#include <QJsonArray>
#include <QJsonDocument>
#include <QJsonObject>
#include <QQmlExtensionPlugin>
#include <QtQml/qqml.h>
#include <QRegularExpression>
#include <QSettings>
#include <QStandardPaths>
#include <QTimer>

class TrayRules : public QObject
{
    Q_OBJECT
    Q_PROPERTY(int revision READ revision NOTIFY changed)
    Q_PROPERTY(bool kdeStyle READ kdeStyle NOTIFY changed)

    QFileSystemWatcher files;
    bool style = false;
    QTimer debounce;
    QJsonArray rules;
    inline static const QRegularExpression validName{"^[A-Za-z0-9_][A-Za-z0-9_+.\\-]{0,199}$"};
    QString folder;
    int generation = 0;

    void reload()
    {
        if (!files.files().isEmpty()) files.removePaths(files.files());
        if (!files.directories().isEmpty()) files.removePaths(files.directories());
        const auto data = QStandardPaths::writableLocation(QStandardPaths::GenericDataLocation);
        files.addPath(data + "/papirus-folder-extras");
        const QFileInfo flag(data + "/papirus-folder-extras/kde-style");
        style = flag.isFile() && !flag.isSymLink();
        const auto config = QStandardPaths::writableLocation(QStandardPaths::GenericConfigLocation) + "/kdeglobals";
        files.addPath(config);
        const auto theme = QSettings(config, QSettings::IniFormat).value("Icons/Theme", QIcon::themeName()).toString();
        rules = {};
        folder.clear();
        if (!theme.isEmpty() && theme != "." && theme != ".." && !theme.contains('/')) {
            const QStringList roots = {data + "/icons",
                                       QDir::homePath() + "/.icons"};
            for (const auto &root : roots) {
                const auto path = root + "/" + theme;
                files.addPath(root);
                if (!QFileInfo::exists(path + "/index.theme")) continue;
                files.addPath(path);
                folder = path + "/pfe";
                QFile json(folder + "/tray.json");
                if (!QFileInfo(folder).isSymLink() && !QFileInfo(json).isSymLink()) {
                    files.addPath(folder);
                    files.addPath(json.fileName());
                    if (json.open(QIODevice::ReadOnly) && json.size() <= 4194304)
                        rules = QJsonDocument::fromJson(json.readAll()).array();
                }
                break;
            }
        }
        ++generation;
        emit changed();
    }

    static int chroma(QRgb pixel)
    {
        return std::max({qRed(pixel), qGreen(pixel), qBlue(pixel)}) - std::min({qRed(pixel), qGreen(pixel), qBlue(pixel)});
    }

    static QString fingerprint(QIcon icon, const QString &file)
    {
        QImage image;
        if (file.startsWith('/') && QFileInfo(file).isFile()) {
            QImageReader reader(file);
            if (reader.size().width() > 2048 || reader.size().height() > 2048) return {};
            image = reader.read().convertToFormat(QImage::Format_ARGB32_Premultiplied);
        } else {
            const auto sizes = icon.availableSizes();
            if (sizes.isEmpty()) return {};
            const auto size = sizes.first();
            if (size.width() > 2048 || size.height() > 2048) return {};
            image = icon.pixmap(size, 1.0).toImage();
        }
        if (image.isNull()) return {};
        image = image.convertToFormat(QImage::Format_ARGB32);
        const auto pixels = QByteArray::fromRawData(reinterpret_cast<const char *>(image.constBits()), image.sizeInBytes());
        return QString::fromLatin1(QCryptographicHash::hash(pixels, QCryptographicHash::Sha1).toHex());
    }

public:
    TrayRules()
    {
        debounce.setSingleShot(true);
        debounce.setInterval(100);
        connect(&files, &QFileSystemWatcher::fileChanged, this, [this] { debounce.start(); });
        connect(&files, &QFileSystemWatcher::directoryChanged, this, [this] { debounce.start(); });
        connect(&debounce, &QTimer::timeout, this, &TrayRules::reload);
        reload();
    }
    bool kdeStyle() const { return style; }

    Q_INVOKABLE QVariant styled(QIcon icon, const QString &name, QColor ink, int size) const
    {
        if (!style || !ink.isValid() || size < 1 || size > 256) return {};
        const bool symbolicName = name.endsWith("-symbolic");
        const bool pixmap = icon.name().isEmpty();
        if (validName.match(name).hasMatch()) {
            const QString base = symbolicName ? name.chopped(9) : name;
            if (!folder.isEmpty() && (QFileInfo::exists(folder + "/panel/" + name + ".svg")
                || (symbolicName && QFileInfo::exists(folder + "/panel/" + base + ".svg")))) return {};
            // KDE can resolve a symbolic state to the full-colour base icon. Keep composed pixmaps intact.
            const QString key = symbolicName ? name : name + "-symbolic";
            if (!pixmap && icon.name() != key) {
                const auto symbolic = QIcon::fromTheme(key);
                if (!symbolic.isNull() && symbolic.name() == key) {
                    icon = symbolic;
                } else {
                    const auto path = QStandardPaths::locate(QStandardPaths::GenericDataLocation,
                                                              "icons/hicolor/scalable/apps/" + key + ".svg");
                    if (!path.isEmpty()) icon = QIcon(path);
                }
            }
        }
        auto image = icon.pixmap(QSize(size, size), 1.0).toImage().convertToFormat(QImage::Format_ARGB32);
        if (image.isNull()) return {};
        auto *pixels = reinterpret_cast<QRgb *>(image.bits());
        const int count = image.width() * image.height();
        int low = 255, high = 0, solid = 0, coloured = 0, hue = -1;
        for (int i = 0; i < count; ++i) {
            const auto p = pixels[i];
            if (qAlpha(p) < 180) continue;
            ++solid;
            low = qMin(low, qGray(p));
            high = qMax(high, qGray(p));
            if (chroma(p) < 48) continue;
            const auto color = QColor::fromRgb(p);
            ++coloured;
            if (hue < 0) hue = color.hue();
            // Distinct hues may encode a badge or progress. Keep the original frame.
            const int delta = qAbs(color.hue() - hue);
            if (delta > 45 && delta < 315) return {};
        }
        if (!solid) return {};
        if (coloured && symbolicName && pixmap) return {};
        const bool accent = coloured && (coloured * 3 < solid || hue < 20 || hue > 335);
        // A plain alpha mask would turn a two-tone logo into a solid disc.
        const bool detail = !accent && high - low > 80;
        for (int i = 0; i < count; ++i) {
            const auto p = pixels[i];
            if (accent && chroma(p) >= 48) continue;
            int alpha = qAlpha(p);
            if (detail) alpha = alpha * qBound(0, qGray(p) - low, high - low) / (high - low);
            pixels[i] = qRgba(ink.red(), ink.green(), ink.blue(), alpha);
        }
        return QIcon(QPixmap::fromImage(image));
    }

    int revision() const { return generation; }

    Q_INVOKABLE QIcon artwork(const QString &path) const { return QIcon(path); }

    Q_INVOKABLE QString lookup(const QString &id, const QString &title, const QVariant &icon, const QString &name) const
    {
        QString fallback, digest;
        for (const auto &entry : rules) {
            const auto rule = entry.toObject();
            const auto app = rule["description"].toString();
            if (app.isEmpty() || (app != id && app != title) || !rule["enabled"].toBool()) continue;
            const auto key = rule["icon"].toString();
            if (!validName.match(key).hasMatch()) continue;
            const auto path = folder + "/panel/" + key + ".svg";
            if (QFileInfo(folder + "/panel").isSymLink() || QFileInfo(path).isSymLink() || !QFileInfo(path).isFile()) continue;
            const auto match = rule["match"].toString();
            if (match.startsWith('^') && match.endsWith('$')) {
                fallback = path;
            } else {
                if (digest.isEmpty()) digest = fingerprint(icon.value<QIcon>(), name);
                if (!digest.isEmpty() && digest == match) return path;
            }
        }
        return fallback;
    }
signals:
    void changed();
};

class TrayPlugin : public QQmlExtensionPlugin
{
    Q_OBJECT
    Q_PLUGIN_METADATA(IID QQmlExtensionInterface_iid)
public:
    void registerTypes(const char *uri) override { qmlRegisterType<TrayRules>(uri, 1, 0, "TrayRules"); }
};
#include "plugin.moc"

// SPDX-License-Identifier: GPL-3.0-only
pragma ComponentBehavior: Bound
import QtQuick
import org.kde.plasma.plasmoid
import org.kde.plasma.core as PlasmaCore
import org.kde.kirigami as Kirigami
import "native" as Native

PlasmoidItem {
    id: root
    Plasmoid.status: PlasmaCore.Types.HiddenStatus
    preferredRepresentation: fullRepresentation
    fullRepresentation: Item {}

    property bool removed: false
    Plasmoid.onDestroyedChanged: (destroyed) => root.removed = destroyed
    Native.TrayRules { id: rules }

    // Each panel owns a separate tray, with one grid in its overflow popup.
    function findTray(node) {
        if (!node) return null
        if (node.visibleLayout && node.hiddenLayout && node.systemTrayState) return node
        for (const child of node.children) {
            const result = findTray(child)
            if (result) return result
        }
        return null
    }

    property Item tray
    Timer {
        interval: 1000
        running: !root.tray && !!root.Window.window
        repeat: true
        triggeredOnStart: true
        onTriggered: root.tray = root.findTray(root.Window.window?.contentItem)
    }

    Instantiator {
        model: root.tray ? [root.tray.visibleLayout, root.tray.hiddenLayout] : []
        delegate: Instantiator {
            required property var modelData
            model: modelData?.contentItem?.children ?? []
            delegate: Binding {
                // Let Plasma finish recycling delegates before overriding their bindings.
                property bool ready: false
                Component.onCompleted: Qt.callLater(activate)
                function activate() { ready = true }
                Component.onDestruction: when = false
                required property var modelData
                readonly property var row: modelData?.item
                readonly property var entry: row?.model?.itemType === "StatusNotifier" ? row.model : null
                target: entry ? row.iconContainer?.children[0] ?? null : null
                property: "source"
                readonly property var replacement: {
                    if (root.removed || !entry || !target || rules.revision < 1) return null
                    const alert = entry.status === PlasmaCore.Types.NeedsAttentionStatus
                    if (rules.kdeStyle && (alert || entry.OverlayIconName)) return null
                    const attention = alert && (entry.AttentionIcon || entry.AttentionIconName)
                    const original = attention ? entry.AttentionIcon : entry.Icon
                    const name = (attention ? entry.AttentionIconName : entry.IconName) || ""
                    const path = rules.lookup(entry.Id || "", entry.Title || entry.ToolTipTitle || "", original, name)
                    if (path) return rules.artwork(path)
                    if (!rules.kdeStyle || !original) return null
                    return rules.styled(original, name, target.Kirigami.Theme.textColor,
                                        Math.round(target.width * target.Screen.devicePixelRatio))
                }
                value: replacement || ""
                when: ready && !!target && !!replacement
                restoreMode: Binding.RestoreBindingOrValue
            }
        }
    }
}

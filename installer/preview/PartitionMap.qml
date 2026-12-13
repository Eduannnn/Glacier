import QtQuick
import QtQuick.Controls.Basic
import "Storage.js" as Storage

Column {
    id: map
    required property var parts
    signal selected(int index)
    property bool legend: true
    property int selectedIndex: -1
    property int barHeight: 9
    spacing: 10
    readonly property real total: parts.reduce((sum, part) => sum + part.mb, 0)
    readonly property real gap: Math.min(3, width / (3 * parts.length))
    // Reserve a few pixels for partitions smaller than a pixel at this scale.
    readonly property real minimum: Math.min(barHeight, width / (2 * parts.length))
    readonly property real remaining: width - minimum * parts.length - gap * (parts.length - 1)
    Row {
        width: parent.width
        spacing: map.gap
        Repeater {
            model: map.parts
            Rectangle {
                required property var modelData
                required property int index
                MouseArea {
                    anchors.fill: parent
                    enabled: !map.legend
                    cursorShape: Qt.PointingHandCursor
                    onClicked: map.selected(index)
                }
                height: map.barHeight
                width: map.minimum + map.remaining * modelData.mb / map.total
                radius: Math.min(height / 2, 5)
                color: modelData.color
                border.width: index === map.selectedIndex ? 2 : 0
                border.color: "#f2fbff"
            }
        }
    }
    ListView {
        width: parent.width
        height: 52
        clip: true
        orientation: ListView.Horizontal
        visible: map.legend
        ScrollBar.horizontal: ScrollBar {}
        model: map.parts
        delegate: Item {
                required property var modelData
                width: map.width / Math.min(3, map.parts.length)
                height: 43
                Row {
                    anchors.horizontalCenter: parent.horizontalCenter
                    spacing: 8
                    Rectangle {
                        width: 10
                        height: 10
                        radius: 5
                        color: modelData.color
                        y: 5
                    }
                    Column {
                        spacing: 3
                        width: Math.min(parent.parent.width - 23, Math.max(title.implicitWidth, detail.implicitWidth))
                        Copy {id: title; width: parent.width; horizontalAlignment: Text.AlignLeft; elide: Text.ElideRight; wrapMode: Text.NoWrap; text: modelData.name; heading: true; font.pixelSize: 14}
                        Copy {
                            id: detail; width: parent.width; horizontalAlignment: Text.AlignLeft; elide: Text.ElideRight; wrapMode: Text.NoWrap
                            font.pixelSize: 13
                            text: Storage.capacity(modelData.mb) + (modelData.format ? "  ·  " + modelData.format : "")
                        }
                    }
                }
        }
    }
}

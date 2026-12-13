import QtQuick
import QtQuick.Controls.Basic

AbstractButton {
    id: row
    property string note
    property url iconPath
    property bool selected
    property int iconSize: 64
    property bool lightBackdrop: false
    signal accepted()
    implicitHeight: 104
    Accessible.name: text + ". " + note
    onDoubleClicked: accepted()
    Keys.onReturnPressed: accepted()
    Keys.onEnterPressed: accepted()
    background: Rectangle {
        radius: 13
        color: row.selected ? "#394950" : row.hovered && row.enabled ? "#30363d" : "transparent"
        border.color: row.visualFocus ? "#d8faff" : row.selected ? "#668991" : "transparent"
        border.width: row.visualFocus ? 2 : 1
        Behavior on color {ColorAnimation {duration: 100}}
    }
    contentItem: Item {
        Rectangle {
            anchors.centerIn: icon
            width: 54
            height: 54
            radius: 13
            color: "#eaf3f6"
            visible: row.lightBackdrop
        }
        Image {
            id: icon
            anchors.left: parent.left
            anchors.leftMargin: 16 + (row.iconSize - width) / 2
            anchors.verticalCenter: parent.verticalCenter
            width: row.lightBackdrop ? 45 : row.iconSize
            height: width
            source: row.iconPath
            sourceSize.width: 192
            fillMode: Image.PreserveAspectFit
            mipmap: true
        }
        Column {
            anchors.left: icon.right
            anchors.leftMargin: 22 + (row.iconSize - icon.width) / 2
            anchors.right: parent.right
            anchors.rightMargin: 10
            anchors.verticalCenter: parent.verticalCenter
            spacing: 5
            Copy {
                width: parent.width
                horizontalAlignment: Text.AlignLeft
                text: row.text
                heading: true
                font.pixelSize: 19
            }
            Copy {
                width: parent.width
                horizontalAlignment: Text.AlignLeft
                text: row.note
                font.pixelSize: 14
                color: row.selected ? "#e0edf1" : "#c2cad2"
            }
        }
    }
}

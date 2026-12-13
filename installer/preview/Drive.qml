import QtQuick
import QtQuick.Controls.Basic
import "Storage.js" as Storage
AbstractButton {
    id: tile
    required property var disk
    property bool selected: false
    enabled: !disk.protectedMedia
    implicitWidth: 178
    implicitHeight: 182
    Accessible.name: disk.model + ", " + Storage.capacity(disk.mb) + ", " + disk.path
    background: Rectangle {
        radius: 14
        color: tile.selected ? "#37494f" : tile.hovered && tile.enabled ? "#343a41" : "#20242a"
        border.color: tile.selected || tile.visualFocus ? "#b9eff6" : "#414951"
        border.width: tile.visualFocus ? 3 : 1
    }
    contentItem: Column {
        topPadding: 8
        spacing: 5
        Image {
            anchors.horizontalCenter: parent.horizontalCenter
            source: tile.disk.media || tile.disk.external || tile.disk.system === "Glacier USB" ? "assets/usb.svg" : "assets/drive.svg"
            sourceSize.width: 192
            width: 66
            height: 66
            mipmap: true
        }
        Copy {width: parent.width - 10; x: 5; elide: Text.ElideRight; wrapMode: Text.NoWrap; text: tile.disk.model; heading: true; font.pixelSize: 15}
        Copy {width: parent.width; text: Storage.capacity(tile.disk.mb); font.pixelSize: 14}
        Copy {width: parent.width; text: "/dev/" + tile.disk.path; font.pixelSize: 13}
        Copy {
            width: parent.width
            text: tile.disk.system === "Glacier USB" ? "Installer USB · Locked" : tile.disk.system
            color: tile.enabled ? "#b9eff6" : "#c3cbd3"
            font.pixelSize: 13
        }
    }
}

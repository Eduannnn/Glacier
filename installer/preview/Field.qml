import QtQuick
import QtQuick.Controls.Basic
TextField {
    id: field
    implicitWidth: 305
    implicitHeight: 39
    font.family: "Inter"
    font.pixelSize: 15
    color: "#f3f7fa"
    placeholderTextColor: "#9ba7b2"
    leftPadding: 12
    selectByMouse: true
    background: Rectangle {
        radius: 8
        color: "#1a1e23"
        border.width: field.activeFocus ? 2 : 1
        border.color: field.activeFocus ? "#b9eff6" : "#505761"
    }
}

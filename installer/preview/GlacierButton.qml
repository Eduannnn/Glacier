import QtQuick
import QtQuick.Controls.Basic

Button {
    id: action
    property bool primary: false
    property bool danger: false
    property bool plain: false
    implicitHeight: 38
    implicitWidth: Math.max(98, label.implicitWidth + 36)
    opacity: enabled ? 1 : 0.45
    background: Rectangle {
        radius: 9
        color: {
            let base = action.danger ? "#ff9287" : action.primary ? "#b9eff6" : "#424850"
            if (action.plain && !action.hovered && !action.down) return "transparent"
            return action.down ? Qt.darker(base, 1.2) : action.hovered ? Qt.lighter(base, 1.12) : base
        }
        border.color: action.visualFocus ? "white" : "transparent"
        border.width: 2
    }
    contentItem: Text {
        id: label
        horizontalAlignment: Text.AlignHCenter
        verticalAlignment: Text.AlignVCenter
        text: action.text
        font.family: "Inter"
        font.pixelSize: 15
        font.weight: Font.DemiBold
        color: action.primary || action.danger ? "#14252f" : "#edf3fa"
    }
}

import QtQuick
import QtQuick.Controls.Basic

Popup {
    id: modal
    property string heading
    property string message
    property string action
    property bool danger: false
    signal confirmed()
    anchors.centerIn: parent
    width: 438
    height: contents.implicitHeight + 54
    padding: 27
    modal: true
    focus: true
    onOpened: cancel.forceActiveFocus(Qt.TabFocusReason)
    Overlay.modal: Rectangle {color: "#99080e16"}
    background: Card {color: "#30363e"}
    contentItem: Column {
        id: contents
        spacing: 18
        Copy {width: parent.width; text: modal.heading; heading: true; font.pixelSize: 23}
        Copy {width: parent.width; text: modal.message}
        Row {
            anchors.horizontalCenter: parent.horizontalCenter
            spacing: 12
            GlacierButton {id: cancel; text: "Cancel"; onClicked: modal.close()}
            GlacierButton {
                text: modal.action
                danger: modal.danger
                primary: !danger
                onClicked: {modal.close(); modal.confirmed()}
            }
        }
    }
}

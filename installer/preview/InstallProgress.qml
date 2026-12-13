import QtQuick
Rectangle {
    id: track
    property bool paused: false
    height: 7
    radius: 4
    clip: true
    color: "#4d5862"
    Accessible.role: Accessible.ProgressBar
    Rectangle {
        height: parent.height
        width: parent.width * 0.28
        x: parent.width * 0.28
        radius: 4
        color: "#b9eff6"
        SequentialAnimation on x {
            running: track.visible && !track.paused
            loops: Animation.Infinite
            NumberAnimation { from: 0; to: track.width * 0.72; duration: 1200; easing.type: Easing.InOutSine }
            NumberAnimation { to: 0; duration: 1200; easing.type: Easing.InOutSine }
        }
    }
}

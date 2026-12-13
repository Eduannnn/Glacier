import QtQuick

Rectangle {
    radius: 21
    color: "#262a30"
    border.color: "#52606a"
    border.width: 1
    Item {
        anchors.fill: parent
        z: -1
        Repeater {
            model: 10
            Rectangle {
                anchors.centerIn: parent
                anchors.verticalCenterOffset: 10
                width: parent.width + index * 4
                height: parent.height + index * 4
                radius: 21 + index * 2
                color: "#0a040912"
            }
        }
    }
}

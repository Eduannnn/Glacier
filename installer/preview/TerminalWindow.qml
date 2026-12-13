import QtQuick
import QtQuick.Window
import QtQuick.Controls.Basic
import "Storage.js" as Storage

Window {
    id: terminal
    objectName: "terminalWindow"
    required property Window host
    required property var disks
    signal dismissed()
    title: "Terminal"
    transientParent: host
    modality: Qt.WindowModal
    flags: Qt.Window | Qt.FramelessWindowHint
    color: "transparent"
    readonly property real zoom: host.factor
    readonly property real cornerRadius: 14 * zoom
    minimumWidth: Math.round(420 * zoom)
    minimumHeight: Math.round(220 * zoom)
    width: Math.round(818 * zoom)
    height: Math.round(468 * zoom)
    property string transcript: ""
    property string previous: ""
    readonly property string prompt: "glacier@live:~$ "
    function listDrives() {
        let output = "NAME          SIZE        TYPE   LABEL"
        for (const drive of disks) {
            output += "\n" + drive.path.padEnd(14) + Storage.capacity(drive.mb).padEnd(12) + "disk   " + drive.model
            for (const part of drive.parts) {
                if (part.number)
                    output += "\n  " + Storage.path(drive,part).slice(5).padEnd(12) +
                            Storage.capacity(part.mb).padEnd(12) + "part   " + part.name
            }
        }
        return output
    }
    function run(command) {
        input.clear()
        if (command === "exit") { dismissed(); return }
        if (command.length) previous = command
        if (command === "clear") { transcript = ""; return }
        let result = ""
        switch (command) {
        case "help": result = "Commands: lsblk, whoami, clear, help, exit"; break
        case "lsblk": result = listDrives(); break
        case "whoami": result = "glacier"; break
        case "": break
        default: result = "Unavailable in this preview. Type help to list commands."
        }
        transcript += prompt + command + "\n" + (result ? result + "\n" : "")
    }
    onVisibleChanged: {
        if (!visible) { if (host.visible) host.requestActivate(); return }
        x = host.x + Math.round((host.width - width) / 2)
        y = host.y + Math.round((host.height - height) / 2)
        input.clear()
        previous = ""
        transcript = "Glacier live session · Preview\nType help for sample commands.\n\n"
        if (host.capturing) run("lsblk")
        requestActivate()
        input.forceActiveFocus()
    }
    onClosing: event => { if (visible) { event.accepted = false; dismissed() } }
    Rectangle {
        Keys.onEscapePressed: terminal.dismissed()
        width: terminal.width / terminal.zoom
        height: terminal.height / terminal.zoom
        scale: terminal.zoom
        transformOrigin: Item.TopLeft
        radius: terminal.cornerRadius / terminal.zoom
        color: "#13171c"
        border.color: "#58636d"
        Rectangle {
            x: 1; y: 1
            width: parent.width - 2
            height: 46
            topLeftRadius: 13
            topRightRadius: 13
            color: "#2a3037"
            Image {
                x: 14; y: 10
                width: 26; height: 26
                source: "assets/terminal.svg"
                sourceSize.width: 64
            }
            Copy {anchors.centerIn: parent; text: "Terminal"; heading: true; font.pixelSize: 15}
            MouseArea {
                anchors.fill: parent
                anchors.rightMargin: 48
                property point origin
                onPressed: event => origin = mapToGlobal(event.x, event.y)
                onPositionChanged: event => {
                    const point = mapToGlobal(event.x, event.y)
                    terminal.x += point.x - origin.x
                    terminal.y += point.y - origin.y
                    origin = point
                }
            }
            GlacierButton {
                width: 34; height: 32
                anchors.right: parent.right
                anchors.rightMargin: 8
                anchors.verticalCenter: parent.verticalCenter
                text: "✕"
                Accessible.name: "Close Terminal"
                plain: true
                onClicked: terminal.dismissed()
            }
        }
        Flickable {

            id: scroll
            anchors.fill: parent
            anchors.margins: 18
            anchors.topMargin: 63
            contentHeight: history.height + input.height + 4
            boundsBehavior: Flickable.StopAtBounds
            clip: true
            onContentHeightChanged: contentY = Math.max(0, contentHeight - height)
            ScrollBar.vertical: ScrollBar {}
            TextEdit {
                id: history
                width: parent.width - 12
                readOnly: true
                selectByMouse: true
                textFormat: TextEdit.PlainText
                wrapMode: TextEdit.Wrap
                font.family: "IBM Plex Mono"
                font.pixelSize: 16
                color: "#d9e2eb"
                text: terminal.transcript.replace(/\n$/, "")
                height: text ? implicitHeight : 0
            }
            Row {
                y: history.height
                Text {
                    id: prefix
                    text: terminal.prompt
                    color: "#8fe2c8"
                    font: history.font
                }
                TextInput {
                    id: input
                    objectName: "command"
                    Accessible.name: "Sample command"
                    maximumLength: 128
                    width: scroll.width - prefix.width - 12
                    color: "white"
                    font: history.font
                    clip: true
                    focus: true
                    onAccepted: terminal.run(text.trim())
                    Keys.onUpPressed: { text = terminal.previous; cursorPosition = length }
                    Keys.onDownPressed: clear()
                    onTextChanged: scroll.contentY = Math.max(0, scroll.contentHeight - scroll.height)
                }
            }
            TapHandler {onTapped: input.forceActiveFocus()}
        }
        MouseArea {
            anchors.right: parent.right
            anchors.bottom: parent.bottom
            width: 24; height: 24
            cursorShape: Qt.SizeFDiagCursor
            property point offset
            onPressed: event => {
                const point = mapToGlobal(event.x, event.y)
                offset = Qt.point(terminal.width - point.x, terminal.height - point.y)
            }
            onPositionChanged: event => {
                const point = mapToGlobal(event.x, event.y)
                terminal.width = Math.max(terminal.minimumWidth, point.x + offset.x)
                terminal.height = Math.max(terminal.minimumHeight, point.y + offset.y)
            }
            Repeater {
                model: 2
                Rectangle {
                    color: "#85919e"
                    width: 13 - index * 6; height: 1.5
                    x: 5 + index * 6; y: 11 + index * 3
                    rotation: -45
                }
            }
        }
    }
}

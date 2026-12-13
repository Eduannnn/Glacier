import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Window
import "Storage.js" as Storage

Window {
    id: app
    title: "Glacier · Installer preview"
    color: "#0b151f"
    minimumWidth: 640
    minimumHeight: 480
    required property bool capturing
    required property bool failDemo
    property string page: "menu"
    property int chosen: 0
    property int mode: 0
    property int destination: -1
    readonly property var eligible: simulation.disks.map((drive, index) => drive.protectedMedia ? -1 : index).filter(index => index >= 0)
    property var disk: simulation.disks[Math.max(0, destination)]
    property string eraseText: ""
    property bool showLog: false
    readonly property bool toolDialog: page === "parted" && content.item !== null && content.item.editing === true
    readonly property bool busy: page === "installing"
    readonly property real factor: Math.min(width / 1060, height / 820, Math.max(0.82, height / 855))
    readonly property var tools: [
        ["Install/Repair Glacier", "Install a new copy of Glacier or repair an existing installation.", "glacier-icon"],
        ["Parted", "Manage, format and partition storage devices.", "drive"],
        ["Exit to KDE", "Exit the installer and enter the KDE Plasma desktop.", "plasma-logo-colorful"],
        ["Terminal", "Access the command line and advanced system utilities.", "terminal"]
    ]
    readonly property var sequence: ["menu", "welcome", "mode", "disks", "account", "review"]
    Simulation {
        id: simulation
        onFinished: success => {
            app.showLog = !success
            app.page = success ? "complete" : "error"
        }
    }
    function menu() {
        destination = -1
        eraseText = ""
        showLog = false
        mode = 0
        page = "menu"
    }
    function back() {
        if (busy) return
        const index = sequence.indexOf(page)
        if (page === "parted") content.item.requestClose()
        else if (page === "repair") page = "mode"
        else if (index > 0) page = sequence[index - 1]
        else if (page === "menu") close()
        else menu()
    }
    function next() {
        if (page === "menu") page = ["welcome", "parted", "desktop", "terminal"][chosen]
        else if (page === "mode" && mode === 1) page = "repair"
        else if (page === "review" && proceed.enabled) ask("Erase and Install")
        else if (page === "complete") ask("Restart")
        else if (page === "error" || page === "repair") menu()
        else if (sequence.includes(page) && proceed.enabled) page = sequence[sequence.indexOf(page) + 1]
    }
    function ask(action) {
        if (busy) return
        powerMenu.close()
        dialog.action = action
        dialog.danger = action === "Erase and Install"
        if (dialog.danger) {
            dialog.heading = "Erase " + disk.model + "?"
            dialog.message = "This would permanently delete all partitions and files on " + Storage.capacity(disk.mb) +
                    " (/dev/" + disk.path + "). This preview only simulates the installation."
        } else {
            dialog.heading = action === "Restart" ? "Restart this computer?" : "Shut down this computer?"
            dialog.message = "Unsaved changes would be lost. This preview will return to the installation menu."
        }
        dialog.open()
    }
    function reviewScreen(name: string) {
        powerMenu.close()
        dialog.close()
        chosen = 0
        destination = 0
        eraseText = "ERASE nvme0n1"
        simulation.stage = 3
        showLog = ["log", "error"].includes(name)
        if (["shutdown", "restart", "power"].includes(name)) page = "menu"
        else if (name === "confirm") page = "review"
        else if (name === "log") page = "installing"
        else if (name.startsWith("parted-")) {
            page = "parted"
            content.item.preview(name)
        } else page = name
        if (name === "power") powerMenu.open()
        if (name === "shutdown") ask("Shut Down")
        if (name === "restart") ask("Restart")
        if (name === "confirm") ask("Erase and Install")
    }
    onPageChanged: {
        if (page !== "review") eraseText = ""
        powerMenu.close()
        if (capturing) return
        if (page !== "terminal") panel.forceActiveFocus()
        fade.restart()
    }
    Shortcut {sequence: "Escape"; enabled: app.page !== "terminal" && !dialog.opened && !powerMenu.opened && !app.toolDialog; onActivated: app.back()}
    Shortcut {sequence: "Ctrl+Q"; onActivated: app.close()}
    Shortcut {sequence: "F10"; enabled: !app.busy && !dialog.opened && !app.toolDialog && app.page !== "terminal"; onActivated: powerMenu.open()}
    Shortcut {sequence: "Ctrl+F"; enabled: app.busy; onActivated: simulation.fail = true}
    Image {
        anchors.fill: parent
        source: "assets/glacier-hero.jpg"
        fillMode: Image.PreserveAspectCrop
    }
    Rectangle {anchors.fill: parent; color: "#97061320"; visible: app.page !== "desktop"}
    Card {
        id: panel
        anchors.centerIn: parent
        width: app.page === "parted" ? 960 : 648
        height: app.page === "parted" ? 602 : 536
        scale: app.factor
        visible: !["desktop", "terminal"].includes(app.page)
        focus: true
        Keys.onPressed: event => {
            const enter = [Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space].includes(event.key)
            const plus = [Qt.Key_Right, Qt.Key_Down].includes(event.key)
            const minus = [Qt.Key_Left, Qt.Key_Up].includes(event.key)
            if (enter && proceed.enabled && proceed.visible) app.next()
            else if (plus || minus) {
                const step = plus ? 1 : -1
                if (app.page === "menu") app.chosen = (app.chosen + step + 4) % 4
                else if (app.page === "mode") app.mode = 1 - app.mode
                else if (app.page === "disks" && app.eligible.length) {
                    const current = app.eligible.indexOf(app.destination)
                    app.destination = app.eligible[current < 0 ? 0 : (current + step + app.eligible.length) % app.eligible.length]
                }
                else return
            } else return
            event.accepted = true
        }
        Loader {
            id: content
            anchors.fill: parent
            anchors.margins: app.page === "parted" ? 1 : 24
            anchors.bottomMargin: app.page === "parted" ? 1 : 84
            sourceComponent: {
                switch (app.page) {
                case "menu": return mainMenu
                case "welcome": return welcome
                case "mode": return modePage
                case "repair": return repair
                case "disks": return disks
                case "account": return account
                case "review": return review
                case "terminal": return null
                case "parted": return parted
                case "desktop": return null
                default: return status
                }
            }
            NumberAnimation {id: fade; target: content; property: "opacity"; from: 0.45; to: 1; duration: 140}
        }
        GlacierButton {
            anchors.left: parent.left
            anchors.bottom: parent.bottom
            anchors.margins: 25
            visible: app.sequence.indexOf(app.page) > 0 || ["repair", "complete"].includes(app.page)
            text: app.page === "complete" ? "Main Menu" : "Back"
            onClicked: app.back()
        }
        GlacierButton {
            id: proceed
            anchors.right: parent.right
            anchors.bottom: parent.bottom
            anchors.margins: 25
            visible: !app.busy && !["desktop", "parted", "terminal"].includes(app.page)
            primary: true
            danger: app.page === "review"
            text: {
                switch (app.page) {
                case "review": return "Erase and Install…"
                case "complete": return "Restart…"
                case "repair": case "error": return "Main Menu"
                default: return "Continue"
                }
            }
            enabled: {
                if (app.page === "disks") return app.destination >= 0 && !app.disk.protectedMedia
                if (app.page === "account") return content.item !== null && content.item.ready === true
                if (app.page === "review") return app.destination >= 0 && !app.disk.protectedMedia &&
                        app.eraseText === "ERASE " + app.disk.path
                return true
            }
            onClicked: app.next()
        }
    }
    component Mark: Image {
        property int size: 78
        anchors.horizontalCenter: parent.horizontalCenter
        width: size
        height: width * 140 / 165
        source: "assets/glacier-icon.svg"
        sourceSize.width: 660
        mipmap: true
    }
    component Header: Column {
        property string title
        property string subtitle
        width: parent.width
        spacing: 9
        Mark {size: 64}
        Copy {width: parent.width; heading: true; text: parent.title}
        Copy {width: parent.width; text: parent.subtitle; visible: text.length > 0}
    }
    Component {
        id: mainMenu
        Column {
            spacing: 4
            Repeater {
                model: app.tools
                Choice {
                    required property int index
                    required property var modelData
                    width: parent.width
                    text: modelData[0]
                    note: modelData[1]
                    iconPath: "assets/" + modelData[2] + ".svg"
                    lightBackdrop: modelData[2] === "plasma-logo-colorful"
                    selected: app.chosen === index
                    onClicked: {app.chosen = index; panel.forceActiveFocus()}
                    onAccepted: {app.chosen = index; app.next()}
                    onVisualFocusChanged: if (visualFocus) app.chosen = index
                }
            }
        }
    }
    Component {
        id: welcome
        Item {
            Column {
                anchors.centerIn: parent
                width: parent.width
                spacing: 19
                Mark {size: 194}
                Copy {heading: true; font.pixelSize: 35; width: parent.width; text: "Welcome to Glacier"}
                Copy {width: parent.width; text: "Choose how you’d like to set up this computer."}
            }
        }
    }
    Component {
        id: modePage
        Column {
            topPadding: 22
            spacing: 18
            Header {title: "Install or repair Glacier"; subtitle: "Choose how you’d like to continue."}
            Repeater {
                model: [["Install Glacier", "Erase a drive and install a fresh copy of Glacier.", "glacier-icon"],
                        ["Repair Glacier", "See how to recover an existing installation.", "drive"]]
                Choice {
                    required property int index
                    required property var modelData
                    width: parent.width - 44
                    anchors.horizontalCenter: parent.horizontalCenter
                    selected: app.mode === index
                    text: modelData[0]
                    note: modelData[1]
                    iconPath: "assets/" + modelData[2] + ".svg"
                    onClicked: {app.mode = index; panel.forceActiveFocus()}
                    onAccepted: {app.mode = index; app.next()}
                    onVisualFocusChanged: if (visualFocus) app.mode = index
                }
            }
        }
    }
    Component {
        id: repair
        Column {
            topPadding: 22
            spacing: 24
            Header {title: "Recover an existing installation"; subtitle: "The installer USB can’t repair a boot drive directly yet."}
            Copy {
                width: parent.width - 92
                anchors.horizontalCenter: parent.horizontalCenter
                horizontalAlignment: Text.AlignLeft
                text: "If Glacier won’t start, remove the USB and restart. Hold Space as the computer starts, then choose a previous system version from the boot menu.\n\nIf you can reach the desktop, open Glacier Settings and choose Updates and Recovery to restore an earlier version or reset preferences.\n\nBoth options keep your personal files and game saves."
                lineHeight: 1.38
            }
        }
    }
    Component {
        id: disks
        Column {
            topPadding: 4
            spacing: 16
            Header {title: "Choose a destination"; subtitle: "Glacier will use the entire drive you select."}
            Row {
                anchors.horizontalCenter: parent.horizontalCenter
                spacing: 14
                Repeater {
                    model: simulation.disks
                    Drive {
                        required property var modelData
                        required property int index
                        disk: modelData
                        selected: app.destination === index
                        onClicked: {app.destination = index; panel.forceActiveFocus()}
                        Keys.onReturnPressed: click()
                    }
                }
            }
            PartitionMap {
                anchors.horizontalCenter: parent.horizontalCenter
                width: 562
                parts: app.disk.parts
                visible: app.destination >= 0
            }
            Copy {
                width: parent.width
                visible: app.destination < 0
                text: "Select a drive to see what’s on it."
            }
        }
    }
    Component {
        id: account
        Account {sample: app.capturing}
    }
    Component {
        id: review
        Column {
            topPadding: 4
            spacing: 13
            Header {title: "Review your installation"}
            Row {
                spacing: 20
                anchors.horizontalCenter: parent.horizontalCenter
                Image {width: 74; height: 74; source: "assets/drive.svg"; sourceSize.width: 192}
                Column {
                    anchors.verticalCenter: parent.verticalCenter
                    spacing: 5
                    Copy {text: app.disk.model + "  ·  " + Storage.capacity(app.disk.mb); heading: true; font.pixelSize: 19}
                    Copy {text: "/dev/" + app.disk.path + "  ·  " + app.disk.system}
                }
            }
            PartitionMap {
                anchors.horizontalCenter: parent.horizontalCenter
                width: 530
                parts: app.disk.parts
            }
            Copy {
                width: parent.width - 110
                anchors.horizontalCenter: parent.horizontalCenter
                color: "#ffb1a9"
                text: app.disk.parts.some(part => part.number)
                      ? "Installing Glacier will erase all the partitions shown above, including your files. You can’t undo this."
                      : "Glacier will use this entire drive. Formatting it can’t be undone."
            }
            Copy {width: parent.width; text: "Type ERASE " + app.disk.path + " to confirm."}
            Field {
                anchors.horizontalCenter: parent.horizontalCenter
                text: app.eraseText
                onTextEdited: app.eraseText = text
                Accessible.name: "Confirm drive erasure"
            }
        }
    }
    Component {
        id: status
        Item {
            Column {
                width: parent.width
                anchors.centerIn: parent
                spacing: 17
                Mark {size: app.showLog ? 65 : 140}
                Copy {
                    width: parent.width
                    heading: true
                    text: app.busy ? "Installing Glacier" : app.page === "error" ? "Installation stopped" : "Glacier is ready"
                }
                Copy {
                    width: parent.width - 90
                    anchors.horizontalCenter: parent.horizontalCenter
                    text: {
                        if (app.page === "complete") return "Installation on " + app.disk.model + " is complete.\nRemove the USB drive when the computer restarts."
                        if (app.page === "error") return "Glacier couldn’t write to " + app.disk.model + ". The drive was already formatted. Check its connection before trying again."
                        return app.disk.model + "  ·  /dev/" + app.disk.path
                    }
                }
                InstallProgress {width: 386; anchors.horizontalCenter: parent.horizontalCenter; visible: app.busy; paused: app.capturing}
                Copy {width: parent.width; visible: app.busy; text: simulation.stages[simulation.stage]}
                GlacierButton {
                    anchors.horizontalCenter: parent.horizontalCenter
                    text: app.showLog ? "Hide installation log" : "Show installation log"
                    plain: true
                    visible: app.page !== "complete"
                    onClicked: app.showLog = !app.showLog
                }
                Rectangle {
                    visible: app.showLog && app.page !== "complete"
                    anchors.horizontalCenter: parent.horizontalCenter
                    width: 510
                    height: 125
                    color: "#171d23"
                    radius: 9
                    ScrollView {
                        anchors.fill: parent
                        anchors.margins: 12
                        contentWidth: availableWidth
                        TextArea {
                            readOnly: true
                            color: "#d5e1e7"
                            font.family: "IBM Plex Mono"
                            font.pixelSize: 13
                            text: "Preview · /dev/" + app.disk.path + "\n" + simulation.stages.slice(0, simulation.stage+1).join("\n") +
                                  (app.page === "error" ? "\nWrite failed (I/O error)" : "")
                            onTextChanged: cursorPosition = length
                        }
                    }
                }
            }
        }
    }
    TerminalWindow {
        host: app
        disks: simulation.disks
        visible: app.page === "terminal"
        onDismissed: app.menu()
    }
    Component {
        id: parted
        DiskUtility {
            disks: simulation.disks
            onDismissed: app.menu()
        }
    }
    AbstractButton {
        id: desktopIcon
        visible: app.page === "desktop"
        x: 28
        y: 28
        width: 134
        height: 132
        Accessible.name: "Reopen Glacier Installer"
        background: Rectangle {
            radius: 12
            color: "#990b151f"
            border.color: desktopIcon.visualFocus || desktopIcon.hovered ? "#b9eff6" : "transparent"
        }
        contentItem: Column {
            topPadding: 12
            spacing: 6
            Mark {size: 68}
            Copy {width: parent.width; text: "Reopen Glacier\nInstaller"; color: "white"; font.pixelSize: 14}
        }
        onClicked: app.menu()
    }
    AbstractButton {
        id: power
        width: 46
        height: 46
        anchors.right: parent.right
        anchors.top: parent.top
        anchors.margins: 23
        scale: Math.min(1.4, Math.max(.8, app.factor))
        enabled: !app.busy
        opacity: enabled ? 1 : 0.38
        Accessible.name: "Power options"
        onClicked: powerMenu.open()
        Keys.onReturnPressed: powerMenu.open()
        background: Rectangle {
            radius: width/2
            color: power.hovered || powerMenu.opened ? "#a5445968" : "#660b151f"
            border.color: power.visualFocus ? "#b9eff6" : "#44ffffff"
        }
        contentItem: Item {
            Image {anchors.centerIn: parent; width: 23; height: 23; source: "assets/power.svg"; sourceSize.width: 72}
        }
    }
    Popup {
        id: powerMenu
        x: app.width - width - 21
        y: 84
        width: 172
        height: 106
        scale: Math.max(1, Math.min(1.5, app.factor))
        transformOrigin: Item.TopRight
        padding: 10
        focus: true
        onOpened: if (!app.capturing) shut.forceActiveFocus(Qt.TabFocusReason)
        background: Card {radius: 14}
        contentItem: Column {
            spacing: 6
            GlacierButton {
                id: shut
                text: "Shut Down"
                width: parent.width
                plain: true
                onClicked: app.ask(text)
                KeyNavigation.down: restart
            }
            GlacierButton {
                id: restart
                text: "Restart"
                width: parent.width
                plain: true
                onClicked: app.ask(text)
                KeyNavigation.up: shut
            }
        }
    }
    Prompt {
        id: dialog
        scale: Math.max(0.85, Math.min(1.6, app.factor))
        onConfirmed: {
            if (danger) {
                app.page = "installing"
                simulation.begin(app.failDemo)
            } else app.menu()
        }
    }
}

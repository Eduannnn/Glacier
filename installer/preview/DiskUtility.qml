import QtQuick
import QtQuick.Controls.Basic
import "Storage.js" as Storage

Item {
    id: utility
    objectName: "diskUtility"
    required property var disks
    property bool production: false
    signal manage(int index)
    signal dismissed()
    property int current: 0
    property int selection: 0
    property var snapshots: [disks]
    readonly property int pending: snapshots.length - 1
    readonly property var drive: snapshots[snapshots.length - 1][current]
    readonly property var part: drive.parts[selection]
    readonly property bool editing: editor.visible || confirmation.visible
    readonly property bool writable: !production && !drive.protectedMedia && !!part
    property bool applied: false
    function requestClose() {
        if (!pending) dismissed()
        else confirmation.ask("Discard")
    }
    function preview(name) {
        editor.close()
        if (name === "parted-new") {
            selectDrive(1)
            editor.edit("New")
        } else if (name === "parted-format") {
            selectDrive(0)
            selection = 1
            editor.edit("Format")
        } else selectDrive(2)
    }
    function selectDrive(index) {
        selection = 0
        current = index
        partitions.positionViewAtBeginning()
    }
    function stage(action) {
        if (!writable) return
        const data = snapshots[pending].slice()
        const parts = Storage.change(drive.parts, selection, action, label.text.trim(),
                                     formats[formatChoice.currentIndex], Number(size.text))
        data[current] = Object.assign({}, drive, {parts: parts})
        selection = Math.min(selection, parts.length - 1)
        snapshots = snapshots.concat([data])
        applied = false
    }
    readonly property var formats: ["ext4", "Btrfs", "FAT32", "NTFS", "exFAT"]
    component Caption: Copy {
        font.pixelSize: 13
        font.weight: Font.Medium
        color: "#aab6c3"
    }
    Rectangle {
        width: 248
        height: parent.height
        topLeftRadius: 20
        bottomLeftRadius: 20
        color: "#1e2228"
        Copy {x: 26; y: 25; text: "Parted"; heading: true; font.pixelSize: 24}
        ListView {
            x: 12; y: 79
            width: 224; height: parent.height - 167
            clip: true
            spacing: 5
            ScrollBar.vertical: ScrollBar {}
            model: utility.disks
            delegate: Column {
                    id: group
                    required property int index
                    required property var modelData
                    readonly property bool external: utility.production ? !!modelData.external : !!modelData.protectedMedia
                    Item {
                        width: 224
                        visible: group.index === 0 || (group.external && !(utility.production ? utility.disks[group.index-1].external : utility.disks[group.index-1].protectedMedia))
                        height: group.index ? 56 : 30
                        Caption {x: 13; y: parent.height - 27; text: group.external ? "External" : "Internal"}
                    }
                    AbstractButton {
                        id: device
                        width: 224; height: 67
                        Accessible.name: group.modelData.model
                        onClicked: utility.selectDrive(group.index)
                        Keys.onReturnPressed: click()
                        background: Rectangle {
                            radius: 10
                            color: group.index === utility.current ? "#34515f" : device.hovered ? "#313942" : "transparent"
                            border.color: device.visualFocus ? "#b9eff6" : "transparent"
                        }
                        Image {
                            x: 10; y: 13
                            width: 40; height: 40
                            source: group.external ? "assets/usb.svg" : "assets/drive.svg"
                            sourceSize.width: 100
                        }
                        Column {
                            x: 60
                            anchors.verticalCenter: parent.verticalCenter
                            spacing: 3
                            Copy {heading: true; font.pixelSize: 15; width: 157; elide: Text.ElideRight; wrapMode: Text.NoWrap; horizontalAlignment: Text.AlignLeft; text: group.modelData.model}
                            Caption {
                                color: "#c4d2df"
                                text: Storage.capacity(group.modelData.mb) + "  ·  " + group.modelData.connection
                            }
                        }
                    }
            }
        }
        Column {
            x: 25; y: parent.height - 75
            spacing: 5
            Copy {text: utility.production ? "Glacier" : "Preview"; heading: true; color: "#b9eff6"; font.pixelSize: 14}
            Caption {text: utility.production ? "Disk management" : "Sample drives only"}
        }
    }
    Item {
        x: 278; y: 23
        width: parent.width - x - 30
        height: parent.height - y - 23
        Copy {width: 470; wrapMode: Text.NoWrap; elide: Text.ElideRight; horizontalAlignment: Text.AlignLeft; text: utility.drive.model; heading: true; font.pixelSize: 24}
        Copy {
            y: 38
            text: "/dev/" + utility.drive.path + "  ·  " + utility.drive.connection
                  + (utility.drive.protectedMedia ? "  ·  Read-only" : "")
        }
        Copy {
            anchors.right: parent.right; y: 5
            text: Storage.capacity(utility.drive.mb)
            heading: true; font.pixelSize: 21
        }
        PartitionMap {
            y: 83
            width: parent.width
            parts: utility.drive.parts
            legend: false
            selectedIndex: utility.selection
            barHeight: 24
            onSelected: index => {
                utility.selection = index
                partitions.positionViewAtIndex(index, ListView.Contain)
            }
        }
        GlacierButton {
            y: 135
            visible: utility.production
            enabled: !utility.drive.protectedMedia
            primary: true
            text: "Edit in GParted…"
            onClicked: utility.manage(utility.current)
        }
        Copy {
            visible: utility.production
            x: 200; y: 144
            text: utility.drive.protectedMedia ? utility.drive.system : "Review and apply partition changes in GParted."
        }
        Row {
            visible: !utility.production
            y: 135
            spacing: 9
            GlacierButton {
                text: "+  New"
                enabled: utility.writable && !utility.part.number
                onClicked: editor.edit("New")
            }
            GlacierButton {
                text: "Format"
                enabled: utility.writable && !!utility.part.number
                onClicked: editor.edit("Format")
            }
            GlacierButton {
                text: "Delete"
                enabled: utility.writable && !!utility.part.number
                onClicked: confirmation.ask("Delete")
            }
        }
        GlacierButton {
            y: 135
            anchors.right: parent.right
            visible: !utility.production
            text: "Undo"
            plain: true
            enabled: utility.pending > 0
            onClicked: {
                utility.selection = 0
                utility.snapshots = utility.snapshots.slice(0, -1)
            }
        }
        Rectangle {
            y: 197
            height: 256
            width: parent.width
            radius: 12
            color: "#20242a"
            border.color: "#404750"
            Caption {x: 17; y: 12; text: "Partition"}
            Caption {x: 365; y: 12; text: "Format"}
            Caption {anchors.right: parent.right; anchors.rightMargin: 20; y: 12; text: "Size"}
            Rectangle {x: 1; y: 38; height: 1; width: parent.width - 2; color: "#404750"}
            ListView {
                id: partitions
                x: 6; y: 45
                width: parent.width - 12
                height: parent.height - y - 6
                clip: true
                spacing: 3
                boundsBehavior: Flickable.StopAtBounds
                model: utility.drive.parts
                ScrollBar.vertical: ScrollBar {}
                delegate: AbstractButton {
                    id: partition
                    required property var modelData
                    required property int index
                    width: ListView.view.width
                    height: 66
                    Accessible.name: modelData.name + ", " + Storage.capacity(modelData.mb)
                    onClicked: utility.selection = index
                    Keys.onReturnPressed: click()
                    background: Rectangle {
                        radius: 8
                        color: partition.index === utility.selection ? "#364953" : partition.hovered ? "#303740" : "transparent"
                        border.color: partition.visualFocus ? "#b9eff6" : "transparent"
                    }
                    Rectangle {x: 12; y: 28; width: 11; height: 11; radius: 6; color: partition.modelData.color}
                    Column {
                        x: 36
                        anchors.verticalCenter: parent.verticalCenter
                        spacing: 2
                        Copy {
                            width: 300; elide: Text.ElideRight; wrapMode: Text.NoWrap
                            horizontalAlignment: Text.AlignLeft
                            text: partition.modelData.name; heading: true; font.pixelSize: 15
                        }
                        Caption {
                            text: utility.production ? (partition.modelData.path || "No partition table found") : partition.modelData.number ? Storage.path(utility.drive, partition.modelData)
                                  : utility.drive.protectedMedia ? "Reserved on installer USB" : "Available for a new partition"
                            color: "#bfccd7"
                        }
                    }
                    Copy {x: 359; anchors.verticalCenter: parent.verticalCenter; text: partition.modelData.format || "—"}
                    Copy {
                        anchors.right: parent.right; anchors.rightMargin: 14
                        anchors.verticalCenter: parent.verticalCenter
                        text: Storage.capacity(partition.modelData.mb)
                        color: "#eef4f8"
                    }
                }
            }
        }
        Copy {
            anchors.bottom: parent.bottom; anchors.bottomMargin: 9
            font.pixelSize: 14
            text: utility.production ? (utility.drive.protectedMedia ? "Protected drive" : "Select a drive to manage its partitions.") : utility.pending ? utility.pending + (utility.pending === 1 ? " pending change" : " pending changes")
                  : utility.applied ? "Changes applied to sample drives" : "No pending changes"
        }
        Row {
            anchors.right: parent.right
            anchors.bottom: parent.bottom
            spacing: 10
            GlacierButton {text: "Close"; onClicked: utility.requestClose()}
            GlacierButton {
                visible: !utility.production; text: "Apply Changes…"; primary: true
                enabled: utility.pending > 0
                onClicked: confirmation.ask("Apply")
            }
        }
    }
    Popup {
        id: editor
        property string action
        function edit(kind) {
            action = kind
            label.text = kind === "New" ? "Glacier" : utility.part.name
            size.text = String(utility.part.mb)
            formatChoice.currentIndex = 0
            open()
        }
        anchors.centerIn: parent
        modal: true
        focus: true
        width: 436
        padding: 26
        height: form.implicitHeight + 52
        onOpened: {label.forceActiveFocus(); label.selectAll()}
        Overlay.modal: Rectangle {color: "#99080e16"}
        background: Card {color: "#30363e"}
        contentItem: Column {
            id: form
            spacing: 14
            Copy {
                width: parent.width
                text: editor.action === "New" ? "New partition" : "Format partition"
                heading: true; font.pixelSize: 23
            }
            Copy {
                width: parent.width
                text: editor.action === "New" ? "Use up to " + Storage.capacity(utility.part.mb) + " on " + utility.drive.model + "."
                      : "Formatting " + Storage.path(utility.drive, utility.part) + " will erase all files on this partition."
            }
            Row {
                Copy {width: 98; y: 9; text: "Name"; horizontalAlignment: Text.AlignLeft}
                Field {id: label; width: 286; maximumLength: 28}
            }
            Row {
                Copy {width: 98; y: 9; text: "Format"; horizontalAlignment: Text.AlignLeft}
                ComboBox {
                    id: formatChoice
                    background: Rectangle {
                        radius: 8
                        color: "#424850"
                        border.color: formatChoice.visualFocus ? "#b9eff6" : "#545b63"
                    }
                    indicator: Copy { x: parent.width - 26; y: 6; text: "⌄"; font.pixelSize: 18; color: "white" }
                    leftPadding: 12
                    width: 286; height: 39; model: utility.formats
                    font.pixelSize: 15
                    palette.button: "#424850"; palette.buttonText: "#edf3fa"
                    palette.window: "#30363e"; palette.text: "white"; palette.windowText: "white"
                }
            }
            Row {
                visible: editor.action === "New"
                Copy {width: 98; y: 9; text: "Size (MB)"; horizontalAlignment: Text.AlignLeft}
                Field {
                    id: size; width: 286
                    validator: IntValidator {bottom: 1; top: utility.part.mb; locale: "C"}
                }
            }
            Row {
                anchors.horizontalCenter: parent.horizontalCenter
                spacing: 12
                GlacierButton {text: "Cancel"; onClicked: editor.close()}
                GlacierButton {
                    text: editor.action === "New" ? "Add Partition" : "Queue Format"
                    primary: true
                    enabled: !!label.text.trim() && size.acceptableInput && Number(size.text) > 0
                    onClicked: {editor.close(); utility.stage(editor.action)}
                }
            }
        }
    }
    Prompt {
        id: confirmation
        function ask(kind) {
            action = kind
            danger = kind !== "Apply"
            if (kind === "Delete") {
                heading = "Delete “" + utility.part.name + "”?"
                message = Storage.path(utility.drive, utility.part) + " will become unallocated space when you apply changes."
            } else if (kind === "Discard") {
                heading = "Discard pending changes?"
                message = "The pending edits will be lost when you close Parted."
            } else {
                heading = "Apply pending changes?"
                message = "This updates only the sample drives. Closing Parted resets this preview."
            }
            open()
        }
        onConfirmed: {
            if (action === "Delete") utility.stage("Delete")
            else if (action === "Discard") utility.dismissed()
            else {
                utility.snapshots = [utility.snapshots[utility.pending]]
                utility.applied = true
            }
        }
    }
}

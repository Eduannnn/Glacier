import QtQuick
QtObject {
    id: demo
    readonly property var disks: [
        {model:"Samsung 980 Pro", size:"1 TB", path:"nvme0n1", system:"Windows 11", layout:"EFI  ·  FAT32     /     Windows  ·  NTFS     /     Recovery  ·  NTFS"},
        {model:"Crucial MX500", size:"500 GB", path:"sda", system:"Empty disk", layout:"No partitions found"},
        {model:"SanDisk Ultra", size:"32 GB", path:"sdb", system:"Glacier USB", layout:"Glacier  ·  ISO 9660", protectedMedia:true}
    ]
    readonly property var stages: ["Preparing installation…", "Creating partitions…", "Formatting the drive…",
                                    "Installing Glacier…", "Setting up startup files…", "Finishing installation…"]
    property int stage: 0
    property bool fail: false
    property bool running: false
    signal finished(bool success)
    function begin(simulateError) {
        stage = 0
        fail = simulateError
        running = true
    }
    property Timer timer: Timer {
        interval: 2100
        running: demo.running
        repeat: true
        onTriggered: {
            if (demo.fail && demo.stage === 3) {
                demo.running = false
                demo.finished(false)
            } else if (demo.stage + 1 === demo.stages.length) {
                demo.running = false
                demo.finished(true)
            } else {
                demo.stage++
            }
        }
    }
}

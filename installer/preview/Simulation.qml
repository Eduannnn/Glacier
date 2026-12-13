import QtQuick
import "Storage.js" as Storage
QtObject {
    id: demo
    readonly property var disks: Storage.devices()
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

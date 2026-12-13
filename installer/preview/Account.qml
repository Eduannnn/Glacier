import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts

// Temporary account step. The live bridge retains credentials only through review.
Column {
    id: form
    required property bool sample
    property bool production: false
    function save(bridge) { bridge.remember(user.text, password.text) }
    readonly property string hint: {
        if (!/^[a-z][a-z0-9_-]{0,30}$/.test(user.text) || user.text.startsWith("systemd-") || user.text === "root")
            return "Choose a lowercase username starting with a letter."
        if (password.text.length < 8) return "Use at least eight characters for the password."
        if (confirmation.text !== password.text) return "The passwords need to match."
        return ""
    }
    readonly property bool ready: hint === ""
    topPadding: 24
    spacing: 18
    Image {
        anchors.horizontalCenter: parent.horizontalCenter
        source: "assets/glacier-icon.svg"
        sourceSize.width: 192
        width: 68
        height: 58
        fillMode: Image.PreserveAspectFit
    }
    Copy {width: parent.width; heading: true; text: "Create a local account"}
    Copy {width: parent.width; text: form.production ? "This account will administer your Glacier installation." : "Use sample details for this preview."}
    GridLayout {
        anchors.horizontalCenter: parent.horizontalCenter
        columns: 2
        columnSpacing: 18
        rowSpacing: 14
        component Caption: Copy {
            Layout.alignment: Qt.AlignRight | Qt.AlignVCenter
            color: "#e3ebf1"
        }
        Caption {text: "Username"}
        Field {
            id: user
            text: form.sample ? "alex" : ""
            placeholderText: "alex"
            maximumLength: 31
            Accessible.name: "Username"
        }
        Caption {text: "Password"}
        Field {
            id: password
            text: form.sample ? "preview-only" : ""
            echoMode: TextInput.Password
            maximumLength: 256
            Accessible.name: "Password"
        }
        Caption {text: "Confirm password"}
        Field {
            id: confirmation
            text: form.sample ? "preview-only" : ""
            echoMode: TextInput.Password
            maximumLength: 256
            Accessible.name: "Confirm password"
        }
    }
    Copy {width: parent.width; text: form.hint; font.pixelSize: 14}
}

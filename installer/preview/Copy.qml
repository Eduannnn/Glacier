import QtQuick
Text {
    property bool heading: false
    font.family: "Inter"
    font.pixelSize: heading ? 28 : 15
    font.weight: heading ? Font.DemiBold : Font.Normal
    color: heading ? "#f6fafc" : "#c3cbd3"
    horizontalAlignment: Text.AlignHCenter
    wrapMode: Text.WordWrap
    textFormat: Text.PlainText
    lineHeight: 1.17
}

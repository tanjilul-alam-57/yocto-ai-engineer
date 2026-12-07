import QtQuick
import QtQuick.Controls
import QtQuick.Dialogs
import QtQuick.Layouts

ApplicationWindow {
    id: window
    width: 1000
    height: 720
    visible: true
    title: "Yocto AI Engineer — Project Discovery"
    color: "#f4f6f8"

    property string selectedProject: ""
    property bool analyzing: false

    FolderDialog {
        id: folderDialog
        title: "Select a Yocto project or workspace"
        onAccepted: {
            let path = selectedFolder.toString()
            if (path.startsWith("file://"))
                path = decodeURIComponent(path.substring(7))
            window.selectedProject = path
            resultArea.text = "Selected project. Click Analyze project."
        }
    }

    Connections {
        target: backend
        function onAnalysisReady(result) {
            resultArea.text = result
        }
        function onErrorOccurred(message) {
            resultArea.text = "ERROR\n" + message
        }
        function onRunningChanged(running) {
            window.analyzing = running
        }
    }

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 24
        spacing: 16

        RowLayout {
            Layout.fillWidth: true
            Label {
                text: "Yocto AI Engineer"
                font.pixelSize: 26
                font.bold: true
                color: "#172033"
            }
            Item { Layout.fillWidth: true }
            Label {
                text: "M1 · Project Discovery"
                color: "#526174"
                font.pixelSize: 13
            }
        }

        Rectangle {
            Layout.fillWidth: true
            radius: 10
            color: "white"
            border.color: "#dce2e9"
            implicitHeight: 116

            ColumnLayout {
                anchors.fill: parent
                anchors.margins: 16
                spacing: 10

                Label {
                    text: "Yocto project workspace"
                    font.bold: true
                    color: "#172033"
                }
                RowLayout {
                    Layout.fillWidth: true
                    TextField {
                        Layout.fillWidth: true
                        readOnly: true
                        text: window.selectedProject
                        placeholderText: "Choose a local Yocto project folder..."
                    }
                    Button {
                        text: "Browse"
                        onClicked: folderDialog.open()
                    }
                    Button {
                        text: window.analyzing ? "Analyzing..." : "Analyze project"
                        enabled: window.selectedProject.length > 0 && !window.analyzing
                        highlighted: true
                        onClicked: backend.analyzeProject(window.selectedProject)
                    }
                }
            }
        }

        Label {
            text: "Analysis result"
            font.bold: true
            color: "#172033"
        }

        Rectangle {
            Layout.fillWidth: true
            Layout.fillHeight: true
            radius: 10
            color: "#101827"
            border.color: "#263448"

            ScrollView {
                anchors.fill: parent
                anchors.margins: 14
                TextArea {
                    id: resultArea
                    readOnly: true
                    selectByMouse: true
                    wrapMode: TextEdit.NoWrap
                    color: "#d7e2f0"
                    font.family: "monospace"
                    font.pixelSize: 13
                    background: null
                    placeholderText: "Choose a project folder to begin."
                    placeholderTextColor: "#8292a8"
                }
            }
        }

        Label {
            Layout.fillWidth: true
            text: "Read-only discovery. This milestone does not execute BitBake or modify project files."
            color: "#526174"
            font.pixelSize: 12
        }
    }
}

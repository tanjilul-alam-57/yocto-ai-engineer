import QtQuick
import QtQuick.Controls
import QtQuick.Dialogs
import QtQuick.Layouts

ApplicationWindow {
    id: window
    width: 1180
    height: 850
    visible: true
    title: "Yocto AI Engineer — M4 File Assistant"
    color: "#f4f6f8"
    property string selectedProject: ""
    property string proposalId: ""
    property bool busy: false
    property bool proposalPending: false

    FolderDialog {
        id: folderDialog
        title: "Select your Yocto poky project folder"
        onAccepted: {
            let path = selectedFolder.toString()
            if (path.startsWith("file://"))
                path = decodeURIComponent(path.substring(7))
            window.selectedProject = path
            statusLabel.text = "Project selected. Choose a layer and describe the new file."
        }
    }

    Connections {
        target: backend
        function onResultReady(operation, result) {
            outputArea.text = result
            if (operation === "propose") {
                let data = JSON.parse(result)
                window.proposalId = data.proposal_id
                window.proposalPending = true
                diffArea.text = data.diff
                contentArea.text = data.content
                statusLabel.text = "Proposal ready. Review content and diff before approval."
            } else if (operation === "approve") {
                window.proposalPending = false
                window.proposalId = ""
                statusLabel.text = "Approved. The new file was created."
            } else if (operation === "reject") {
                window.proposalPending = false
                window.proposalId = ""
                statusLabel.text = "Rejected. No file was written."
            } else if (operation === "analyze") {
                statusLabel.text = "Project analysis completed."
            } else if (operation === "inspect") {
                let data = JSON.parse(result)
                contentArea.text = data.content
                statusLabel.text = "File inspection completed."
            }
        }
        function onErrorOccurred(message) {
            outputArea.text = "ERROR\\n" + message
            statusLabel.text = "Operation failed. See details below."
        }
        function onBusyChanged(value) { window.busy = value }
    }

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 18
        spacing: 9
        RowLayout {
            Layout.fillWidth: true
            Label { text: "Yocto AI Engineer"; font.pixelSize: 25; font.bold: true; color: "#172033" }
            Item { Layout.fillWidth: true }
            Label { text: "M4 · File generation with approval"; color: "#526174" }
        }
        Rectangle {
            Layout.fillWidth: true
            radius: 9; color: "white"; border.color: "#dce2e9"
            implicitHeight: 70
            RowLayout {
                anchors.fill: parent; anchors.margins: 12
                TextField {
                    Layout.fillWidth: true; readOnly: true
                    text: window.selectedProject
                    placeholderText: "Select the poky project folder..."
                }
                Button { text: "Browse"; onClicked: folderDialog.open() }
                Button {
                    text: "Analyze"
                    enabled: window.selectedProject.length > 0 && !window.busy
                    onClicked: backend.analyzeProject(window.selectedProject)
                }
            }
        }
        Rectangle {
            Layout.fillWidth: true
            radius: 9; color: "white"; border.color: "#dce2e9"
            implicitHeight: 205
            ColumnLayout {
                anchors.fill: parent; anchors.margins: 13; spacing: 7
                Label { text: "Generate a new project file"; font.bold: true; color: "#172033" }
                RowLayout {
                    Layout.fillWidth: true
                    TextField { id: layerField; Layout.fillWidth: true; text: "meta-monitoring"; placeholderText: "Configured layer" }
                    TextField { id: relativePathField; Layout.fillWidth: true; text: "recipes-example/hello-world/hello-world.bb"; placeholderText: "Relative file path" }
                }
                TextArea {
                    id: instructionField
                    Layout.fillWidth: true; Layout.fillHeight: true
                    wrapMode: TextEdit.Wrap
                    text: "Create a minimal hello-world BitBake recipe. Do not assume source files exist or invent a source URL or checksum."
                    placeholderText: "Describe the file to generate..."
                }
                RowLayout {
                    Layout.fillWidth: true
                    Button {
                        text: window.busy ? "Working..." : "Generate proposal"
                        highlighted: true
                        enabled: window.selectedProject.length > 0 && layerField.text.trim().length > 0
                                 && relativePathField.text.trim().length > 0 && instructionField.text.trim().length > 0
                                 && !window.busy && !window.proposalPending
                        onClicked: {
                            diffArea.text = ""
                            contentArea.text = ""
                            outputArea.text = "Generating proposal with local Ollama model..."
                            backend.proposeChange(window.selectedProject, layerField.text.trim(),
                                                  relativePathField.text.trim(), instructionField.text.trim())
                        }
                    }
                    Item { Layout.fillWidth: true }
                    Button {
                        text: "Approve and create file"
                        enabled: window.proposalPending && !window.busy
                        onClicked: backend.approveChange(window.proposalId)
                    }
                    Button {
                        text: "Reject"
                        enabled: window.proposalPending && !window.busy
                        onClicked: backend.rejectChange(window.proposalId)
                    }
                }
            }
        }
        Label { text: "Proposed unified diff"; font.bold: true; color: "#172033" }
        Rectangle {
            Layout.fillWidth: true; Layout.preferredHeight: 170
            radius: 8; color: "#101827"
            ScrollView {
                anchors.fill: parent; anchors.margins: 8
                TextArea {
                    id: diffArea; readOnly: true; selectByMouse: true
                    wrapMode: TextEdit.NoWrap; color: "#d7e2f0"
                    font.family: "monospace"; font.pixelSize: 11; background: null
                    placeholderText: "Generated diff appears here."
                }
            }
        }
        Label { text: "Proposed file content"; font.bold: true; color: "#172033" }
        Rectangle {
            Layout.fillWidth: true; Layout.fillHeight: true
            radius: 8; color: "#101827"
            ScrollView {
                anchors.fill: parent; anchors.margins: 8
                TextArea {
                    id: contentArea; readOnly: true; selectByMouse: true
                    wrapMode: TextEdit.NoWrap; color: "#d7e2f0"
                    font.family: "monospace"; font.pixelSize: 11; background: null
                    placeholderText: "Generated file content appears here."
                }
            }
        }
        Rectangle {
            Layout.fillWidth: true; Layout.preferredHeight: 75
            radius: 8; color: "#101827"
            ScrollView {
                anchors.fill: parent; anchors.margins: 7
                TextArea {
                    id: outputArea; readOnly: true; selectByMouse: true
                    wrapMode: TextEdit.Wrap; color: "#d7e2f0"
                    font.family: "monospace"; font.pixelSize: 10; background: null
                    placeholderText: "API operation details."
                }
            }
        }
        Label {
            id: statusLabel
            Layout.fillWidth: true
            text: "Select your poky folder. M4 creates a new file only after explicit approval."
            color: "#526174"; font.pixelSize: 12; wrapMode: Text.WordWrap
        }
    }
}

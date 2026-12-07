from __future__ import annotations

import json
import sys
import requests

from PySide6.QtCore import QObject, QThread, Signal, Slot, QUrl
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtWidgets import QApplication

API_URL = "http://127.0.0.1:8000"


class AnalyzeWorker(QThread):
    succeeded = Signal(str)
    failed = Signal(str)

    def __init__(self, project_path: str):
        super().__init__()
        self.project_path = project_path

    def run(self):
        try:
            response = requests.post(
                f"{API_URL}/api/v1/projects/analyze",
                json={"project_path": self.project_path},
                timeout=30,
            )
            response.raise_for_status()
            self.succeeded.emit(json.dumps(response.json(), indent=2))
        except requests.RequestException as exc:
            self.failed.emit(
                f"Could not contact local API. Start the backend first.\\n\\n{exc}"
            )


class BackendBridge(QObject):
    analysisReady = Signal(str)
    errorOccurred = Signal(str)
    runningChanged = Signal(bool)

    def __init__(self):
        super().__init__()
        self.worker = None

    @Slot(str)
    def analyzeProject(self, project_path: str):
        if self.worker is not None and self.worker.isRunning():
            return
        self.runningChanged.emit(True)
        self.worker = AnalyzeWorker(project_path)
        self.worker.succeeded.connect(self.analysisReady)
        self.worker.failed.connect(self.errorOccurred)
        self.worker.finished.connect(lambda: self.runningChanged.emit(False))
        self.worker.start()


def main():
    app = QApplication(sys.argv)
    engine = QQmlApplicationEngine()
    bridge = BackendBridge()
    engine.rootContext().setContextProperty("backend", bridge)
    qml_file = QUrl.fromLocalFile(
        str(__import__("pathlib").Path(__file__).with_name("main.qml"))
    )
    engine.load(qml_file)
    if not engine.rootObjects():
        return 1
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())

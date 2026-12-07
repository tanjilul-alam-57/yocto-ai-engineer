from __future__ import annotations
import json
import sys
import requests
from PySide6.QtCore import QObject, QThread, Signal, Slot, QUrl
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtWidgets import QApplication

API_URL = "http://127.0.0.1:8000"

class ApiWorker(QThread):
    succeeded = Signal(str, str)
    failed = Signal(str)
    def __init__(self, operation: str, payload: dict):
        super().__init__()
        self.operation, self.payload = operation, payload
    def run(self):
        routes = {
            "analyze": ("/api/v1/projects/analyze", 60),
            "propose": ("/api/v1/changes/propose", 240),
            "approve": ("/api/v1/changes/approve", 30),
            "reject": ("/api/v1/changes/reject", 30),
            "inspect": ("/api/v1/workspace/inspect", 60),
        }
        try:
            endpoint, timeout = routes[self.operation]
            response = requests.post(f"{API_URL}{endpoint}", json=self.payload, timeout=timeout)
            response.raise_for_status()
            self.succeeded.emit(self.operation, json.dumps(response.json(), indent=2))
        except Exception as exc:
            detail = ""
            response = getattr(exc, "response", None)
            if response is not None:
                detail = response.text
            self.failed.emit(f"{self.operation} failed: {exc}\n{detail}")

class BackendBridge(QObject):
    resultReady = Signal(str, str)
    errorOccurred = Signal(str)
    busyChanged = Signal(bool)
    def __init__(self):
        super().__init__()
        self.workers = []
    def _start(self, operation, payload):
        worker = ApiWorker(operation, payload)
        self.workers.append(worker)
        worker.succeeded.connect(self.resultReady)
        worker.failed.connect(self.errorOccurred)
        worker.finished.connect(lambda w=worker: self._finished(w))
        self.busyChanged.emit(True)
        worker.start()
    def _finished(self, worker):
        if worker in self.workers:
            self.workers.remove(worker)
        self.busyChanged.emit(bool(self.workers))
        worker.deleteLater()
    @Slot(str)
    def analyzeProject(self, path):
        self._start("analyze", {"project_path": path})
    @Slot(str, str, str, str)
    def proposeChange(self, project, layer, relative_path, instruction):
        self._start("propose", {"project_path": project, "layer": layer,
                                "relative_path": relative_path, "instruction": instruction})
    @Slot(str)
    def approveChange(self, proposal_id):
        self._start("approve", {"proposal_id": proposal_id})
    @Slot(str)
    def rejectChange(self, proposal_id):
        self._start("reject", {"proposal_id": proposal_id})
    @Slot(str, str)
    def inspectFile(self, project, file_path):
        self._start("inspect", {"project_path": project, "file_path": file_path})

def main():
    app = QApplication(sys.argv)
    engine = QQmlApplicationEngine()
    bridge = BackendBridge()
    engine.rootContext().setContextProperty("backend", bridge)
    qml_file = QUrl.fromLocalFile(str(__import__("pathlib").Path(__file__).with_name("main.qml")))
    engine.load(qml_file)
    if not engine.rootObjects():
        return 1
    return app.exec()

if __name__ == "__main__":
    sys.exit(main())

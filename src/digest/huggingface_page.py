# Copyright(C) 2024 Advanced Micro Devices, Inc. All rights reserved.
#
# SPDX-License-Identifier: Apache-2.0

from typing import Dict, Optional
import logging

from PySide6.QtWidgets import QWidget
from PySide6.QtGui import (
    QStandardItem,
    QStandardItemModel,
)
from PySide6.QtCore import (
    Signal,
    QObject,
    QThread,
    Qt,
    Slot,
)
from huggingface_hub import hf_api, hf_hub_download
from huggingface_hub.utils import HfHubHTTPError
from digest.ui.huggingface_page_ui import Ui_huggingfacePage
from digest.dialog import ProgressDialog

logger = logging.getLogger("huggingface_hub")
logger.setLevel(logging.INFO)


class SearchSignals(QObject):
    completed = Signal(dict, str)  # Changed to emit processed data directly
    failed = Signal(str)
    started = Signal(str)  # Signal to indicate search has started


class HFSearchThread(QThread):
    def __init__(
        self,
        search_text: Optional[str] = None,
    ):
        super().__init__()
        self.signals = SearchSignals()
        self.search_text = search_text

    def run(self):
        try:
            if not self.search_text:
                raise ValueError("Search text is not set.")

            self.signals.started.emit(self.search_text)

            if "huggingface.co/" in self.search_text:
                search_text = self.search_text.split("huggingface.co/")[-1]
                hf_models = [hf_api.model_info(repo_id=search_text)]
            else:
                hf_models = hf_api.list_models(
                    search=self.search_text, filter="library:onnx"
                )

            column_data = {}
            for hf_model in hf_models:
                if self.isInterruptionRequested():
                    return
                column_data[hf_model.id] = {
                    "onnx": [],
                    "url": hf_model.id,
                }
                try:
                    all_repo_files = hf_api.list_repo_files(hf_model.id)
                    all_onnx_files = [
                        file for file in all_repo_files if file.endswith(".onnx")
                    ]
                    column_data[hf_model.id]["onnx"].extend(all_onnx_files)
                except HfHubHTTPError:
                    column_data[hf_model.id]["onnx"].append("Error accessing repo")

            if not self.isInterruptionRequested():
                self.signals.completed.emit(column_data, self.search_text)
        except Exception as error:  # noqa: BLE001
            if not self.isInterruptionRequested():
                self.signals.failed.emit(str(error))


class DownloadSignal(QObject):
    progress = Signal(int)  # Signal to emit the download progress (0-100)
    finished = Signal(str)
    failed = Signal(str)
    started = Signal(str)  # Signal to indicate download has started


class HFDownloadThread(QThread):
    def __init__(self, repo_id, filename):
        super().__init__()
        self.repo_id = repo_id
        self.filename = filename
        self.signals = DownloadSignal()

    def run(self):
        self.signals.started.emit(self.filename)

        try:
            path = hf_hub_download(self.repo_id, filename=self.filename)

            if not self.isInterruptionRequested():
                self.signals.finished.emit(path)
        except Exception as e:  # noqa: BLE001
            if not self.isInterruptionRequested():
                self.signals.failed.emit(str(e))


class HuggingfacePage(QWidget):

    model_signal = Signal(str)

    def __init__(
        self,
        parent=None,
    ):
        super().__init__(parent)
        self.ui = Ui_huggingfacePage()
        self.ui.setupUi(self)
        self.default_state()

        self.currently_selected_hf_onnx: Dict[str, Optional[str]] = {}
        self.currently_selected_hf_onnx["repo_id"] = None
        self.currently_selected_hf_onnx["onnx_file"] = None
        self.currently_selected_hf_onnx["cache"] = None

        self.ui.hf_search_text.returnPressed.connect(self.ui.hf_search_btn.click)
        self.ui.hf_search_btn.clicked.connect(self.on_search_btn_clicked)
        self.ui.open_onnx_btn.clicked.connect(self.download_hf_onnx_model)

        self.download_progress_dialog = None
        self.search_progress_dialog = None

        self.search_thread = None
        self.download_thread = None

    def update_message_label(
        self, info_message: Optional[str] = None, warn_message: Optional[str] = None
    ) -> None:
        if info_message:
            message = f"ℹ️ {info_message}"
        elif warn_message:
            message = f"⚠️ {warn_message}"

        self.ui.hf_info_label.setText(message)

    def stop_workers(self):
        for worker in (self.search_thread, self.download_thread):
            if worker is not None:
                worker.requestInterruption()
        for worker in (self.search_thread, self.download_thread):
            if worker is not None:
                worker.wait()

    def default_state(self):
        self.update_message_label(
            info_message="Search above for ONNX files stored on Huggingface repos."
        )

    def on_column_view_selection_change(self, selected):
        indexes = selected.indexes()
        if not indexes:
            self.ui.open_onnx_btn.setEnabled(False)
            return
        index = indexes[0]
        onnx_file = index.model().data(index, Qt.ItemDataRole.DisplayRole)
        if onnx_file.endswith(".onnx"):
            self.ui.open_onnx_btn.setEnabled(True)  # Enable the button
            self.currently_selected_hf_onnx["onnx_file"] = onnx_file
            parent_index = index.parent()
            if parent_index.isValid():
                # Get the text of the parent item
                self.currently_selected_hf_onnx["repo_id"] = index.model().data(
                    parent_index, Qt.ItemDataRole.DisplayRole
                )
            return

        self.ui.open_onnx_btn.setEnabled(False)
        self.currently_selected_hf_onnx["repo_id"] = None
        self.currently_selected_hf_onnx["onnx_file"] = None
        self.currently_selected_hf_onnx["cache"] = None

    def get_selected_leaf_text(self):
        selection_model = self.ui.hf_column_view.selectionModel()
        if selection_model.hasSelection():
            index = selection_model.currentIndex()
            if not index.model().hasChildren(index):
                return index.model().data(index, Qt.ItemDataRole.DisplayRole)
        return None  # Return None if no leaf is selected

    def on_search_btn_clicked(self):
        if self.search_thread is not None:
            return
        search_text = self.ui.hf_search_text.toPlainText().strip()
        if not search_text:
            return

        # Create and configure the search thread
        self.search_thread = HFSearchThread(search_text)
        self.search_thread.signals.started.connect(self.on_search_started)
        self.search_thread.signals.completed.connect(self.on_search_completed)
        self.search_thread.signals.failed.connect(self.on_search_failed)

        # Start the search thread
        self.search_thread.finished.connect(self._search_finished)
        self.search_thread.start()

    @Slot()
    def _search_finished(self):
        self.search_thread.deleteLater()
        self.search_thread = None

    @Slot(str)
    def on_search_started(self, search_text):
        # Create indeterminate progress dialog for search
        self.search_progress_dialog = ProgressDialog(
            f"Searching for '{search_text}'", 0, self
        )
        self.search_progress_dialog.setWindowTitle("Searching Huggingface")
        self.search_progress_dialog.setMinimum(0)
        self.search_progress_dialog.setMaximum(0)  # Makes it indeterminate

        # Connect cancel button
        self.search_progress_dialog.canceled.connect(self.cancel_search)

        # Show the dialog
        self.search_progress_dialog.show()

        # Update message
        self.update_message_label(info_message="Searching huggingface...")

    @Slot(dict, str)
    def on_search_completed(self, column_data, search_text):
        # Close the progress dialog
        if self.search_progress_dialog:
            self.search_progress_dialog.close()
            self.search_progress_dialog = None

        # Update the UI with the processed data
        self.update_model_list_view(column_data, search_text)

    def on_search_failed(self, message: str) -> None:
        if self.search_progress_dialog:
            self.search_progress_dialog.close()
            self.search_progress_dialog = None
        self.update_message_label(warn_message=f"Hugging Face search failed: {message}")

    def cancel_search(self):
        if self.search_thread and self.search_thread.isRunning():
            self.search_thread.requestInterruption()
            self.update_message_label(info_message="Search canceled")

        # Close the progress dialog if it's open
        if self.search_progress_dialog:
            self.search_progress_dialog.close()
            self.search_progress_dialog = None

    def update_model_list_view(self, column_data, search_text):
        """Update the UI with the processed model data"""
        model = QStandardItemModel(self.ui.hf_column_view)

        parent_item = model.invisibleRootItem()
        for model_name, model_details in column_data.items():
            item = QStandardItem(model_name)
            parent_item.appendRow(item)
            for onnx_file in model_details["onnx"]:
                child_item = QStandardItem(onnx_file)
                item.appendRow(child_item)

        previous_model = self.ui.hf_column_view.model()
        self.ui.hf_column_view.setModel(model)
        if previous_model is not None:
            previous_model.deleteLater()
        self.ui.hf_column_view.selectionModel().selectionChanged.connect(
            self.on_column_view_selection_change
        )

        if not column_data:
            self.update_message_label(
                warn_message=f"No ONNX models were found from searching {search_text}"
            )
        else:
            self.update_message_label(
                info_message=f"Search results shown for {search_text} below"
            )

    def download_hf_onnx_model(self):
        if self.download_thread is not None:
            return
        repo_id = self.currently_selected_hf_onnx["repo_id"]
        onnx_file = self.currently_selected_hf_onnx["onnx_file"]
        if not repo_id or not onnx_file or not onnx_file.endswith(".onnx"):
            return

        self.update_message_label(info_message=f"Downloading model {onnx_file}")

        self.download_thread = HFDownloadThread(repo_id, onnx_file)

        # Create progress dialog without steps (indeterminate)
        self.download_progress_dialog = ProgressDialog(
            f"Downloading {onnx_file}", 0, self
        )
        self.download_progress_dialog.setWindowTitle("Downloading Model")
        self.download_progress_dialog.setMinimum(0)
        self.download_progress_dialog.setMaximum(0)

        # Connect signals
        self.download_thread.signals.started.connect(self.on_download_started)
        self.download_thread.signals.finished.connect(self.on_download_finished)
        self.download_thread.signals.failed.connect(self.on_download_failed)

        # Handle cancel button in progress dialog
        self.download_progress_dialog.canceled.connect(self.cancel_download)

        self.download_thread.finished.connect(self._download_finished)
        self.download_thread.start()

    @Slot()
    def _download_finished(self):
        self.download_thread.deleteLater()
        self.download_thread = None

    @Slot(str)
    def on_download_started(self, _filename):
        if self.download_progress_dialog:
            self.download_progress_dialog.show()

    @Slot(str)
    def on_download_finished(self, path: str) -> None:
        # Bound QObject slots route worker signals to the GUI thread. Lambdas
        # without a receiver context can otherwise manipulate widgets on a worker.
        self.currently_selected_hf_onnx["cache"] = path
        if self.download_progress_dialog:
            self.download_progress_dialog.close()
            self.download_progress_dialog = None
        self.model_signal.emit(path)
        self.update_message_label(info_message=f"Downloaded model to {path}")

    @Slot(str)
    def on_download_failed(self, message: str) -> None:
        if self.download_progress_dialog:
            self.download_progress_dialog.close()
            self.download_progress_dialog = None
        self.update_message_label(warn_message=f"Download failed: {message}")

    def cancel_download(self):
        if self.download_thread and self.download_thread.isRunning():
            self.download_thread.requestInterruption()
            self.update_message_label(info_message="Download canceled")
        if self.download_progress_dialog:
            self.download_progress_dialog.close()
            self.download_progress_dialog = None

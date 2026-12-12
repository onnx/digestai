# Copyright (c) ONNX Project Contributors
# SPDX-License-Identifier: Apache-2.0

import pytest
from PySide6.QtWidgets import QApplication


@pytest.fixture(scope="session")
def app():
    existing = QApplication.instance()
    application = existing or QApplication([])
    quit_on_close = application.quitOnLastWindowClosed()
    application.setQuitOnLastWindowClosed(False)
    yield application
    application.setQuitOnLastWindowClosed(quit_on_close)
    if existing is None:
        application.closeAllWindows()
        application.quit()

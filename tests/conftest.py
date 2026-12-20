"""Shared test fixtures."""

import pytest

from PySide6.QtWidgets import QApplication


@pytest.fixture(scope="session")
def qt_app() -> QApplication:
    application = QApplication.instance()

    if application is None:
        application = QApplication([])

    if not isinstance(application, QApplication):
        raise RuntimeError(
            "An incompatible Qt application already exists."
        )

    return application
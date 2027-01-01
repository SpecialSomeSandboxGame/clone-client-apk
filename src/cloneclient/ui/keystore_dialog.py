"""Ask for the name and password of a new keystore."""

from __future__ import annotations

import secrets
import string

from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from cloneclient.infrastructure.keystore import validate_key_password
from cloneclient.services.keystore_service import KeystoreService
from cloneclient.shared.errors import InputError

PASSWORD_LENGTH = 16


def generate_password() -> str:
    letters = string.ascii_letters + string.digits
    return "".join(secrets.choice(letters) for _ in range(PASSWORD_LENGTH))


class NewKeystoreDialog(QDialog):
    def __init__(self, service: KeystoreService, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._service = service
        self.setObjectName("page")
        self.setWindowTitle("New keystore")
        self.setMinimumWidth(460)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(8)

        layout.addWidget(self._text("Name", "fieldLabel"))
        self.name_edit = QLineEdit(service.suggest_name())
        layout.addWidget(self.name_edit)

        layout.addWidget(self._text("Password", "fieldLabel"))
        self.password_edit = QLineEdit(generate_password())
        self.copy_button = QPushButton("Copy")
        row = QHBoxLayout()
        row.setSpacing(8)
        row.addWidget(self.password_edit, 1)
        row.addWidget(self.copy_button)
        layout.addLayout(row)
        layout.addWidget(
            self._text(
                "This password was made for you, you can change it. The app remembers it, "
                "so you will not be asked again. Copy it somewhere safe as a backup.",
                "muted",
            )
        )
        self.error = self._text("", "error")
        self.error.hide()
        layout.addWidget(self.error)

        self.create_button = QPushButton("Create")
        self.create_button.setObjectName("primary")
        self.create_button.setDefault(True)
        cancel = QPushButton("Cancel")
        cancel.setObjectName("secondary")
        buttons = QHBoxLayout()
        buttons.setSpacing(8)
        buttons.addStretch(1)
        buttons.addWidget(cancel)
        buttons.addWidget(self.create_button)
        layout.addSpacing(8)
        layout.addLayout(buttons)

        self.copy_button.clicked.connect(self._copy)
        self.create_button.clicked.connect(self._submit)
        cancel.clicked.connect(self.reject)

    @staticmethod
    def _text(text: str, name: str) -> QLabel:
        label = QLabel(text)
        label.setObjectName(name)
        label.setWordWrap(True)
        return label

    def _copy(self) -> None:
        QGuiApplication.clipboard().setText(self.password_edit.text())
        self.copy_button.setText("Copied")

    def _submit(self) -> None:
        name = self.name_edit.text().strip()
        try:
            if self._service.path_for(name).exists():
                raise InputError(f"A keystore named {name} already exists.")
            validate_key_password(self.password_edit.text())
        except InputError as exc:
            self.error.setText(str(exc))
            self.error.show()
            return
        self.accept()

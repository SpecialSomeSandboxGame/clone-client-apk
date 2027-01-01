"""Describe a release keystore the operator can choose from a list."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from cloneclient.shared.constants import DEFAULT_KEYSTORE_ALIAS


@dataclass(frozen=True)
class KeystoreProfile:
    path: Path
    alias: str = DEFAULT_KEYSTORE_ALIAS
    # Excluded from repr so a logged profile never exposes the password.
    password: str | None = field(default=None, repr=False)
    saved: bool = False

    @property
    def ready(self) -> bool:
        return self.password is not None and self.path.is_file()

"""List, create, and unlock the keystores that sign APKs."""

from __future__ import annotations

import logging
import re
from pathlib import Path

from cloneclient.domain.keystore_profile import KeystoreProfile
from cloneclient.infrastructure.keystore import (
    default_keystore_path,
    ensure_keystore,
    find_aliases,
)
from cloneclient.infrastructure.keystore_store import KeystoreStore, same_file
from cloneclient.infrastructure.toolchain import Toolchain
from cloneclient.shared.constants import DEFAULT_KEYSTORE_ALIAS
from cloneclient.shared.errors import InputError

logger = logging.getLogger("cloneclient.keystores")

KEYSTORE_SUFFIXES = {".jks", ".keystore"}
DEFAULT_NAME = "growtopia"


class KeystoreService:
    def __init__(self, store: KeystoreStore, folder: Path | None = None) -> None:
        self._store = store
        self._folder = folder or default_keystore_path().parent

    def profiles(self) -> tuple[KeystoreProfile, ...]:
        """Return saved keystores, then files in the app folder without a password."""
        profiles: list[KeystoreProfile] = []
        try:
            profiles.extend(self._store.load())
        except OSError as exc:
            logger.warning("could not read the keystore list: %s", exc)
        files = sorted(self._folder.iterdir()) if self._folder.is_dir() else []
        for path in files:
            if path.suffix.lower() not in KEYSTORE_SUFFIXES or not path.is_file():
                continue
            if not any(same_file(path, profile.path) for profile in profiles):
                profiles.append(KeystoreProfile(path))
        return tuple(profiles)

    def suggest_name(self) -> str:
        name = DEFAULT_NAME
        number = 2
        while self.path_for(name).exists():
            name = f"{DEFAULT_NAME}-{number}"
            number += 1
        return name

    def path_for(self, name: str) -> Path:
        """Return the file for a new keystore name."""
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,40}", name):
            raise InputError("Use letters, digits, - and _ for the name.")
        return self._folder / f"{name}.jks"

    def create(self, name: str, password: str) -> Path:
        path = self.path_for(name)
        if path.exists():
            raise InputError(f"A keystore named {name} already exists.")
        ensure_keystore(path, password, DEFAULT_KEYSTORE_ALIAS, Toolchain.discover())
        self.save(path, DEFAULT_KEYSTORE_ALIAS, password)
        return path

    def find_aliases(self, path: Path, password: str) -> tuple[str, ...]:
        return find_aliases(path, password, Toolchain.discover())

    def save(self, path: Path, alias: str, password: str) -> None:
        try:
            self._store.save(path, alias, password)
        except OSError as exc:
            raise InputError(f"The password could not be saved: {exc}") from exc
        logger.info("keystore saved: %s", path)

    def check(self, profile: KeystoreProfile) -> None:
        """Reject a keystore that the saved password no longer opens."""
        aliases = self.find_aliases(profile.path, profile.password or "")
        if profile.alias not in aliases:
            raise InputError("The saved signing key is no longer in this keystore.")

    def forget(self, path: Path) -> None:
        self._store.remove(path)

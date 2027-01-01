"""Persist known keystores and their encrypted passwords."""

from __future__ import annotations

import json
import logging
import os
from pathlib import Path

from cloneclient.domain.keystore_profile import KeystoreProfile
from cloneclient.infrastructure.paths import user_data_dir
from cloneclient.infrastructure.secret_box import seal, unseal
from cloneclient.shared.constants import DEFAULT_KEYSTORE_ALIAS
from cloneclient.shared.errors import ToolError

logger = logging.getLogger("cloneclient.keystores")


def same_file(first: Path, second: Path) -> bool:
    return _key(first) == _key(second)


def _key(path: Path) -> str:
    return os.path.normcase(os.path.abspath(path))


class KeystoreStore:
    def __init__(self, path: Path | None = None) -> None:
        self._path = path if path is not None else user_data_dir() / "keystores.json"

    def load(self) -> tuple[KeystoreProfile, ...]:
        profiles: list[KeystoreProfile] = []
        for entry in self._read():
            password: str | None
            try:
                password = unseal(entry["secret"])
            except ToolError as exc:
                # The entry stays selectable, the operator types the password
                # once more and the next save replaces the unreadable secret.
                logger.warning("saved keystore password is unreadable: %s", exc)
                password = None
            profiles.append(KeystoreProfile(Path(entry["path"]), entry["alias"], password, True))
        return tuple(profiles)

    def save(self, path: Path, alias: str, password: str) -> None:
        entry = {"path": os.path.abspath(path), "alias": alias, "secret": seal(password)}
        others = [item for item in self._read() if not same_file(Path(item["path"]), path)]
        self._write([entry, *others])

    def remove(self, path: Path) -> None:
        self._write([item for item in self._read() if not same_file(Path(item["path"]), path)])

    def _read(self) -> list[dict[str, str]]:
        try:
            data = json.loads(self._path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return []
        except ValueError:
            # Keep the damaged file, it may hold the only copy of a password.
            damaged = self._path.with_suffix(".damaged.json")
            logger.warning("keystore list is unreadable, moved to %s", damaged)
            self._path.replace(damaged)
            return []
        entries = data.get("keystores") if isinstance(data, dict) else None
        if not isinstance(entries, list):
            return []
        return [
            {
                "path": item["path"],
                "alias": item.get("alias") or DEFAULT_KEYSTORE_ALIAS,
                "secret": item["secret"],
            }
            for item in entries
            if isinstance(item, dict)
            and isinstance(item.get("path"), str)
            and isinstance(item.get("secret"), str)
        ]

    def _write(self, entries: list[dict[str, str]]) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self._path.with_suffix(".tmp")
        payload = json.dumps({"version": 1, "keystores": entries}, indent=2)
        temporary.write_text(payload + "\n", encoding="utf-8")
        temporary.replace(self._path)

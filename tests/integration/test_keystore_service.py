import json
import sys
from pathlib import Path

import pytest

from cloneclient.infrastructure.keystore_store import KeystoreStore
from cloneclient.infrastructure.toolchain import Toolchain
from cloneclient.services.keystore_service import KeystoreService
from cloneclient.shared.constants import DEFAULT_KEYSTORE_ALIAS
from cloneclient.shared.errors import InputError, ToolError

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="DPAPI needs Windows")


def _service(tmp_path: Path) -> KeystoreService:
    store = KeystoreStore(tmp_path / "keystores.json")
    return KeystoreService(store, tmp_path / "keystore")


def test_store_encrypts_and_restores_passwords(tmp_path: Path) -> None:
    store = KeystoreStore(tmp_path / "keystores.json")
    store.save(tmp_path / "a.jks", "one", "first secret")
    store.save(tmp_path / "b.jks", "two", "pässword")
    store.save(tmp_path / "A.JKS", "one", "replaced")

    text = (tmp_path / "keystores.json").read_text(encoding="utf-8")
    assert "first secret" not in text
    assert "replaced" not in text
    assert [(p.path.name, p.alias, p.password) for p in store.load()] == [
        ("A.JKS", "one", "replaced"),
        ("b.jks", "two", "pässword"),
    ]
    assert "replaced" not in repr(store.load())

    store.remove(tmp_path / "a.jks")
    assert [p.path.name for p in store.load()] == ["b.jks"]


def test_unreadable_secret_keeps_the_entry(tmp_path: Path) -> None:
    path = tmp_path / "keystores.json"
    entry = {"path": str(tmp_path / "a.jks"), "alias": "one", "secret": "AAAA"}
    path.write_text(json.dumps({"keystores": [entry]}), encoding="utf-8")

    (profile,) = KeystoreStore(path).load()
    assert profile.saved
    assert profile.password is None


def test_damaged_list_is_kept_aside(tmp_path: Path) -> None:
    path = tmp_path / "keystores.json"
    path.write_text("{broken", encoding="utf-8")

    assert KeystoreStore(path).load() == ()
    assert (tmp_path / "keystores.damaged.json").read_text(encoding="utf-8") == "{broken"


def test_profiles_include_files_without_a_saved_password(tmp_path: Path) -> None:
    service = _service(tmp_path)
    assert service.profiles() == ()

    (tmp_path / "keystore").mkdir()
    (tmp_path / "keystore" / "old.jks").write_bytes(b"x")
    (profile,) = service.profiles()
    assert (profile.path.name, profile.password, profile.saved) == ("old.jks", None, False)


def test_create_unlock_and_check_a_real_keystore(tmp_path: Path) -> None:
    try:
        Toolchain.discover()
    except ToolError as exc:
        pytest.skip(str(exc))
    service = _service(tmp_path)
    path = service.create("release", "testpass")

    (profile,) = service.profiles()
    assert (profile.path, profile.password, profile.saved) == (path, "testpass", True)
    service.check(profile)
    with pytest.raises(InputError, match="already exists"):
        service.create("release", "testpass")

    assert service.find_aliases(path, "testpass") == (DEFAULT_KEYSTORE_ALIAS,)
    with pytest.raises(InputError, match="Wrong password"):
        service.find_aliases(path, "wrongpass")
    (tmp_path / "text.jks").write_text("not a keystore", encoding="utf-8")
    with pytest.raises(InputError, match="could not be opened"):
        service.find_aliases(tmp_path / "text.jks", "testpass")

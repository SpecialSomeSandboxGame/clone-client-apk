import time
from pathlib import Path

from PIL import Image
from PySide6.QtWidgets import QMessageBox

from cloneclient.domain.apk import ApkInfo
from cloneclient.domain.keystore_profile import KeystoreProfile
from cloneclient.infrastructure.keystore_store import KeystoreStore
from cloneclient.services.inspect_service import InspectService
from cloneclient.services.keystore_service import KeystoreService
from cloneclient.services.repack_service import RepackService
from cloneclient.shared.constants import (
    NEW_PACKAGE,
    OLD_PACKAGE,
)
from cloneclient.shared.errors import CancelledError, InputError
from cloneclient.ui.keystore_dialog import NewKeystoreDialog
from cloneclient.ui.repackager_view import RepackagerView


def _info(source: Path) -> ApkInfo:
    return ApkInfo(
        source=source,
        package_name=OLD_PACKAGE,
        version_name="5.62",
        version_code="428",
        min_sdk=32,
        target_sdk=37,
        splits=(),
        abis=("arm64_v8a",),
        densities=("mdpi",),
        languages=("en",),
        has_obb=False,
        total_size=1024,
        occurrences=(),
        is_xapk=False,
    )


class _FakeKeystores:
    right_password = "correct1"

    def __init__(self, profiles: list[KeystoreProfile]) -> None:
        self.saved = profiles
        self.folder = Path()
        self.check_error: Exception | None = None

    def profiles(self) -> tuple[KeystoreProfile, ...]:
        return tuple(self.saved)

    def create(self, name: str, password: str) -> Path:
        path = self.folder / f"{name}.jks"
        path.write_bytes(b"x")
        self.save(path, "cloneclient", password)
        return path

    def find_aliases(self, path: Path, password: str) -> tuple[str, ...]:
        if password != self.right_password:
            raise InputError("Wrong password for this keystore.")
        return ("main",)

    def save(self, path: Path, alias: str, password: str) -> None:
        self.forget(path)
        self.saved.insert(0, KeystoreProfile(path, alias, password, True))

    def check(self, profile: KeystoreProfile) -> None:
        if self.check_error is not None:
            raise self.check_error

    def forget(self, path: Path) -> None:
        self.saved = [p for p in self.saved if p.path != path]


def _view(tmp_path: Path, repack_service=None, keystore_service=None) -> RepackagerView:
    if keystore_service is None:
        keystore = tmp_path / "test.jks"
        keystore.write_bytes(b"x")
        keystore_service = _FakeKeystores(
            [KeystoreProfile(keystore, password="secret", saved=True)]
        )
    keystore_service.folder = tmp_path
    view = RepackagerView(
        InspectService(),
        repack_service or RepackService(),
        keystore_service,
        settings_service=None,
        check_tools_on_start=False,
    )
    view._tools_ready = True
    view._tools_checked = True
    source = tmp_path / "input.xapk"
    source.write_bytes(b"x")
    view.input_edit.setText(str(source))
    view._info = _info(source)
    view.output_edit.setText(str(tmp_path / "out"))
    view._validate_form()
    return view


def test_repackager_validates_application_id(qtbot, tmp_path: Path) -> None:
    view = _view(tmp_path)
    qtbot.addWidget(view)

    view.package_edit.setText("bad-id")
    view._validate_form()
    assert not view.package_error.isHidden()
    assert not view.repack_button.isEnabled()

    view.package_edit.setText(NEW_PACKAGE)
    view._validate_form()
    assert view.repack_button.isEnabled()


def test_repackager_requires_same_package_length(qtbot, tmp_path: Path) -> None:
    view = _view(tmp_path)
    qtbot.addWidget(view)

    view.package_edit.setText("com.devrt.growtopia")
    view._validate_form()
    assert "exactly 20" in view.package_error.text()
    assert not view.repack_button.isEnabled()

    view.package_edit.setText(NEW_PACKAGE)
    view._validate_form()
    assert view.repack_button.isEnabled()


def test_repackager_requires_valid_app_name(qtbot, tmp_path: Path) -> None:
    view = _view(tmp_path)
    qtbot.addWidget(view)

    view.app_name_edit.setText("@bad")
    view._validate_form()
    assert not view.app_name_error.isHidden()
    assert not view.repack_button.isEnabled()

    view.app_name_edit.setText("Clone Client")
    view._validate_form()
    assert view.repack_button.isEnabled()


def test_repackager_requires_valid_icon(qtbot, tmp_path: Path) -> None:
    view = _view(tmp_path)
    qtbot.addWidget(view)

    bad = tmp_path / "bad.png"
    bad.write_text("not an image", encoding="utf-8")
    view.icon_edit.setText(str(bad))
    view._validate_form()
    assert not view.icon_error.isHidden()
    assert not view.repack_button.isEnabled()
    assert view.icon_preview.isHidden()

    icon = tmp_path / "icon.png"
    Image.new("RGBA", (256, 256), (20, 120, 200, 255)).save(icon)
    view.icon_edit.setText(str(icon))
    view._validate_form()
    assert view.icon_error.isHidden()
    assert view.repack_button.isEnabled()
    assert not view.icon_preview.isHidden()


def test_repackager_validates_server_endpoints(qtbot, tmp_path: Path) -> None:
    view = _view(tmp_path)
    qtbot.addWidget(view)

    view.server1_edit.setText("short")
    view._validate_form()
    assert not view.server1_error.isHidden()
    assert not view.repack_button.isEnabled()

    view.server1_edit.setText("www.example001.com")
    view.server2_edit.setText("www.example002.com")
    view._validate_form()
    assert view.server1_error.isHidden()
    assert view.repack_button.isEnabled()


def test_repackager_passes_appearance_to_service(qtbot, tmp_path: Path) -> None:
    class CaptureRepackService:
        def __init__(self) -> None:
            self.request = None

        def check_tools(self) -> str:
            return "ready"

        def repack(self, request, on_progress=None, on_log=None, cancel_event=None):
            self.request = request
            raise CancelledError("stop")

    service = CaptureRepackService()
    view = _view(tmp_path, service)
    qtbot.addWidget(view)
    icon = tmp_path / "icon.png"
    Image.new("RGBA", (256, 256), (20, 120, 200, 255)).save(icon)
    view.app_name_edit.setText("Clone Client")
    view.icon_edit.setText(str(icon))
    view.server1_edit.setText("www.example001.com")
    view.server2_edit.setText("www.example002.com")
    view._validate_form()
    assert view.repack_button.isEnabled()

    view.repack()
    qtbot.waitUntil(lambda: view._worker is None, timeout=3000)
    view.shutdown()

    assert service.request is not None
    assert service.request.app_name == "Clone Client"
    assert service.request.icon_path == icon
    assert service.request.server1 == "www.example001.com"
    assert service.request.server2 == "www.example002.com"


def test_repackager_cancel_returns_to_idle(qtbot, tmp_path: Path) -> None:
    class SlowRepackService:
        def check_tools(self) -> str:
            return "ready"

        def repack(self, request, on_progress=None, on_log=None, cancel_event=None):
            if on_progress is not None:
                on_progress(12, "Merging")
            while cancel_event is not None and not cancel_event.is_set():
                time.sleep(0.01)
            raise CancelledError("canceled")

    view = _view(tmp_path, SlowRepackService())
    qtbot.addWidget(view)
    view.show()

    view.repack()
    qtbot.waitUntil(lambda: not view.cancel_button.isHidden(), timeout=2000)
    view.cancel_button.click()
    qtbot.waitUntil(lambda: not view.is_busy(), timeout=3000)
    qtbot.waitUntil(lambda: view._worker is None, timeout=3000)
    view.shutdown()

    assert "cancel" in view.status.text().lower()
    assert view.result_title.text() == "Repack canceled"
    assert view.repack_button.isEnabled()


def _saved(path: Path, password: str) -> KeystoreProfile:
    path.write_bytes(b"x")
    return KeystoreProfile(path, "cloneclient", password, True)


def test_first_start_asks_for_a_keystore(qtbot, tmp_path: Path) -> None:
    view = _view(tmp_path, keystore_service=_FakeKeystores([]))
    qtbot.addWidget(view)

    assert view.keystore_combo.currentText() == "No keystore yet"
    assert view.unlock_panel.isHidden()
    assert not view.repack_button.isEnabled()

    view.create_keystore("growtopia", "generated1")
    qtbot.waitUntil(lambda: not view.is_busy(), timeout=5000)
    assert view.keystore_combo.currentText() == "growtopia"
    assert view.unlock_panel.isHidden()
    assert view.repack_button.isEnabled()


def test_saved_keystore_needs_no_input(qtbot, tmp_path: Path) -> None:
    service = _FakeKeystores([_saved(tmp_path / "a.jks", "first1")])
    view = _view(tmp_path, keystore_service=service)
    qtbot.addWidget(view)

    assert view.unlock_panel.isHidden()
    assert "first1" not in view.keystore_status.text()
    view.password_show.setChecked(True)
    assert view.keystore_status.text() == "Password: first1"
    assert view.repack_button.isEnabled()


def test_unlock_saves_only_the_right_password(qtbot, tmp_path: Path) -> None:
    path = tmp_path / "old.jks"
    path.write_bytes(b"x")
    service = _FakeKeystores([KeystoreProfile(path)])
    view = _view(tmp_path, keystore_service=service)
    qtbot.addWidget(view)
    assert not view.unlock_panel.isHidden()
    assert not view.repack_button.isEnabled()

    view.password_edit.setText("mistake")
    view.unlock_keystore()
    qtbot.waitUntil(lambda: not view.is_busy(), timeout=5000)
    assert view.password_error.text() == "Wrong password for this keystore."
    assert not view.password_error.isHidden()
    assert service.saved[0].password is None

    view.password_edit.setText(service.right_password)
    view.unlock_keystore()
    qtbot.waitUntil(lambda: not view.is_busy(), timeout=5000)
    assert view._keystore_profile() == KeystoreProfile(path, "main", service.right_password, True)
    assert view.unlock_panel.isHidden()
    assert view.password_error.isHidden()
    assert view.repack_button.isEnabled()


def test_missing_saved_keystore_blocks_repack(qtbot, tmp_path: Path) -> None:
    profile = _saved(tmp_path / "a.jks", "first1")
    profile.path.unlink()
    view = _view(tmp_path, keystore_service=_FakeKeystores([profile]))
    qtbot.addWidget(view)

    assert "missing" in view.keystore_status.text()
    assert view.unlock_panel.isHidden()
    assert not view.repack_button.isEnabled()


def test_stale_password_fails_before_the_repack(qtbot, tmp_path: Path) -> None:
    class Untouched(RepackService):
        def repack(self, *args, **kwargs):
            raise AssertionError("repack must not start")

    service = _FakeKeystores([_saved(tmp_path / "a.jks", "first1")])
    service.check_error = InputError("Wrong password for this keystore.")
    view = _view(tmp_path, Untouched(), service)
    qtbot.addWidget(view)
    view.repack()
    qtbot.waitUntil(lambda: not view.is_busy(), timeout=5000)

    assert view.result_detail.text() == "Wrong password for this keystore."
    assert all(status.text() == "Pending" for status in view.stage_status.values())


def test_forget_removes_only_the_saved_entry(qtbot, tmp_path: Path, monkeypatch) -> None:
    service = _FakeKeystores(
        [_saved(tmp_path / "a.jks", "first1"), _saved(tmp_path / "b.jks", "second2")]
    )
    view = _view(tmp_path, keystore_service=service)
    qtbot.addWidget(view)
    monkeypatch.setattr(QMessageBox, "question", lambda *args: QMessageBox.StandardButton.Yes)
    view.forget_keystore()

    assert (tmp_path / "a.jks").exists()
    assert view.keystore_combo.currentText() == "b"


def test_new_keystore_dialog_checks_the_input(qtbot, tmp_path: Path) -> None:
    folder = tmp_path / "keystore"
    folder.mkdir()
    (folder / "growtopia.jks").write_bytes(b"x")
    dialog = NewKeystoreDialog(KeystoreService(KeystoreStore(tmp_path / "list.json"), folder))
    qtbot.addWidget(dialog)
    assert dialog.name_edit.text() == "growtopia-2"
    assert len(dialog.password_edit.text()) == 16

    for name, password in (("growtopia", "secret1"), ("../bad", "secret1"), ("good", "123")):
        dialog.name_edit.setText(name)
        dialog.password_edit.setText(password)
        dialog.create_button.click()
        assert not dialog.error.isHidden()
        assert dialog.result() == 0
    dialog.password_edit.setText("secret1")
    dialog.create_button.click()
    assert dialog.result() == 1

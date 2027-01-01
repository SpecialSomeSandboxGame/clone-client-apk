"""Encrypt small secrets for the current Windows account with DPAPI.

Windows derives the key from the user login, so the application has no key of
its own to store. A copied file cannot be opened by another account or PC.
"""

from __future__ import annotations

import base64
import ctypes
import sys
from ctypes import wintypes

from cloneclient.shared.errors import ToolError

CRYPTPROTECT_UI_FORBIDDEN = 0x1


class _Blob(ctypes.Structure):
    _fields_ = [("size", wintypes.DWORD), ("data", ctypes.POINTER(ctypes.c_char))]


def seal(text: str) -> str:
    return base64.b64encode(_crypt("CryptProtectData", text.encode("utf-8"))).decode("ascii")


def unseal(sealed: str) -> str:
    try:
        return _crypt("CryptUnprotectData", base64.b64decode(sealed, validate=True)).decode("utf-8")
    except ValueError as exc:
        raise ToolError("stored secret is damaged") from exc


def _crypt(function_name: str, data: bytes) -> bytes:
    if sys.platform != "win32":
        raise ToolError("saving passwords is supported on Windows only")
    function = getattr(ctypes.WinDLL("crypt32", use_last_error=True), function_name)
    function.argtypes = [
        ctypes.POINTER(_Blob),
        ctypes.c_void_p,
        ctypes.c_void_p,
        ctypes.c_void_p,
        ctypes.c_void_p,
        wintypes.DWORD,
        ctypes.POINTER(_Blob),
    ]
    function.restype = wintypes.BOOL
    local_free = ctypes.WinDLL("kernel32").LocalFree
    local_free.argtypes = [ctypes.c_void_p]
    local_free.restype = ctypes.c_void_p

    buffer = ctypes.create_string_buffer(data, len(data))
    source = _Blob(len(data), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_char)))
    result = _Blob()
    if not function(
        ctypes.byref(source),
        None,
        None,
        None,
        None,
        CRYPTPROTECT_UI_FORBIDDEN,
        ctypes.byref(result),
    ):
        raise ToolError(f"Windows could not process the secret (error {ctypes.get_last_error()})")
    try:
        return ctypes.string_at(result.data, result.size)
    finally:
        local_free(result.data)

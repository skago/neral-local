"""macOS Keychain storage for provider credentials (LOCAL-P0-B §5.4).

Data-protection keychain through ctypes; the provider key never passes
through argv, env, or files. The service name is fixed; the account binds to
the vault id. Items are accessible only when unlocked and never sync via
iCloud. Probe helpers let `neral init` verify keychain availability without
storing any credential.
"""
from __future__ import annotations

import ctypes
import ctypes.util
import os

SERVICE = "com.neral.local"

_CLASS = "class"
_GENERIC_PASSWORD = "genp"
_ATTR_SERVICE = "svce"
_ATTR_ACCOUNT = "acct"
_ATTR_ACCESSIBLE = "acctc"
_VALUE_DATA = "v_Data"
_RETURN_DATA = "r_Data"
_RETURN_ATTRIBUTES = "r_Attributes"
_USE_DP_KEYCHAIN = "u_ProtectKeychain"
_ACCESSIBLE_WHEN_UNLOCKED_THIS_DEVICE_ONLY = "akpu"

_ERR_SEC_SUCCESS = 0
_ERR_SEC_ITEM_NOT_FOUND = -25300
_ERR_SEC_DUPLICATE_ITEM = -25299


class KeychainError(RuntimeError):
    """Typed keychain failure; `code` is stable for tests/doctor output."""

    def __init__(self, code: str, status: int | None = None) -> None:
        self.code = code
        self.status = status
        super().__init__(f"{code} (osstatus={status})")


_CF = ctypes.CDLL(ctypes.util.find_library("CoreFoundation"))
_SEC = ctypes.CDLL(ctypes.util.find_library("Security"))

_CF.CFStringCreateWithCString.restype = ctypes.c_void_p
_CF.CFStringCreateWithCString.argtypes = [ctypes.c_void_p, ctypes.c_char_p,
                                          ctypes.c_uint32]
_CF.CFDataCreate.restype = ctypes.c_void_p
_CF.CFDataCreate.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_long]
_CF.CFDictionaryCreateMutable.restype = ctypes.c_void_p
_CF.CFDictionaryCreateMutable.argtypes = [ctypes.c_void_p, ctypes.c_long,
                                          ctypes.c_void_p, ctypes.c_void_p]
_CF.CFDictionarySetValue.restype = None
_CF.CFDictionarySetValue.argtypes = [ctypes.c_void_p, ctypes.c_void_p,
                                     ctypes.c_void_p]
_CF.CFDataGetLength.restype = ctypes.c_long
_CF.CFDataGetLength.argtypes = [ctypes.c_void_p]
_CF.CFDataGetBytePtr.restype = ctypes.c_void_p
_CF.CFDataGetBytePtr.argtypes = [ctypes.c_void_p]
_CF.CFRelease.restype = None
_CF.CFRelease.argtypes = [ctypes.c_void_p]

_SEC.SecItemAdd.restype = ctypes.c_int32
_SEC.SecItemAdd.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
_SEC.SecItemCopyMatching.restype = ctypes.c_int32
_SEC.SecItemCopyMatching.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
_SEC.SecItemUpdate.restype = ctypes.c_int32
_SEC.SecItemUpdate.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
_SEC.SecItemDelete.restype = ctypes.c_int32
_SEC.SecItemDelete.argtypes = [ctypes.c_void_p]

_KCF_BOOLEAN_TRUE = ctypes.c_void_p.in_dll(_CF, "kCFBooleanTrue")
_UTF8 = 0x08000100  # kCFStringEncodingUTF8
_DP_TRUE = _CF.CFStringCreateWithCString(None, _USE_DP_KEYCHAIN.encode(), _UTF8)


class _CFDictionaryKeyCallBacks(ctypes.Structure):
    _fields_ = [("version", ctypes.c_long),
                ("retain", ctypes.c_void_p),
                ("release", ctypes.c_void_p),
                ("copyDescription", ctypes.c_void_p),
                ("equal", ctypes.c_void_p),
                ("hash", ctypes.c_void_p)]


class _CFDictionaryValueCallBacks(ctypes.Structure):
    _fields_ = [("version", ctypes.c_long),
                ("retain", ctypes.c_void_p),
                ("release", ctypes.c_void_p),
                ("copyDescription", ctypes.c_void_p),
                ("equal", ctypes.c_void_p)]


# CFType-keyed dictionaries: keys/values are compared and retained by
# content (CFEqual/CFHash), which SecItem requires.
_KEY_CALLBACKS = _CFDictionaryKeyCallBacks.in_dll(
    _CF, "kCFTypeDictionaryKeyCallBacks")
_VALUE_CALLBACKS = _CFDictionaryValueCallBacks.in_dll(
    _CF, "kCFTypeDictionaryValueCallBacks")


def _cfstr(value: str) -> ctypes.c_void_p:
    return _CF.CFStringCreateWithCString(None, value.encode(), _UTF8)


def _pair(name: str, value: str) -> tuple[ctypes.c_void_p, ctypes.c_void_p]:
    return (_cfstr(name), _cfstr(value))


def _dict(pairs: list[tuple[ctypes.c_void_p, ctypes.c_void_p]]) -> ctypes.c_void_p:
    d = _CF.CFDictionaryCreateMutable(None, 0,
                                      ctypes.byref(_KEY_CALLBACKS),
                                      ctypes.byref(_VALUE_CALLBACKS))
    for key, value in pairs:
        _CF.CFDictionarySetValue(d, key, value)
    return d


def _release(handle: ctypes.c_void_p) -> None:
    if handle:
        _CF.CFRelease(handle)


def set_key(account: str, value: bytes) -> None:
    """Create or replace the keychain item; key material stays in memory.

    When a duplicate item exists but cannot be updated (its access trust
    belongs to an earlier binary — the recurring macOS authorization
    prompt after ad-hoc-signed rebuilds), the stale item is deleted and
    re-created under the CURRENT binary's access identity. Re-saving the
    key from the product therefore always restores silent access.
    """
    data = _CF.CFDataCreate(None, value, len(value))
    attributes = _dict([
        _pair(_CLASS, _GENERIC_PASSWORD),
        _pair(_ATTR_SERVICE, SERVICE),
        _pair(_ATTR_ACCOUNT, account),
        _pair(_ATTR_ACCESSIBLE, _ACCESSIBLE_WHEN_UNLOCKED_THIS_DEVICE_ONLY),
        (_cfstr(_VALUE_DATA), data),
        (_DP_TRUE, _KCF_BOOLEAN_TRUE),
    ])
    status = _SEC.SecItemAdd(attributes, None)
    if status == _ERR_SEC_DUPLICATE_ITEM:
        update = _dict([(_cfstr(_VALUE_DATA), data)])
        search = _dict([
            _pair(_CLASS, _GENERIC_PASSWORD),
            _pair(_ATTR_SERVICE, SERVICE),
            _pair(_ATTR_ACCOUNT, account),
            (_DP_TRUE, _KCF_BOOLEAN_TRUE),
        ])
        status = _SEC.SecItemUpdate(search, update)
        _release(update)
        _release(search)
        if status != _ERR_SEC_SUCCESS:
            try:
                delete_key(account)
            except KeychainError:
                pass  # the stale item may be invisible to this binary
            status = _SEC.SecItemAdd(attributes, None)
    _release(attributes)
    _release(data)
    if status != _ERR_SEC_SUCCESS:
        raise KeychainError("keychain.write_failed", status)


def has_key(account: str) -> bool:
    """True when an item exists for the account — WITHOUT decrypting it.

    Attribute-only query (no r_Data): access control gates the secret
    bytes, not the attributes, so this never triggers the macOS
    authorization prompt. After a rebuild whose signature no longer
    matches, the item is simply reported absent for this binary — the
    honest state the product can act on ("re-save your key"), instead
    of popping a password dialog on every Settings load.
    """
    query = _dict([
        _pair(_CLASS, _GENERIC_PASSWORD),
        _pair(_ATTR_SERVICE, SERVICE),
        _pair(_ATTR_ACCOUNT, account),
        (_cfstr(_RETURN_ATTRIBUTES), _KCF_BOOLEAN_TRUE),
        (_DP_TRUE, _KCF_BOOLEAN_TRUE),
    ])
    result = ctypes.c_void_p()
    status = _SEC.SecItemCopyMatching(query, ctypes.byref(result))
    _release(query)
    if status == _ERR_SEC_ITEM_NOT_FOUND:
        return False
    if status != _ERR_SEC_SUCCESS:
        raise KeychainError("keychain.read_failed", status)
    _release(result)
    return True


def get_key(account: str) -> bytes:
    """Return the stored secret bytes or raise ItemNotFound."""
    query = _dict([
        _pair(_CLASS, _GENERIC_PASSWORD),
        _pair(_ATTR_SERVICE, SERVICE),
        _pair(_ATTR_ACCOUNT, account),
        (_cfstr(_RETURN_DATA), _KCF_BOOLEAN_TRUE),
        (_DP_TRUE, _KCF_BOOLEAN_TRUE),
    ])
    result = ctypes.c_void_p()
    status = _SEC.SecItemCopyMatching(query, ctypes.byref(result))
    _release(query)
    if status == _ERR_SEC_ITEM_NOT_FOUND:
        raise KeychainError("keychain.item_not_found", status)
    if status != _ERR_SEC_SUCCESS:
        raise KeychainError("keychain.read_failed", status)
    try:
        return ctypes.string_at(_CF.CFDataGetBytePtr(result),
                                _CF.CFDataGetLength(result))
    finally:
        _release(result)


def delete_key(account: str) -> bool:
    """Delete the item; True when something was deleted."""
    query = _dict([
        _pair(_CLASS, _GENERIC_PASSWORD),
        _pair(_ATTR_SERVICE, SERVICE),
        _pair(_ATTR_ACCOUNT, account),
        (_DP_TRUE, _KCF_BOOLEAN_TRUE),
    ])
    status = _SEC.SecItemDelete(query)
    _release(query)
    if status in (_ERR_SEC_SUCCESS, _ERR_SEC_ITEM_NOT_FOUND):
        return status == _ERR_SEC_SUCCESS
    raise KeychainError("keychain.delete_failed", status)


def probe_keychain(vault_id: str) -> dict:
    """Write/read/delete a random probe item; never stores a credential.

    Returns an availability receipt; failures are reported, not raised, so
    `neral init` can surface keychain problems without crashing. Probe
    failures abort init before any Vault write (fail-closed ordering).
    """
    account = f"init-probe-{vault_id[:12]}"
    payload = os.urandom(32)
    try:
        try:
            delete_key(account)
        except KeychainError:
            pass
        set_key(account, payload)
        if get_key(account) != payload:
            raise KeychainError("keychain.probe_mismatch")
        return {"keychain_available": True, "service": SERVICE}
    except KeychainError as exc:
        return {"keychain_available": False, "error": exc.code,
                "osstatus": exc.status}
    finally:
        try:
            delete_key(account)
        except KeychainError:
            pass

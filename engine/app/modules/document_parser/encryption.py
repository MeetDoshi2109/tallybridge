"""
Encrypted-file detection and in-memory decryption for bank statements.

Security contract (do not weaken):
  * The password is accepted as a plain function argument only. It is never
    written to the database, never written to disk, never placed in logs, and
    never attached to the ORM models. It lives solely in the local scope of the
    decryption call.
  * Decrypted output is returned as an in-memory ``bytes`` buffer. We never
    write the decrypted plaintext back to disk; parsers read straight from the
    buffer so the cleartext exists only transiently in process memory.

Supported protected formats: PDF (via PyPDF2), XLSX & XLS (OLE / ECMA-376
encryption via msoffcrypto-tool).
"""
import io
import logging
from pathlib import Path

from app.core.exceptions import (
    CorruptedFileError,
    FileAccessError,
    InvalidPasswordError,
)

logger = logging.getLogger(__name__)

# File types that can carry a password.
PROTECTABLE_TYPES = frozenset({"PDF", "XLSX", "XLS"})

_OLE_SIGNATURE = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"


def _read_bytes(path: str | Path) -> bytes:
    try:
        return Path(path).read_bytes()
    except FileNotFoundError as exc:
        raise FileAccessError() from exc
    except PermissionError as exc:
        raise FileAccessError(
            "The uploaded file could not be opened because the server was denied "
            "access to it. Please upload it again."
        ) from exc
    except OSError as exc:
        raise CorruptedFileError() from exc


# --------------------------------------------------------------------- detection

def is_encrypted(path: str | Path, file_type: str) -> bool:
    """Return True when the file is password-protected.

    Raises CorruptedFileError when the file is damaged and FileAccessError when
    it cannot be read at all. Never raises for a merely *unprotected* file.
    """
    ft = (file_type or "").upper()
    if ft == "PDF":
        return _pdf_is_encrypted(path)
    if ft in ("XLSX", "XLS"):
        return _office_is_encrypted(path)
    return False


def _pdf_is_encrypted(path: str | Path) -> bool:
    raw = _read_bytes(path)
    # Be lenient about leading garbage before the %PDF marker.
    if b"%PDF" not in raw[:1024]:
        if b"/Encrypt" in raw[:8192]:
            return True
        raise CorruptedFileError()
    try:
        from PyPDF2 import PdfReader
    except ImportError:  # pragma: no cover - dependency is pinned in requirements
        return b"/Encrypt" in raw[:8192]
    try:
        reader = PdfReader(io.BytesIO(raw))
    except Exception as exc:
        if b"/Encrypt" in raw[:8192]:
            return True
        raise CorruptedFileError() from exc
    return bool(reader.is_encrypted)


def _office_is_encrypted(path: str | Path) -> bool:
    raw = _read_bytes(path)
    # Only OLE compound files can be encrypted by Office. A plain .xlsx is a ZIP
    # archive with the PK signature and is therefore never encrypted.
    if raw[:8] != _OLE_SIGNATURE:
        return False
    try:
        import msoffcrypto
    except ImportError:
        # Without the library we can still recognise the OLE header, but cannot
        # prove encryption; assume unprotected so the normal parser runs.
        logger.warning("msoffcrypto-tool not installed — cannot inspect Excel encryption.")
        return False
    try:
        office = msoffcrypto.OfficeFile(io.BytesIO(raw))
    except Exception:
        return False
    try:
        return bool(office.is_encrypted())
    except Exception:
        return False


# -------------------------------------------------------------------- decryption

def decrypt_to_bytes(path: str | Path, file_type: str, password: str) -> bytes:
    """Return the decrypted file content as an in-memory ``bytes`` buffer.

    Raises:
      InvalidPasswordError  – the password does not unlock the file.
      CorruptedFileError    – the file is damaged or uses unsupported encryption.
      FileAccessError       – the file cannot be read.
    """
    ft = (file_type or "").upper()
    if ft == "PDF":
        return _decrypt_pdf(path, password)
    if ft in ("XLSX", "XLS"):
        return _decrypt_office(path, password)
    raise CorruptedFileError()


def _decrypt_office(path: str | Path, password: str) -> bytes:
    raw = _read_bytes(path)
    if raw[:8] != _OLE_SIGNATURE:
        return raw  # not an OLE container → nothing to decrypt
    try:
        import msoffcrypto
        from msoffcrypto.exceptions import DecryptionError, InvalidKeyError
    except ImportError as exc:  # pragma: no cover
        raise CorruptedFileError(
            "Password-protected Excel files need an extra component that is not "
            "installed on the server. Please use an unprotected export instead."
        ) from exc

    try:
        office = msoffcrypto.OfficeFile(io.BytesIO(raw))
    except Exception as exc:
        raise CorruptedFileError() from exc
    if not office.is_encrypted():
        return raw
    try:
        office.load_key(password=password or "")
    except InvalidKeyError as exc:
        raise InvalidPasswordError() from exc
    except DecryptionError as exc:
        raise InvalidPasswordError() from exc
    except Exception as exc:
        raise InvalidPasswordError() from exc
    try:
        out = io.BytesIO()
        office.decrypt(out)
        return out.getvalue()
    except DecryptionError as exc:
        raise InvalidPasswordError() from exc
    except Exception as exc:
        raise CorruptedFileError() from exc


def _decrypt_pdf(path: str | Path, password: str) -> bytes:
    raw = _read_bytes(path)
    try:
        from PyPDF2 import PdfReader, PdfWriter
    except ImportError as exc:  # pragma: no cover
        raise CorruptedFileError() from exc
    try:
        reader = PdfReader(io.BytesIO(raw))
    except Exception as exc:
        raise CorruptedFileError() from exc
    if not reader.is_encrypted:
        return raw
    try:
        result = reader.decrypt(password or "")
    except Exception as exc:
        raise InvalidPasswordError() from exc
    if not result:
        raise InvalidPasswordError()
    try:
        writer = PdfWriter()
        for page in reader.pages:
            writer.add_page(page)
        out = io.BytesIO()
        writer.write(out)
        return out.getvalue()
    except Exception as exc:
        raise CorruptedFileError() from exc

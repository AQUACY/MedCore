"""MIME from magic bytes — the filename extension is ignored."""

from __future__ import annotations

import zipfile
from io import BytesIO

PDF = b"%PDF"
PNG = b"\x89PNG\r\n\x1a\n"
JPEG = b"\xff\xd8\xff"
TIFF_LE = b"II*\x00"
TIFF_BE = b"MM\x00*"
ZIP = b"PK\x03\x04"
OLE = b"\xd0\xcf\x11\xe0"

MIME_PDF = "application/pdf"
MIME_DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
MIME_PPTX = "application/vnd.openxmlformats-officedocument.presentationml.presentation"
MIME_XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
MIME_PPT = "application/vnd.ms-powerpoint"
MIME_XLS = "application/vnd.ms-excel"
MIME_DOC = "application/msword"
MIME_PNG = "image/png"
MIME_JPEG = "image/jpeg"
MIME_TIFF = "image/tiff"
MIME_MD = "text/markdown"
MIME_TXT = "text/plain"
MIME_CSV = "text/csv"
MIME_BIN = "application/octet-stream"


def sniff_mime(data: bytes, declared: str | None = None, filename: str | None = None) -> str:
    if not data:
        return (declared or MIME_BIN).split(";")[0].strip() or MIME_BIN
    head = data[:16]
    if head.startswith(PDF):
        return MIME_PDF
    if head.startswith(PNG):
        return MIME_PNG
    if head.startswith(JPEG):
        return MIME_JPEG
    if head.startswith(TIFF_LE) or head.startswith(TIFF_BE):
        return MIME_TIFF
    if head.startswith(ZIP):
        kind = _zip_office_kind(data)
        if kind:
            return kind
        return "application/zip"
    if head.startswith(OLE):
        ext = (filename or "").lower()
        if ext.endswith(".xls"):
            return MIME_XLS
        if ext.endswith(".ppt"):
            return MIME_PPT
        if ext.endswith(".doc"):
            return MIME_DOC
        return declared or MIME_BIN
    if _looks_like_text(data):
        sample = data[:800].decode("utf-8", errors="ignore")
        name = (filename or "").lower()
        if name.endswith(".csv") or "," in sample.split("\n", 1)[0]:
            return MIME_CSV
        if sample.lstrip().startswith("#") or name.endswith(".md"):
            return MIME_MD
        return MIME_TXT
    if declared and declared != "application/octet-stream":
        return declared.split(";")[0].strip()
    return MIME_BIN


def _zip_office_kind(data: bytes) -> str | None:
    try:
        with zipfile.ZipFile(BytesIO(data)) as zf:
            names = zf.namelist()
    except zipfile.BadZipFile:
        return None
    if "word/document.xml" in names:
        return MIME_DOCX
    if "ppt/presentation.xml" in names:
        return MIME_PPTX
    if "xl/workbook.xml" in names:
        return MIME_XLSX
    return None


def _looks_like_text(data: bytes) -> bool:
    sample = data[:4096]
    if b"\x00" in sample:
        return False
    try:
        sample.decode("utf-8")
    except UnicodeDecodeError:
        return False
    return True

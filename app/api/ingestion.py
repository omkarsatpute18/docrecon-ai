import logging

from pathlib import Path
from typing import BinaryIO
from uuid import uuid4

import fitz
from PIL import Image

from app.database import transaction

from app.repository import (
    digest,
    save_extraction,
    set_job,
)

from pipeline.orchestrator import process_document


logger = logging.getLogger(__name__)


MAX_UPLOAD_BYTES = 10 * 1024 * 1024

MAX_PDF_PAGES = 3
MAX_PAGE_POINTS = 1200

MAX_IMAGE_PIXELS = 25_000_000
MAX_IMAGE_SIDE = 8000


IMAGE_FORMATS = {
    ".png": "PNG",
    ".jpg": "JPEG",
    ".jpeg": "JPEG",
}


class UploadError(Exception):

    def __init__(
        self,
        status_code: int,
        message: str,
    ):
        super().__init__(message)
        self.status_code = status_code


def validate_content(path: Path) -> None:

    try:

        if path.suffix == ".pdf":

            with fitz.open(str(path)) as pdf:

                if not pdf.is_pdf or pdf.needs_pass:
                    raise UploadError(
                        422,
                        "Invalid or encrypted PDF.",
                    )

                if not 1 <= len(pdf) <= MAX_PDF_PAGES:
                    raise UploadError(
                        422,
                        "PDF must contain 1–3 pages.",
                    )

                for page in pdf:

                    if not (
                        0 < page.rect.width <= MAX_PAGE_POINTS
                        and
                        0 < page.rect.height <= MAX_PAGE_POINTS
                    ):
                        raise UploadError(
                            422,
                            "PDF page dimensions exceed limits.",
                        )

        else:

            with Image.open(path) as image:

                if image.format != IMAGE_FORMATS[path.suffix]:
                    raise UploadError(
                        422,
                        "Image format does not match extension.",
                    )

                width, height = image.size

                if (
                    width * height > MAX_IMAGE_PIXELS
                    or max(width, height) > MAX_IMAGE_SIDE
                ):
                    raise UploadError(
                        422,
                        "Image dimensions exceed limits.",
                    )

                image.verify()

    except UploadError:
        raise

    except Exception as exc:
        raise UploadError(
            422,
            "Unreadable document.",
        ) from exc


def store_upload(
    stream: BinaryIO,
    filename: str,
    upload_dir: Path,
    role: str,
) -> tuple[str, Path]:

    suffix = Path(filename).suffix.lower()

    if suffix not in {".pdf", *IMAGE_FORMATS}:

        raise UploadError(
            415,
            "Only PDF, PNG and JPEG are supported.",
        )

    prefix = (
        "inv"
        if role == "invoice"
        else "po"
    )

    document_id = f"{prefix}-{uuid4().hex}"

    upload_dir.mkdir(
        parents=True,
        exist_ok=True,
    )

    path = upload_dir / f"{document_id}{suffix}"

    size = 0
    created = False

    try:

        with path.open("xb") as target:

            created = True

            while chunk := stream.read(64 * 1024):

                size += len(chunk)

                if size > MAX_UPLOAD_BYTES:
                    raise UploadError(
                        413,
                        "Document exceeds 10 MiB limit.",
                    )

                target.write(chunk)

        if size == 0:
            raise UploadError(
                422,
                "Document is empty.",
            )

        validate_content(path)

        return document_id, path

    except Exception:

        if created:
            path.unlink(missing_ok=True)

        raise


def ingest_document(
    db_path: Path,
    stream: BinaryIO,
    filename: str,
    role: str,
) -> dict:

    if not db_path.is_file():

        raise UploadError(
            503,
            "Initialize the database before uploading.",
        )

    upload_dir = (
        db_path.parent /
        f"{db_path.stem}_uploads"
    )

    document_id, path = store_upload(
        stream,
        filename,
        upload_dir,
        role,
    )

    try:

        with transaction(db_path) as conn:

            set_job(
                conn,
                document_id,
                role,
                "processing",
            )

    except Exception:

        path.unlink(missing_ok=True)
        raise

    try:

        before = digest(path)

        result = process_document(
            path,
            mode="ocr_only",
            document_id=document_id,
        )

        if digest(path) != before:

            raise ValueError(
                "Source changed during extraction"
            )

        document = result.get("document")

        state = (
            "completed"
            if (
                result["status"] == "extracted"
                and document is not None
                and document["document_type"] == role
            )
            else "needs_review"
        )

        with transaction(db_path) as conn:

            save_extraction(
                conn,
                document_id,
                role,
                path,
                result,
                before,
            )

            set_job(
                conn,
                document_id,
                role,
                state,
            )

    except Exception as exc:

        logger.exception(
            "Processing failed for %s",
            document_id,
        )

        state = "failed"

        with transaction(db_path) as conn:

            set_job(
                conn,
                document_id,
                role,
                state,
                (
                    f"{type(exc).__name__}: "
                    "document processing failed"
                ),
            )

    return {
        "document_id": document_id,
        "role": role,
        "state": state,
    }
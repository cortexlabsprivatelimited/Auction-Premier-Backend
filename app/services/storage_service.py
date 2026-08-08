import io
import uuid

from fastapi import UploadFile
from PIL import Image
from supabase import Client

from app.errors import validation_error

MAX_UPLOAD_BYTES = 2 * 1024 * 1024
MAX_DIMENSION = 320
ALLOWED_CONTENT_TYPES = {"image/png", "image/jpeg", "image/webp", "image/gif"}


async def upload_image(supabase_admin: Client, bucket: str, user_id: str, file: UploadFile) -> str:
    if file.content_type not in ALLOWED_CONTENT_TYPES:
        raise validation_error("Only PNG, JPEG, WEBP, or GIF images are allowed.")

    raw = await file.read()
    if len(raw) > MAX_UPLOAD_BYTES:
        raise validation_error("Image must be smaller than 2MB.")

    resized, content_type, extension = _resize(raw)
    path = f"{user_id}/{uuid.uuid4()}.{extension}"

    supabase_admin.storage.from_(bucket).upload(path, resized, {"content-type": content_type})
    return supabase_admin.storage.from_(bucket).get_public_url(path)


def _resize(raw: bytes) -> tuple[bytes, str, str]:
    try:
        image = Image.open(io.BytesIO(raw))
        image.load()
    except Exception as exc:
        raise validation_error("Uploaded file is not a valid image.") from exc

    image.thumbnail((MAX_DIMENSION, MAX_DIMENSION))
    is_png = image.mode in ("RGBA", "P")
    output = io.BytesIO()
    if is_png:
        image.save(output, format="PNG")
        return output.getvalue(), "image/png", "png"

    image = image.convert("RGB")
    image.save(output, format="JPEG", quality=85)
    return output.getvalue(), "image/jpeg", "jpg"

"""Decode untrusted uploads into plain RGB images."""

import io
import re
from dataclasses import dataclass

from PIL import ExifTags, Image, ImageOps

from app.core.errors import ApiError

ALLOWED_FORMATS = ("JPEG", "PNG")
# 16-bit and floating-point greyscale files: converting them to 8 bits silently clips them.
UNSUPPORTED_MODES = ("I", "F")
MAX_FILENAME_LENGTH = 120
# Larger photos are reduced before the analysis. The model works on far fewer pixels, and was
# built with 700 px images.
MAX_SIDE = 1600


def display_filename(name: str | None) -> str:
    """Keep the last path component, printable characters only. Never used as a path."""
    base = re.split(r"[\\/]", name or "")[-1]
    cleaned = "".join(c for c in base if c.isprintable()).strip()
    return cleaned[-MAX_FILENAME_LENGTH:] or "image"


@dataclass(frozen=True)
class Photo:
    image: Image.Image  # upright, RGB, at most MAX_SIDE pixels wide and high
    file_format: str
    upload_size: tuple[int, int]  # upright, before the reduction


def decode_image(data: bytes, max_megapixels: int) -> Photo:
    """Decode an upload, or raise a 4xx ApiError.

    The content decides, not the file name or the declared type. Dimensions are read from the
    header and checked before any pixel is decoded. The result carries no metadata: phone
    photos contain GPS positions.
    """
    if not data:
        raise ApiError(422, "EMPTY_FILE", "The file is empty.")
    try:
        image = Image.open(io.BytesIO(data), formats=ALLOWED_FORMATS)
    except Image.DecompressionBombError as error:
        raise _too_many_pixels(max_megapixels) from error
    except (OSError, SyntaxError, ValueError) as error:
        raise ApiError(
            415, "UNSUPPORTED_FILE_TYPE", "The file is not a readable JPEG or PNG image."
        ) from error

    with image:
        file_format = "PNG" if image.format == "PNG" else "JPEG"  # MPO phone photos are JPEG
        width, height = image.size
        if width * height > max_megapixels * 1_000_000:
            raise _too_many_pixels(max_megapixels)
        if image.mode.startswith(UNSUPPORTED_MODES):
            raise ApiError(
                422, "UNSUPPORTED_BIT_DEPTH", "Only images with 8 bits per channel are supported."
            )
        try:
            reduced = _load_reduced(image)
            sideways = image.getexif().get(ExifTags.Base.Orientation, 1) >= 5
            upright = ImageOps.exif_transpose(reduced)
        except (OSError, SyntaxError, ValueError) as error:
            raise ApiError(422, "CORRUPTED_IMAGE", "The image is damaged or incomplete.") from error
    return Photo(
        # A new object, so that no metadata of the upload follows the pixels.
        Image.frombytes("RGB", upright.size, upright.tobytes()),
        file_format,
        (height, width) if sideways else (width, height),
    )


def _load_reduced(image: Image.Image) -> Image.Image:
    """Never hold more full-size copies than needed: Pillow uses 4 bytes per pixel, and the
    server has 512 MB for everything."""
    image.draft(None, (MAX_SIDE, MAX_SIDE))  # JPEG only: decode at 1/2, 1/4 or 1/8
    if image.has_transparency_data:
        layers = image if image.mode == "RGBA" else image.convert("RGBA")
        if layers.getchannel("A").getextrema()[0] < 255:
            raise ApiError(
                422, "TRANSPARENT_IMAGE", "Images with transparent areas are not supported."
            )
    if max(image.size) > MAX_SIDE and image.mode in ("RGB", "RGBA", "L"):
        image.thumbnail((MAX_SIDE, MAX_SIDE))  # before the conversion, which makes a copy
    rgb = image.convert("RGB")
    rgb.thumbnail((MAX_SIDE, MAX_SIDE))  # palettes and other modes cannot be averaged before
    return rgb


def _too_many_pixels(max_megapixels: int) -> ApiError:
    return ApiError(
        422, "TOO_MANY_PIXELS", f"The image has more than {max_megapixels} million pixels."
    )

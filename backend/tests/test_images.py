import io

import numpy as np
import pytest
from PIL import Image

from app.core.errors import ApiError
from app.services.images import MAX_SIDE, decode_image, display_filename
from tests.factories import file_bytes, nut

ORIENTATION, GPS = 0x0112, 0x8825


def rejected(data: bytes, megapixels: int = 20) -> tuple[int, str]:
    with pytest.raises(ApiError) as caught:
        decode_image(data, megapixels)
    return caught.value.status_code, caught.value.code


@pytest.mark.parametrize("mode", ["RGB", "L", "RGBA", "P"])
def test_png_modes_are_converted_to_rgb(mode):
    photo = decode_image(file_bytes(nut(300).convert(mode)), 20)

    assert (photo.image.mode, photo.image.size, photo.file_format) == ("RGB", (300, 300), "PNG")


def test_phone_photo_is_turned_upright_and_loses_its_metadata():
    exif = Image.Exif()
    exif[ORIENTATION] = 6  # the camera was held sideways
    exif.get_ifd(GPS)[1] = "N"
    photo = Image.new("RGB", (400, 300))
    photo.paste((255, 255, 255), (0, 0, 400, 20))  # top edge of the stored pixels

    decoded = decode_image(file_bytes(photo, "JPEG", exif=exif), 20)
    image = decoded.image

    assert (image.size, decoded.upload_size) == ((300, 400), (300, 400))
    assert np.asarray(image)[:, -10:].mean() > 200  # that edge is now on the right
    assert dict(image.getexif()) == {}
    assert "exif" not in image.info


def test_multi_picture_phone_jpeg_is_accepted():
    data = file_bytes(nut(300), "MPO", save_all=True, append_images=[nut(100)])

    photo = decode_image(data, 20)

    assert (photo.image.size, photo.file_format) == ((300, 300), "JPEG")


@pytest.mark.parametrize(
    ("file_format", "mode"),
    [("PNG", "RGB"), ("PNG", "RGBA"), ("PNG", "P"), ("PNG", "L"), ("JPEG", "RGB")],
)
def test_large_photos_are_reduced_before_the_analysis(file_format, mode):
    photo = decode_image(file_bytes(nut(3300).convert(mode), file_format), 20)

    assert photo.image.size == (MAX_SIDE, MAX_SIDE)
    assert photo.upload_size == (3300, 3300)
    expected = nut(MAX_SIDE).convert("L") if mode == "L" else nut(MAX_SIDE)
    assert np.abs(np.asarray(photo.image, float) - expected.convert("RGB")).mean() < 2


def test_small_photos_keep_their_exact_pixels():
    photo = decode_image(file_bytes(nut(700)), 20)

    assert np.array_equal(np.asarray(photo.image), np.asarray(nut(700)))


def test_large_sideways_photo_reports_its_upright_size():
    exif = Image.Exif()
    exif[ORIENTATION] = 6

    photo = decode_image(file_bytes(Image.new("RGB", (4000, 3000)), "JPEG", exif=exif), 20)

    assert (photo.image.size, photo.upload_size) == ((1200, 1600), (3000, 4000))


def test_refused_files():
    png = file_bytes(nut(300))
    deep = Image.fromarray(np.zeros((300, 300), np.uint16))
    transparent = nut(300).convert("RGBA")
    transparent.putpixel((0, 0), (0, 0, 0, 0))

    assert rejected(b"") == (422, "EMPTY_FILE")
    assert rejected(b"<svg></svg>") == (415, "UNSUPPORTED_FILE_TYPE")
    assert rejected(file_bytes(nut(300), "GIF")) == (415, "UNSUPPORTED_FILE_TYPE")
    assert rejected(png[: len(png) // 2]) == (422, "CORRUPTED_IMAGE")
    assert rejected(file_bytes(deep)) == (422, "UNSUPPORTED_BIT_DEPTH")
    assert rejected(file_bytes(transparent)) == (422, "TRANSPARENT_IMAGE")


def test_dimensions_are_checked_before_decoding(monkeypatch):
    data = file_bytes(Image.new("L", (2000, 1000)))
    monkeypatch.setattr(Image.Image, "convert", lambda *_: pytest.fail("pixels were decoded"))

    assert rejected(data, megapixels=1) == (422, "TOO_MANY_PIXELS")


def test_decompression_bomb_is_refused():
    buffer = io.BytesIO()
    Image.new("1", (20_000, 20_000)).save(buffer, "PNG")

    assert rejected(buffer.getvalue()) == (422, "TOO_MANY_PIXELS")


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("nut.png", "nut.png"),
        ("../../etc/passwd", "passwd"),
        ("C:\\photos\\écrou 1.jpg", "écrou 1.jpg"),
        ("a\x00b\n.png", "ab.png"),
        (None, "image"),
        ("x" * 500, "x" * 120),
    ],
)
def test_display_filename(name, expected):
    assert display_filename(name) == expected

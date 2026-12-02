from io import BytesIO
import pytest
from PIL import Image
from backend.images import prepare_image, ImageUploadError, HEIF_ENABLED


def image_bytes(fmt, **kwargs):
    out = BytesIO()
    Image.new("RGB", (30, 20), "blue").save(out, format=fmt, **kwargs)
    return out.getvalue()


@pytest.mark.parametrize("fmt,extension", [("JPEG", ".jpg"), ("PNG", ".png")])
def test_supported_formats(fmt, extension):
    raw = image_bytes(fmt)
    image = prepare_image(BytesIO(raw))
    assert image.extension == extension
    assert (image.width, image.height) == (30, 20)
    with Image.open(BytesIO(image.content)) as stored:
        stored.load()
        assert stored.mode == "RGB"
        assert stored.format in ("JPEG", "PNG")
    if fmt in ("JPEG", "PNG"):
        assert raw == image.content


def test_exif_rotation():
    exif = Image.Exif()
    exif[274] = 6
    image = prepare_image(BytesIO(image_bytes("JPEG", exif=exif)))
    assert (image.width, image.height) == (20, 30)
    with Image.open(BytesIO(image.content)) as stored:
        assert stored.getexif().get(274, 1) == 1


def test_corrupt_image():
    with pytest.raises(ImageUploadError, match="Invalid image file"):
        prepare_image(BytesIO(b"not an image"))


@pytest.mark.parametrize("fmt", ["GIF", "WEBP", "BMP"])
def test_unsupported_formats_rejected(fmt):
    with pytest.raises(ImageUploadError) as err:
        prepare_image(BytesIO(image_bytes(fmt)))
    assert err.value.status_code == 415


def test_size_limit(monkeypatch):
    monkeypatch.setattr("backend.images.MAX_IMAGE_BYTES", 10)
    with pytest.raises(ImageUploadError) as err:
        prepare_image(BytesIO(b"x" * 11))
    assert err.value.status_code == 413


def test_pixel_limit(monkeypatch):
    monkeypatch.setattr("backend.images.MAX_IMAGE_PIXELS", 100)
    with pytest.raises(ImageUploadError) as err:
        prepare_image(BytesIO(image_bytes("PNG")))
    assert err.value.status_code == 413


@pytest.mark.skipif(not HEIF_ENABLED, reason="Install pillow-heif to test HEIF")
def test_heif():
    image = prepare_image(BytesIO(image_bytes("HEIF")))
    assert image.extension == ".jpg"
    assert (image.width, image.height) == (30, 20)

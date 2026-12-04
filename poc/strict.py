"""Independent checks for the stored, lossless FACELOCK Strict result."""

from io import BytesIO
from PIL import Image, ImageChops, ImageOps

MAX_PIXELS = 1024 * 1024
MAX_EDGE = 1280


def read_image(data: bytes, *, mask: bool = False) -> Image.Image:
    with Image.open(BytesIO(data), formats=("PNG",) if mask else ("PNG", "JPEG", "WEBP")) as image:
        if image.width * image.height > MAX_PIXELS or max(image.size) > MAX_EDGE:
            raise ValueError("Image exceeds the pilot size limit")
        if getattr(image, "n_frames", 1) != 1:
            raise ValueError("Only still images are accepted")
        if mask:
            if image.mode not in {"1", "L"} or "transparency" in image.info:
                raise ValueError("Masks must be opaque grayscale PNGs")
            grayscale = image.convert("L")
            histogram = grayscale.histogram()
            if not histogram[0] or not histogram[255] or sum(histogram[1:255]):
                raise ValueError("Masks must contain black and white only")
            return grayscale
        if "A" in image.getbands() or "transparency" in image.info:
            raise ValueError("The original must be opaque")
        return ImageOps.exif_transpose(image).convert("RGB")


def validate_masks(original: Image.Image, protected: Image.Image, edit: Image.Image) -> None:
    if original.size != protected.size or original.size != edit.size:
        raise ValueError("Original and masks must have identical oriented dimensions")
    if ImageChops.multiply(protected, edit).getbbox():
        raise ValueError("Protected pixels cannot appear in the edit mask")


def write_png(image: Image.Image) -> bytes:
    buffer = BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def qa_report(original: Image.Image, saved_png: bytes, protected: Image.Image, edit: Image.Image) -> dict:
    """Compare the decoded bytes that will be returned, channel by channel."""
    with Image.open(BytesIO(saved_png), formats=("PNG",)) as saved:
        if saved.mode != "RGB" or saved.size != original.size:
            raise ValueError("Unexpected format or dimensions in stored portrait")
        differences = ImageChops.difference(original, saved)
    red, green, blue = differences.split()
    maximum = ImageChops.lighter(ImageChops.lighter(red, green), blue)
    protected_delta = ImageChops.multiply(maximum, protected).histogram()
    edit_delta = ImageChops.multiply(maximum, edit).histogram()
    return {
        "protected_pixels": protected.histogram()[255],
        "protected_pixels_changed": sum(protected_delta[1:]),
        "protected_max_channel_delta": max(i for i, count in enumerate(protected_delta) if count),
        "edited_pixels_changed": sum(edit_delta[1:]),
    }


def protect_and_verify(original: Image.Image, stitched: Image.Image, protected: Image.Image, edit: Image.Image):
    validate_masks(original, protected, edit)
    if stitched.size != original.size:
        raise ValueError("Stitch output changed the canvas dimensions")
    result = stitched.convert("RGB")
    result.paste(original, mask=protected)
    data = write_png(result)
    report = qa_report(original, data, protected, edit)
    if report["protected_pixels_changed"] or not report["edited_pixels_changed"]:
        raise ValueError("Output failed Strict pixel checks")
    return data, report

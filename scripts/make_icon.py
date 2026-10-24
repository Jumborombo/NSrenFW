"""Generate the NSrenFW application icon (build-time only)."""

from pathlib import Path

from PIL import Image, ImageDraw


def make_icon(size: int = 256) -> Image.Image:
    image = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)

    margin = size * 0.045
    radius = size * 0.22
    draw.rounded_rectangle(
        [margin, margin, size - margin, size - margin],
        radius=radius,
        fill=(15, 15, 23, 255),
        outline=(157, 78, 221, 255),
        width=max(1, int(size * 0.025)),
    )

    center_x, center_y = size * 0.52, size * 0.50
    ring_radius = size * 0.33
    draw.ellipse(
        [
            center_x - ring_radius,
            center_y - ring_radius,
            center_x + ring_radius,
            center_y + ring_radius,
        ],
        outline=(5, 217, 232, 255),
        width=max(1, int(size * 0.035)),
    )

    triangle_radius = size * 0.21
    draw.polygon(
        [
            (center_x - triangle_radius * 0.65, center_y - triangle_radius),
            (center_x - triangle_radius * 0.65, center_y + triangle_radius),
            (center_x + triangle_radius, center_y),
        ],
        fill=(255, 42, 109, 255),
    )
    return image


def main() -> None:
    root = Path(__file__).resolve().parent.parent
    output = root / "assets" / "icon.ico"
    output.parent.mkdir(parents=True, exist_ok=True)
    sizes = [16, 24, 32, 48, 64, 128, 256]
    base = make_icon(256)
    base.save(output, format="ICO", sizes=[(size, size) for size in sizes])
    print(f"Wrote {output}")


if __name__ == "__main__":
    main()

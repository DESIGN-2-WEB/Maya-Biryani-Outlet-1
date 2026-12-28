"""Build the logo and the app icons from the restaurant's banner logo.

    python scripts/make_app_icons.py

Reads brand/logo-original.png (the yellow and indigo banner), redraws it in
its two flat colours with clean edges and writes public/icons/:

    wordmark.webp                the lettering alone, transparent around it
                                 (login page, on yellow)
    logo-192.png, logo-512.png   the lettering on a framed yellow tile
    logo-maskable-512.png        the same with the lettering inside the safe
                                 zone, for phones that crop icons themselves
    logo-64.png                  browser tab icon: a plain M, because the full
                                 name cannot be read that small

and public/favicon.ico (16, 32 and 48 px), which browsers and search
engines ask for by that name.

The boxes below are pixel positions in the banner: measure them again if the
original is replaced with a sharper file.
"""

from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "brand" / "logo-original.png"
OUT = ROOT / "public" / "icons"
FAVICON = ROOT / "public" / "favicon.ico"

YELLOW = (250, 223, 18)
INDIGO = (48, 29, 119)
SCALE = 4  # work large, scale down once for clean edges

NAME_BOX = (344, 80, 990, 312)  # MAAYA BIRYANI
FULL_BOX = (344, 80, 990, 388)  # with AN ANDHRA ORIGINAL below
ORNAMENT = (600, 282, 740, 312)  # top of the flourish that reaches into NAME_BOX


def ink_mask(img: Image.Image, box: tuple[int, int, int, int]) -> Image.Image:
    """The indigo parts of a box as a mask (255 = indigo), SCALE times larger."""
    # Red separates the two colours best: 250 in the yellow, about 50 in the indigo.
    red = img.convert("RGB").crop(box).getchannel("R")
    big = red.resize((red.width * SCALE, red.height * SCALE), Image.LANCZOS).filter(ImageFilter.GaussianBlur(SCALE / 2))
    return big.point(lambda v: max(0, min(255, round((150 - v) * 4 + 128))))


def region(mask: Image.Image, point: tuple[int, int]) -> Image.Image:
    """The connected yellow area around a point, as a mask."""
    flat = mask.point(lambda v: 255 if v > 127 else 0)
    ImageDraw.floodfill(flat, point, 100)
    return flat.point(lambda v: 255 if v == 100 else 0)


def cutout(img: Image.Image, box: tuple[int, int, int, int]) -> Image.Image:
    """The lettering in a box, transparent outside its indigo outline."""
    ink = ink_mask(img, box)
    outside = region(ink, (0, 0)).filter(ImageFilter.MaxFilter(9))
    alpha = Image.composite(ink, Image.new("L", ink.size, 255), outside)
    colour = Image.composite(Image.new("RGB", ink.size, INDIGO), Image.new("RGB", ink.size, YELLOW), ink)
    colour.paste(INDIGO, mask=outside)
    colour.putalpha(alpha)
    return colour.crop(alpha.getbbox())


def fit(art: Image.Image, width: int) -> Image.Image:
    return art.resize((width, round(art.height * width / art.width)), Image.LANCZOS)


def centred(canvas: Image.Image, art: Image.Image) -> Image.Image:
    canvas.alpha_composite(art, ((canvas.width - art.width) // 2, (canvas.height - art.height) // 2))
    return canvas


def tile(name: Image.Image, size: int = 1024) -> Image.Image:
    """The name on a yellow tile with the banner's indigo frame."""
    canvas = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(canvas)
    for inset, radius, colour in ((0, 150, YELLOW), (22, 130, INDIGO), (66, 90, YELLOW), (82, 76, INDIGO), (92, 68, YELLOW)):
        draw.rounded_rectangle((inset, inset, size - 1 - inset, size - 1 - inset), radius, fill=colour)
    return centred(canvas, fit(name, int(size * 0.78)))


def letter_icon(size: int = 768) -> Image.Image:
    """A plain indigo M on yellow. The logo's own ornate M turns to mush at
    16 px, so this one is drawn on a 16 x 16 grid to stay sharp."""
    u = size / 16
    canvas = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(canvas)
    draw.rounded_rectangle((0, 0, size - 1, size - 1), 3 * u, fill=YELLOW)
    m = [(2, 13), (2, 3), (5, 3), (8, 7.5), (11, 3), (14, 3), (14, 13), (11, 13), (11, 7.4), (8, 11.6), (5, 7.4), (5, 13)]
    draw.polygon([(x * u, y * u) for x, y in m], fill=INDIGO)
    return canvas


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    banner = Image.open(SOURCE)
    plain = banner.convert("RGB")
    plain.paste(YELLOW, ORNAMENT)
    name = cutout(plain, NAME_BOX)

    fit(cutout(banner, FULL_BOX), 720).save(OUT / "wordmark.webp", quality=90, method=6)

    icon = tile(name)
    for size in (512, 192):
        icon.resize((size, size), Image.LANCZOS).save(OUT / f"logo-{size}.png", optimize=True)

    # Maskable: launchers may crop to a circle of 80% of the width.
    maskable = centred(Image.new("RGBA", (1024, 1024), YELLOW + (255,)), fit(name, 740))
    maskable.resize((512, 512), Image.LANCZOS).save(OUT / "logo-maskable-512.png", optimize=True)

    small = letter_icon()
    small.resize((64, 64), Image.LANCZOS).save(OUT / "logo-64.png", optimize=True)
    small.save(FAVICON, sizes=[(16, 16), (32, 32), (48, 48)])
    print("icons written to", OUT.relative_to(ROOT), "and", FAVICON.relative_to(ROOT))


if __name__ == "__main__":
    main()

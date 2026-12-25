"""Draw the console icon: near-black field, the dial's rings, one green arc.
Same palette as the page (--cyan #5BE49B, --green #A6F7C9, from the /c skin)."""
import math
from PIL import Image, ImageDraw

BLACK = (4, 7, 5, 255)
ARC   = (91, 228, 155, 255)   # --cyan, the bright core
LITE  = (166, 247, 201, 255)  # --green-ish, major ticks and the dot
DIM1  = (91, 228, 155, 150)
DIM2  = (91, 228, 155, 80)
DIM3  = (91, 228, 155, 55)


def draw(size, ss=4, simple=False):
    S = size * ss
    img = Image.new("RGBA", (S, S), BLACK)
    d = ImageDraw.Draw(img)

    def ring(r, w, color):
        x0 = S / 2 - r * S
        d.ellipse([x0, x0, S - x0, S - x0], outline=color, width=max(1, int(w * S)))

    ring(0.440, 0.013, DIM1)
    if not simple:
        ring(0.352, 0.008, DIM2)
        ring(0.210, 0.008, DIM3)
        for i in range(12):
            a = math.radians(i * 30 - 90)
            major = (i % 3 == 0)
            r0, r1 = (0.366, 0.424) if major else (0.380, 0.414)
            w = 0.014 if major else 0.006
            col = LITE if major else DIM2
            d.line([S / 2 + r0 * S * math.cos(a), S / 2 + r0 * S * math.sin(a),
                    S / 2 + r1 * S * math.cos(a), S / 2 + r1 * S * math.sin(a)],
                   fill=col, width=max(1, int(w * S)))
    # the arc: 140 degrees of the outer ring, from -110 to +30
    r = 0.440
    box = [S / 2 - r * S, S / 2 - r * S, S / 2 + r * S, S / 2 + r * S]
    d.arc(box, start=-110, end=30, fill=ARC, width=max(2, int(0.023 * S)))
    # round the arc ends
    for ang in (-110, 30):
        a = math.radians(ang)
        cx, cy = S / 2 + r * S * math.cos(a), S / 2 + r * S * math.sin(a)
        rad = 0.0115 * S
        d.ellipse([cx - rad, cy - rad, cx + rad, cy + rad], fill=ARC)
    if not simple:
        rad = 0.032 * S
        d.ellipse([S / 2 - rad, S / 2 - rad, S / 2 + rad, S / 2 + rad], fill=LITE)
    return img.resize((size, size), Image.LANCZOS)


def draw_maskable(size=512, ss=4):
    """Same art, pulled in to 72% so an Android/macOS mask can crop the corners safely."""
    inner = draw(int(size * 0.72), ss=ss)
    img = Image.new("RGBA", (size, size), BLACK)
    off = (size - inner.size[0]) // 2
    img.paste(inner, (off, off), inner)
    return img


if __name__ == "__main__":
    draw(512).save("icon-512.png")
    draw(192).save("icon-192.png")
    draw(180).save("apple-touch-icon.png")
    draw(32, simple=True).save("favicon-32.png")
    draw(16, simple=True).save("favicon-16.png")
    draw(48, simple=True).save("favicon.ico")
    draw_maskable(512).save("icon-maskable-512.png")
    # a preview sheet so the shapes can be looked at side by side
    sheet = Image.new("RGBA", (760, 260), (18, 18, 18, 255))
    x = 20
    for s in (192, 96, 48, 32, 16):
        im = draw(s)
        sheet.paste(im, (x, 20 + (192 - s) // 2), im)
        x += s + 24
    sheet.save("icon-preview.png")
    print("icons written")

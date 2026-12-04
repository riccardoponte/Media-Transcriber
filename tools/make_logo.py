"""Genera il logo di Media Transcriber (PNG, ICO, SVG) in assets/.

Disegno: quadrato arrotondato con gradiente ciano -> blu elettrico -> viola
e forma d'onda sonora a barre bianche, coerente con l'interfaccia.
"""
import os

from PIL import Image, ImageDraw, ImageFilter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "assets")
os.makedirs(OUT, exist_ok=True)

S = 1024
STOPS = [(0.0, (34, 211, 238)), (0.5, (40, 123, 255)), (1.0, (139, 92, 246))]
BARS = [0.26, 0.48, 0.74, 0.56, 0.92, 0.56, 0.74, 0.48, 0.26]


def color_at(t):
    for (t0, c0), (t1, c1) in zip(STOPS, STOPS[1:]):
        if t <= t1:
            k = (t - t0) / (t1 - t0)
            return tuple(int(c0[i] + (c1[i] - c0[i]) * k) for i in range(3))
    return STOPS[-1][1]


def render(size=S):
    k = 2
    W = size * k
    # gradiente diagonale (alto-sinistra -> basso-destra)
    lut = [color_at(i / 255) for i in range(256)]
    g = Image.linear_gradient("L").rotate(45, expand=True)
    m = g.size[0]
    c = int(m * 0.2071)
    g = g.crop((c, c, m - c, m - c)).resize((W, W))
    grad = Image.merge("RGB", [g.point([lut[i][ch] for i in range(256)]) for ch in range(3)])
    mask = Image.new("L", (W, W), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, W - 1, W - 1], radius=int(W * 0.24), fill=255)
    img = Image.new("RGBA", (W, W), (0, 0, 0, 0))
    img.paste(grad, (0, 0), mask)

    # barre con leggero bagliore
    bars = Image.new("RGBA", (W, W), (0, 0, 0, 0))
    d = ImageDraw.Draw(bars)
    n = len(BARS)
    span = W * 0.58
    step = span / n
    bw = step * 0.52
    x0 = (W - span) / 2 + (step - bw) / 2
    for i, h in enumerate(BARS):
        x = x0 + i * step
        hh = W * 0.30 * h
        d.rounded_rectangle([x, W / 2 - hh, x + bw, W / 2 + hh], radius=bw / 2,
                            fill=(255, 255, 255, 255))
    glow = bars.filter(ImageFilter.GaussianBlur(W * 0.02))
    img.alpha_composite(Image.composite(glow, Image.new("RGBA", (W, W)), mask))
    img.alpha_composite(bars)
    return img.resize((size, size), Image.LANCZOS)


def main():
    big = render(S)
    big.save(os.path.join(OUT, "logo.png"))
    for s in (256, 64, 40):
        big.resize((s, s), Image.LANCZOS).save(os.path.join(OUT, f"logo_{s}.png"))
    big.save(os.path.join(OUT, "app.ico"),
             sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])

    n = len(BARS)
    step = 58 / n
    bw = step * 0.52
    x0 = 21 + (step - bw) / 2
    rects = "".join(
        f'<rect x="{x0 + i * step:.2f}" y="{50 - 30 * h:.2f}" width="{bw:.2f}" '
        f'height="{60 * h:.2f}" rx="{bw / 2:.2f}" fill="#fff"/>' for i, h in enumerate(BARS))
    svg = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100">'
           '<defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="1">'
           '<stop offset="0" stop-color="#22D3EE"/><stop offset=".5" stop-color="#287BFF"/>'
           '<stop offset="1" stop-color="#8B5CF6"/></linearGradient></defs>'
           f'<rect width="100" height="100" rx="24" fill="url(#g)"/>{rects}</svg>')
    with open(os.path.join(OUT, "logo.svg"), "w", encoding="utf-8") as fh:
        fh.write(svg)
    print("ok", OUT)


if __name__ == "__main__":
    main()

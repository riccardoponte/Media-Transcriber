"""Genera il logo di Media Transcriber (PNG, ICO, SVG) in assets/.

Disegno: quadrato arrotondato con gradiente viola -> ciano, forma d'onda
sonora a barre che si trasforma in righe di testo (audio -> trascrizione).
"""
import os

from PIL import Image, ImageDraw

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "assets")
os.makedirs(OUT, exist_ok=True)

S = 1024
C1 = (139, 92, 246)   # viola #8B5CF6
C2 = (34, 211, 238)   # ciano #22D3EE
BARS = [0.30, 0.55, 0.85, 0.62, 0.95, 0.48, 0.70]
LINES = [0.62, 0.44, 0.54]


def lerp(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def render(size=S):
    k = 4  # supersampling
    W = size * k
    # gradiente diagonale: viola in basso a sinistra, ciano in alto a destra
    g = Image.linear_gradient("L").rotate(-45, expand=True, fillcolor=0)
    m = g.size[0]
    c = int(m * 0.2071)  # ritaglia il quadrato centrale inscritto
    g = g.crop((c, c, m - c, m - c)).resize((W, W))
    grad = Image.composite(Image.new("RGB", (W, W), C2), Image.new("RGB", (W, W), C1), g)
    mask = Image.new("L", (W, W), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, W - 1, W - 1], radius=int(W * 0.23), fill=255)
    img = Image.new("RGBA", (W, W), (0, 0, 0, 0))
    img.paste(grad, (0, 0), mask)

    d = ImageDraw.Draw(img)
    white = (255, 255, 255, 255)
    soft = (255, 255, 255, 170)
    # barre della forma d'onda (metà sinistra)
    n = len(BARS)
    left, right = W * 0.17, W * 0.56
    bw = (right - left) / (n * 1.75)
    cy = W * 0.50
    for i, h in enumerate(BARS):
        x = left + i * bw * 1.75
        hh = W * 0.52 * h / 2
        d.rounded_rectangle([x, cy - hh, x + bw, cy + hh], radius=bw / 2, fill=white)
    # righe di testo (metà destra)
    lx = W * 0.62
    lh = W * 0.075
    for j, ln in enumerate(LINES):
        y = W * 0.35 + j * lh * 1.75
        d.rounded_rectangle([lx, y, lx + W * 0.30 * ln / 0.62, y + lh],
                            radius=lh / 2, fill=white if j == 0 else soft)
    return img.resize((size, size), Image.LANCZOS)


def main():
    big = render(S)
    big.save(os.path.join(OUT, "logo.png"))
    big.resize((256, 256), Image.LANCZOS).save(os.path.join(OUT, "logo_256.png"))
    big.resize((64, 64), Image.LANCZOS).save(os.path.join(OUT, "logo_64.png"))
    big.resize((40, 40), Image.LANCZOS).save(os.path.join(OUT, "logo_40.png"))
    big.save(os.path.join(OUT, "app.ico"),
             sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])

    # SVG equivalente (README / web)
    n = len(BARS)
    left, right = 0.17, 0.56
    bw = (right - left) / (n * 1.75)
    rects = []
    for i, h in enumerate(BARS):
        x = (left + i * bw * 1.75) * 100
        hh = 52 * h / 2
        rects.append(f'<rect x="{x:.2f}" y="{50 - hh:.2f}" width="{bw * 100:.2f}" '
                     f'height="{2 * hh:.2f}" rx="{bw * 50:.2f}" fill="#fff"/>')
    for j, ln in enumerate(LINES):
        y = 35 + j * 7.5 * 1.75
        rects.append(f'<rect x="62" y="{y:.2f}" width="{30 * ln / 0.62:.2f}" height="7.5" '
                     f'rx="3.75" fill="#fff" fill-opacity="{1 if j == 0 else 0.67}"/>')
    svg = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100">'
           '<defs><linearGradient id="g" x1="0" y1="1" x2="1" y2="0">'
           '<stop offset="0" stop-color="#8B5CF6"/><stop offset="1" stop-color="#22D3EE"/>'
           '</linearGradient></defs>'
           '<rect width="100" height="100" rx="23" fill="url(#g)"/>' + "".join(rects) + "</svg>")
    with open(os.path.join(OUT, "logo.svg"), "w", encoding="utf-8") as fh:
        fh.write(svg)
    print("ok", OUT)


if __name__ == "__main__":
    main()

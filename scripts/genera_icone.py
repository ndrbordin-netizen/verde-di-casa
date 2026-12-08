"""Genera le icone della PWA (una foglia bianca su fondo verde) con Pillow.

Uso:  python scripts/genera_icone.py
Crea i file in static/icone/. Serve solo se si vuole rifare le icone.
"""

from pathlib import Path

from PIL import Image, ImageDraw

CARTELLA = Path(__file__).resolve().parent.parent / "static" / "icone"
VERDE = (47, 107, 58)
BIANCO = (255, 255, 255)


def disegna(lato: int, margine_sicuro: float = 0.0, angoli: bool = True) -> Image.Image:
    """Disegna a 4x la dimensione e poi riduce, per bordi morbidi."""
    s = lato * 4
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    raggio = int(s * 0.22) if angoli else 0
    d.rounded_rectangle([0, 0, s - 1, s - 1], radius=raggio, fill=VERDE)

    # Area della foglia, ridotta per le icone "maskable" (Android ritaglia i bordi)
    m = s * (0.18 + margine_sicuro)
    area = s - 2 * m

    # Foglia: ellisse ruotata disegnata su un livello separato
    foglia = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    df = ImageDraw.Draw(foglia)
    cx, cy = s / 2, s / 2
    df.ellipse([cx - area * 0.24, cy - area * 0.48, cx + area * 0.24, cy + area * 0.40], fill=BIANCO)
    # Nervatura centrale (colore di fondo)
    df.line([(cx, cy - area * 0.36), (cx, cy + area * 0.36)], fill=VERDE, width=max(2, int(s * 0.022)))
    for k in (-0.18, 0.0, 0.18):
        y = cy + area * k
        df.line([(cx, y + area * 0.06), (cx - area * 0.15, y - area * 0.06)], fill=VERDE, width=max(2, int(s * 0.016)))
        df.line([(cx, y + area * 0.06), (cx + area * 0.15, y - area * 0.06)], fill=VERDE, width=max(2, int(s * 0.016)))
    # Gambo, disegnato prima della rotazione così resta attaccato alla foglia
    df.line([(cx, cy + area * 0.36), (cx, cy + area * 0.54)], fill=BIANCO, width=max(2, int(s * 0.035)))
    foglia = foglia.rotate(-35, resample=Image.BICUBIC, center=(cx, cy))
    img.alpha_composite(foglia)
    return img.resize((lato, lato), Image.LANCZOS)


def main() -> None:
    CARTELLA.mkdir(parents=True, exist_ok=True)
    disegna(192).save(CARTELLA / "icona-192.png")
    disegna(512).save(CARTELLA / "icona-512.png")
    # Maskable: fondo pieno fino ai bordi, disegno dentro la zona sicura
    disegna(512, margine_sicuro=0.08, angoli=False).save(CARTELLA / "icona-maskable-512.png")
    # iPhone: niente trasparenza, iOS arrotonda da solo gli angoli
    disegna(180, angoli=False).convert("RGB").save(CARTELLA / "apple-touch-icon.png")
    print(f"Icone create in {CARTELLA}")


if __name__ == "__main__":
    main()

"""Salvataggio delle foto: ridimensionate, ruotate correttamente, in JPEG.

Ogni foto viene salvata in due versioni nella cartella CARTELLA_FOTO:
- <nome>.jpg       lato lungo al massimo FOTO_LATO_MASSIMO (1600 px)
- <nome>_mini.jpg  miniatura per le griglie (FOTO_LATO_MINIATURA, 400 px)

I nomi sono casuali (uuid): non si possono indovinare e non contengono dati personali.
Le foto si leggono solo da loggati, tramite /api/foto/<nome>.
"""

import io
import re
import shutil
import uuid
from datetime import date, datetime
from pathlib import Path

from PIL import Image, ImageOps, UnidentifiedImageError

from app.config import impostazioni

try:
    # Foto HEIC dell'iPhone (se il browser non le converte già in JPEG)
    import pillow_heif

    pillow_heif.register_heif_opener()
except ImportError:  # pragma: no cover - libreria facoltativa
    pass

DIMENSIONE_MASSIMA_UPLOAD = 25 * 1024 * 1024  # 25 MB
QUALITA_JPEG = 85
# Nome valido: uuid esadecimale, eventualmente con _mini. Impedisce percorsi come "../.."
FORMATO_NOME = re.compile(r"^[0-9a-f]{32}(_mini)?\.jpg$")

# Evita "bombe" di decompressione (immagini enormi fatte apposta)
Image.MAX_IMAGE_PIXELS = 80_000_000


class ErroreFoto(Exception):
    """File non valido (non è un'immagine, troppo grande, ...)."""


def _cartella() -> Path:
    cartella = Path(impostazioni.cartella_foto)
    cartella.mkdir(parents=True, exist_ok=True)
    return cartella


def prepara_immagine(contenuto: bytes, lato_massimo: int) -> Image.Image:
    """Apre l'immagine, la raddrizza secondo i dati EXIF e la riduce se serve."""
    if len(contenuto) > DIMENSIONE_MASSIMA_UPLOAD:
        raise ErroreFoto("Foto troppo grande (massimo 25 MB)")
    try:
        immagine = Image.open(io.BytesIO(contenuto))
        immagine.load()
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as errore:
        raise ErroreFoto("Il file non è un'immagine valida") from errore

    # Le foto del telefono sono spesso "girate" con un'indicazione EXIF: le raddrizziamo
    immagine = ImageOps.exif_transpose(immagine)
    if immagine.mode != "RGB":
        immagine = immagine.convert("RGB")
    immagine.thumbnail((lato_massimo, lato_massimo), Image.LANCZOS)
    return immagine


def salva_foto(contenuto: bytes) -> str:
    """Salva foto e miniatura; restituisce il nome del file principale (senza percorso)."""
    immagine = prepara_immagine(contenuto, impostazioni.foto_lato_massimo)
    nome = uuid.uuid4().hex
    cartella = _cartella()

    # Salvando senza EXIF si eliminano anche eventuali coordinate GPS della foto
    immagine.save(cartella / f"{nome}.jpg", "JPEG", quality=QUALITA_JPEG, optimize=True)
    miniatura = immagine.copy()
    miniatura.thumbnail((impostazioni.foto_lato_miniatura, impostazioni.foto_lato_miniatura), Image.LANCZOS)
    miniatura.save(cartella / f"{nome}_mini.jpg", "JPEG", quality=80, optimize=True)
    return f"{nome}.jpg"


def data_scatto(contenuto: bytes) -> date | None:
    """Giorno dello scatto letto dai dati EXIF della foto, se presente e plausibile."""
    try:
        exif = Image.open(io.BytesIO(contenuto)).getexif()
    except Exception:
        return None
    # 36867 = DateTimeOriginal (nel blocco Exif 0x8769); 306 = DateTime (data di modifica)
    valore = exif.get_ifd(0x8769).get(36867) or exif.get(306)
    if not isinstance(valore, str):
        return None
    try:
        giorno = datetime.strptime(valore.strip()[:19], "%Y:%m:%d %H:%M:%S").date()
    except ValueError:
        return None
    return giorno if date(1990, 1, 1) <= giorno else None


def copia_foto(nome: str) -> str | None:
    """Duplica foto e miniatura con un nuovo nome (così eliminarne una non tocca l'altra)."""
    if percorso_foto(nome) is None:
        return None
    nuovo = uuid.uuid4().hex + ".jpg"
    cartella = _cartella()
    shutil.copyfile(cartella / nome, cartella / nuovo)
    if (cartella / nome_miniatura(nome)).is_file():
        shutil.copyfile(cartella / nome_miniatura(nome), cartella / nome_miniatura(nuovo))
    return nuovo


def percorso_foto(nome: str) -> Path | None:
    """Percorso sicuro di una foto, o None se il nome non è valido o il file manca."""
    if not FORMATO_NOME.match(nome):
        return None
    percorso = _cartella() / nome
    return percorso if percorso.is_file() else None


def nome_miniatura(nome: str) -> str:
    return nome.replace(".jpg", "_mini.jpg")


def elimina_foto(nome: str | None) -> None:
    """Elimina foto e miniatura (se esistono)."""
    if not nome or not FORMATO_NOME.match(nome):
        return
    for file in (nome, nome_miniatura(nome)):
        (_cartella() / file).unlink(missing_ok=True)


def jpeg_per_ai(contenuto: bytes, lato_massimo: int = 1568) -> bytes:
    """Versione ridotta di una foto da mandare all'AI (meno token, stessa qualità utile)."""
    immagine = prepara_immagine(contenuto, lato_massimo)
    buffer = io.BytesIO()
    immagine.save(buffer, "JPEG", quality=QUALITA_JPEG)
    return buffer.getvalue()

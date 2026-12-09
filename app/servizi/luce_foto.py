"""Misura della luce da una foto: legge i dati di scatto e la luminosità del centro.

La foto non viene salvata: serve solo per il calcolo (vedi app/cure/luce.py).
"""

from __future__ import annotations

import io
from dataclasses import dataclass
from datetime import datetime

from PIL import Image, ImageStat

from app.cure import luce
from app.servizi.foto import DIMENSIONE_MASSIMA_UPLOAD, ErroreFoto, prepara_immagine

# Tag EXIF (blocco Exif 0x8769)
TAG_TEMPO = 33434            # ExposureTime, secondi
TAG_DIAFRAMMA = 33437        # FNumber
TAG_ISO = 34855              # ISOSpeedRatings / PhotographicSensitivity
TAG_DATA_SCATTO = 36867      # DateTimeOriginal

MESSAGGIO_SENZA_DATI = (
    "La foto non contiene i dati di scatto (tempo, diaframma, ISO), quindi non si può misurare la luce. "
    "Scatta la foto con la fotocamera del telefono e caricala così com'è, senza modificarla "
    "o passarla da app di messaggi."
)


@dataclass
class MisuraLuce:
    lux: float
    ora_scatto: int | None   # ora del giorno dello scatto, se nota
    avvisi: list[str]


def _numero(valore) -> float | None:
    if isinstance(valore, (tuple, list)):
        valore = valore[0] if valore else None
    try:
        numero = float(valore)
    except (TypeError, ValueError, ZeroDivisionError):
        return None
    return numero if numero > 0 else None


def _luminosita_centro(immagine: Image.Image) -> float:
    """Luminosità media del riquadro centrale, lineare tra 0 e 1."""
    l, a = immagine.size
    centro = immagine.convert("L").crop((l // 4, a // 4, l * 3 // 4, a * 3 // 4))
    media = ImageStat.Stat(centro).mean[0] / 255
    # Da sRGB (com'è salvata la foto) a luce lineare
    return media / 12.92 if media <= 0.04045 else ((media + 0.055) / 1.055) ** 2.4


def misura(contenuto: bytes) -> MisuraLuce:
    if len(contenuto) > DIMENSIONE_MASSIMA_UPLOAD:
        raise ErroreFoto("Foto troppo grande (massimo 25 MB)")
    try:
        exif = Image.open(io.BytesIO(contenuto)).getexif().get_ifd(0x8769)
    except Exception as errore:
        raise ErroreFoto("Il file non è un'immagine valida") from errore
    immagine = prepara_immagine(contenuto, 400)

    tempo, diaframma, iso = (_numero(exif.get(t)) for t in (TAG_TEMPO, TAG_DIAFRAMMA, TAG_ISO))
    if not (tempo and diaframma and iso):
        raise ErroreFoto(MESSAGGIO_SENZA_DATI)

    luminosita = _luminosita_centro(immagine)
    lux = luce.lux_da_scatto(tempo, diaframma, iso, luminosita)

    avvisi: list[str] = []
    ora = None
    valore = exif.get(TAG_DATA_SCATTO)
    if isinstance(valore, str):
        try:
            ora = datetime.strptime(valore.strip()[:19], "%Y:%m:%d %H:%M:%S").hour
        except ValueError:
            ora = None
    inizio, fine = luce.ORE_BUONE
    if ora is not None and not inizio <= ora < fine:
        avvisi.append(f"Foto scattata alle {ora}: lontano da mezzogiorno la luce è più bassa. "
                      f"Per una misura affidabile rifalla tra le {inizio} e le {fine}.")
    if luminosita < 0.03 or luminosita > 0.9:
        avvisi.append("La foto è venuta molto scura o molto chiara: la misura è meno precisa. "
                      "Inquadra solo il foglio bianco, senza finestra né lampade nella foto.")
    return MisuraLuce(lux, ora, avvisi)

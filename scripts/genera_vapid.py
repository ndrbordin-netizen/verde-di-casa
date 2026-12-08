"""Genera una coppia di chiavi VAPID per le notifiche push.

Uso (dalla cartella del progetto, con l'ambiente virtuale attivo):

    python scripts/genera_vapid.py

Copia le due righe stampate nel file .env (in locale) oppure nelle variabili d'ambiente
del servizio su Render. Genera le chiavi UNA volta sola: se le cambi, i dispositivi già
iscritti smettono di ricevere le notifiche e vanno riattivati da Impostazioni.
La chiave privata è un segreto: non metterla nel repository.
"""

import base64

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec


def b64url(dati: bytes) -> str:
    return base64.urlsafe_b64encode(dati).rstrip(b"=").decode("ascii")


def genera() -> tuple[str, str]:
    """Restituisce (pubblica, privata) nel formato usato da browser e pywebpush."""
    chiave = ec.generate_private_key(ec.SECP256R1())
    privata = chiave.private_numbers().private_value.to_bytes(32, "big")
    pubblica = chiave.public_key().public_bytes(
        serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint
    )
    return b64url(pubblica), b64url(privata)


if __name__ == "__main__":
    pubblica, privata = genera()
    print(f"VAPID_PUBLIC_KEY={pubblica}")
    print(f"VAPID_PRIVATE_KEY={privata}")

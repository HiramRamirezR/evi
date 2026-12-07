"""Genera un audio por cada niño registrado en la app de Entrega.

Uso (desde la carpeta del proyecto):
    python scripts/generar_audios.py            # voz natural
    python scripts/generar_audios.py --terror   # voz con eco y tono bajo

Requiere:
    pip install edge-tts
    ffmpeg en el PATH (solo para --terror)

Los nombres se leen de Firebase (entrega/families). Los archivos se guardan en
public/audio/ninos/<nombre-en-minusculas>.mp3, y la app los reproduce en el modo Salón.
Si cambia la lista de niños, vuelve a correr el script: solo genera lo que falta,
salvo que uses --todos.
"""
import argparse
import asyncio
import json
import re
import shutil
import subprocess
import sys
import unicodedata
import urllib.request
from pathlib import Path

import edge_tts

sys.stdout.reconfigure(encoding="utf-8")

DB_URL = "https://evi1-39416-default-rtdb.firebaseio.com/entrega/families.json"
VOICE = "es-MX-DaliaNeural"
SCRIPT_DIR = Path(__file__).resolve().parent
OUT_DIR = SCRIPT_DIR.parent / "public" / "audio" / "ninos"
PRONUNCIACIONES = SCRIPT_DIR / "pronunciaciones.json"
TERROR_FILTER = (
    "asetrate=44100*0.78,aresample=44100,atempo=1.05,"
    "aecho=0.8:0.9:600|900:0.35|0.25"
)


def slugify(texto):
    """Mismo criterio que la app (EntregaApp): sin acentos, minúsculas, guiones."""
    texto = unicodedata.normalize("NFD", texto)
    texto = "".join(c for c in texto if unicodedata.category(c) != "Mn")
    return re.sub(r"[^a-z0-9]+", "-", texto.lower()).strip("-")


def items(valor):
    """Firebase devuelve listas como dict o como lista según las claves."""
    if isinstance(valor, dict):
        return valor.values()
    if isinstance(valor, list):
        return valor
    return []


def leer_nombres():
    with urllib.request.urlopen(DB_URL) as respuesta:
        familias = json.load(respuesta) or {}
    nombres = set()
    for familia in items(familias):
        for nino in items(familia.get("children")):
            if nino and nino.get("name"):
                nombres.add(nino["name"].strip())
    return sorted(nombres, key=slugify)


def leer_pronunciaciones():
    if PRONUNCIACIONES.exists():
        return json.loads(PRONUNCIACIONES.read_text(encoding="utf-8"))
    return {}


async def generar(nombre, pronunciacion, salida, terror):
    if not terror:
        await edge_tts.Communicate(pronunciacion, VOICE).save(str(salida))
        return
    crudo = salida.with_suffix(".crudo.mp3")
    await edge_tts.Communicate(pronunciacion, VOICE).save(str(crudo))
    subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error", "-i", str(crudo),
         "-af", TERROR_FILTER, "-c:a", "libmp3lame", "-q:a", "4", str(salida)],
        check=True,
    )
    crudo.unlink()


async def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--terror", action="store_true", help="aplica eco y tono bajo")
    parser.add_argument("--todos", action="store_true", help="regenera aunque ya exista")
    args = parser.parse_args()

    if args.terror and not shutil.which("ffmpeg"):
        sys.exit("No encontré ffmpeg en el PATH.")

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    nombres = leer_nombres()
    pronuncia = leer_pronunciaciones()
    print(f"{len(nombres)} niños encontrados.")

    for nombre in nombres:
        salida = OUT_DIR / (slugify(nombre) + ".mp3")
        if salida.exists() and not args.todos:
            print(f"  ya existe: {salida.name}")
            continue
        await generar(nombre, pronuncia.get(nombre, nombre), salida, args.terror)
        print(f"  listo: {nombre} -> {salida.name}")

    print("Listo.")


if __name__ == "__main__":
    asyncio.run(main())

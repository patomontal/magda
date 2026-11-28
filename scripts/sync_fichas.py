"""Baja las fichas REME de la carpeta ACTIVIDADES de Google Drive y las convierte en páginas del sitio.

Uso:
  GOOGLE_SERVICE_ACCOUNT_JSON='{...}' python scripts/sync_fichas.py      # desde Drive
  python scripts/sync_fichas.py --local carpeta/con/docx                 # desde archivos .docx locales

Genera:
  fichas/fichas.json         lista de fichas que lee index.html
  fichas/<slug>.html         una página por ficha
  fichas/media/<slug>/...    imágenes de cada ficha
"""

import argparse
import html
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "fichas"
FOLDER_ID = os.environ.get("DRIVE_FOLDER_ID", "1HjO028BQICKOhcUaZOvZnMVpPXZoV8Zx")

GDOC = "application/vnd.google-apps.document"
DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"

# Documentos de la carpeta que no son fichas.
EXCLUIR = re.compile(r"planificaci[oó]n|cronograma", re.I)


def slugify(text):
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    text = re.sub(r"[^a-zA-Z0-9]+", "-", text).strip("-").lower()
    return text[:80] or "ficha"


def clean_title(name):
    name = re.sub(r"\.(docx?|odt)$", "", name.strip(), flags=re.I)
    name = name.replace("_", " ")
    return re.sub(r"\s+", " ", name).strip(" .")


def docx_to_html(docx_bytes, slug):
    """Convierte un .docx en un fragmento HTML; las imágenes quedan en fichas/media/<slug>/."""
    media_dir = OUT / "media" / slug
    shutil.rmtree(media_dir, ignore_errors=True)
    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp) / "ficha.docx"
        src.write_bytes(docx_bytes)
        out = subprocess.run(
            ["pandoc", str(src), "-f", "docx", "-t", "html5", "--wrap=none",
             f"--extract-media=media/{slug}"],
            cwd=OUT, check=True, capture_output=True, text=True,
        ).stdout
    # pandoc deja las imágenes en media/<slug>/media/; las paths ya son relativas a fichas/.
    return out


def _text(fragment):
    return html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", fragment))).strip()


def _corto(text, largo=220):
    return text[:largo].rsplit(" ", 1)[0] + "…" if len(text) > largo else text


CAMPOS = {
    "actividad": re.compile(r"^nombre de la actividad", re.I),
    "responsable": re.compile(r"^responsable", re.I),
    "fecha": re.compile(r"^fecha", re.I),
    "objetivos": re.compile(r"^objetivo", re.I),
}


def datos_ficha(fragment):
    """Lee la tabla del formato REME (columna izquierda = campo, derecha = valor)."""
    datos = {}
    for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", fragment, re.S):
        cells = [_text(c) for c in re.findall(r"<t[hd][^>]*>(.*?)</t[hd]>", tr, re.S)]
        if len(cells) < 2:
            continue
        for key, rx in CAMPOS.items():
            if key not in datos and rx.search(cells[0]) and cells[1]:
                datos[key] = _corto(cells[1], 160 if key != "objetivos" else 220)
    datos["resumen"] = datos.pop("objetivos", "") or _corto(_text(fragment))
    return datos


PAGE = """<!doctype html>
<html lang="es">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{title} · Caminantes San Rafael 2027</title>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Baloo+2:wght@700;800&family=Nunito:wght@400;700;800&display=swap">
<link rel="stylesheet" href="ficha.css">
</head>
<body>
<header class="top"><div class="wrap">
  <a class="back" href="../index.html#fichas">‹ Volver al campamento</a>
  <h1>{title}</h1>
  <p class="meta">Actualizada {modified}{drive}</p>
</div></header>
<main class="wrap doc">
{body}
</main>
</body>
</html>
"""


def write_page(f, fragment):
    drive = (f' · <a href="{html.escape(f["enlace"])}" target="_blank" rel="noopener">Abrir en Drive</a>'
             if f.get("enlace") else "")
    modified = f["modificado"][:10]
    if re.match(r"\d{4}-\d{2}-\d{2}", modified):
        y, m, d = modified.split("-")
        modified = f"{d}/{m}/{y}"
    (OUT / f"{f['slug']}.html").write_text(
        PAGE.format(title=html.escape(f["titulo"]), modified=modified, drive=drive, body=fragment),
        encoding="utf-8",
    )


def load_manifest():
    try:
        return {f["id"]: f for f in json.loads((OUT / "fichas.json").read_text("utf-8"))["fichas"]}
    except (FileNotFoundError, KeyError, ValueError):
        return {}


def save(fichas, previous):
    keep = {f["slug"] for f in fichas}
    for old in previous.values():
        if old["slug"] not in keep:
            (OUT / f"{old['slug']}.html").unlink(missing_ok=True)
            shutil.rmtree(OUT / "media" / old["slug"], ignore_errors=True)
    fichas.sort(key=lambda f: f["modificado"], reverse=True)
    (OUT / "fichas.json").write_text(
        json.dumps({"fichas": fichas}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def unique_slug(title, used):
    base = slugify(title)
    slug, n = base, 2
    while slug in used:
        slug, n = f"{base}-{n}", n + 1
    used.add(slug)
    return slug


def from_drive():
    from google.oauth2 import service_account
    from googleapiclient.discovery import build
    from googleapiclient.http import MediaIoBaseDownload

    info = json.loads(os.environ["GOOGLE_SERVICE_ACCOUNT_JSON"])
    creds = service_account.Credentials.from_service_account_info(
        info, scopes=["https://www.googleapis.com/auth/drive.readonly"])
    drive = build("drive", "v3", credentials=creds, cache_discovery=False)

    files, token = [], None
    q = f"'{FOLDER_ID}' in parents and trashed = false and (mimeType = '{GDOC}' or mimeType = '{DOCX}')"
    while True:
        res = drive.files().list(q=q, pageToken=token, pageSize=100,
                                 fields="nextPageToken, files(id, name, mimeType, modifiedTime, webViewLink)",
                                 supportsAllDrives=True, includeItemsFromAllDrives=True).execute()
        files += res.get("files", [])
        token = res.get("nextPageToken")
        if not token:
            break

    if not files:
        sys.exit("La cuenta de servicio no ve ningún documento en la carpeta ACTIVIDADES. "
                 f"Compartí la carpeta con {info.get('client_email', 'la cuenta de servicio')} como Lector.")

    previous = load_manifest()
    used, fichas, cambios = set(), [], 0
    for item in sorted(files, key=lambda x: x["modifiedTime"]):
        if EXCLUIR.search(item["name"]):
            continue
        title = clean_title(item["name"])
        old = previous.get(item["id"])
        slug = old["slug"] if old and old["slug"] not in used else unique_slug(title, used)
        used.add(slug)
        f = {"id": item["id"], "titulo": title, "slug": slug,
             "modificado": item["modifiedTime"], "enlace": item.get("webViewLink", "")}
        if old and old["modificado"] == f["modificado"] and old["titulo"] == title \
                and (OUT / f"{slug}.html").exists():
            f.update({k: v for k, v in old.items() if k not in f})
            fichas.append(f)
            continue
        if item["mimeType"] == GDOC:
            req = drive.files().export_media(fileId=item["id"], mimeType=DOCX)
        else:
            req = drive.files().get_media(fileId=item["id"], supportsAllDrives=True)
        buf = io.BytesIO()
        dl = MediaIoBaseDownload(buf, req)
        done = False
        while not done:
            _, done = dl.next_chunk()
        try:
            fragment = docx_to_html(buf.getvalue(), slug)
        except subprocess.CalledProcessError as e:
            print(f"No se pudo convertir «{item['name']}»: {e.stderr}", file=sys.stderr)
            continue
        f.update(datos_ficha(fragment))
        write_page(f, fragment)
        fichas.append(f)
        cambios += 1
        print(f"Actualizada: {title}")
    save(fichas, previous)
    print(f"{len(fichas)} fichas, {cambios} nuevas o modificadas.")


def from_local(folder):
    previous = load_manifest()
    used, fichas = set(), []
    for path in sorted(Path(folder).glob("*.docx")):
        if EXCLUIR.search(path.name):
            continue
        title = clean_title(path.name)
        slug = unique_slug(title, used)
        from datetime import datetime, timezone
        mod = datetime.fromtimestamp(path.stat().st_mtime, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        f = {"id": "local-" + slug, "titulo": title, "slug": slug, "modificado": mod, "enlace": ""}
        fragment = docx_to_html(path.read_bytes(), slug)
        f.update(datos_ficha(fragment))
        write_page(f, fragment)
        fichas.append(f)
    save(fichas + [p for p in previous.values() if not p["id"].startswith("local-")], previous)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--local", help="carpeta con .docx para probar sin Drive")
    args = ap.parse_args()
    OUT.mkdir(exist_ok=True)
    from_local(args.local) if args.local else from_drive()

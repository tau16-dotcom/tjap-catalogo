#!/usr/bin/env python3
"""Genera catalogo.json a partir de la carpeta canciones/.

Uso:  python crear_catalogo.py            genera el catalogo
      python crear_catalogo.py --servir   ademas lo sirve por wifi en tu red local

Cada cancion es una carpeta:  canciones/<carpeta>/cancion.tja + audio (.ogg o .mp3)
Opcional: info.json con {"artista": "", "notas_por": "", "licencia": ""}
Si falta el audio, la cancion se publica como "solo notas".

externas.json: canciones que se bajan directo de su repositorio original, sin copiarlas aqui.
"""
import http.server, json, pathlib, re, socket, sys
from urllib.parse import quote

RAIZ = pathlib.Path(__file__).resolve().parent
NIVELES = {"0": "Fácil", "1": "Normal", "2": "Difícil", "3": "Oni", "4": "Ura",
           "easy": "Fácil", "normal": "Normal", "hard": "Difícil", "oni": "Oni", "edit": "Ura", "ura": "Ura"}
MAX = 64 * 1024 * 1024


def nombre_valido(n):
    return bool(n) and len(n.encode()) <= 100 and n[0] not in ". " and n[-1] not in ". " \
        and not re.search(r'[\x00-\x1f\x7f/\\:*?"<>|]', n)


def leer(ruta):
    datos = ruta.read_bytes()
    for cod in ("utf-8-sig", "cp932"):
        try:
            return datos.decode(cod)
        except UnicodeDecodeError:
            pass
    raise ValueError("codificación desconocida (usa UTF-8)")


def cancion(carpeta):
    if not nombre_valido(carpeta.name):
        raise ValueError("nombre de carpeta no válido o demasiado largo")
    tjas = sorted(p for p in carpeta.iterdir() if p.suffix.lower() == ".tja")
    if len(tjas) != 1:
        raise ValueError(f"debe haber exactamente un .tja (hay {len(tjas)})")
    texto, datos, curso, niveles = leer(tjas[0]), {}, "3", []
    for linea in texto.splitlines():
        m = re.match(r"\s*([A-Z]+)\s*:\s*(.*?)\s*$", linea)
        if not m:
            continue
        k, v = m.groups()
        datos.setdefault(k, v)
        if k == "COURSE":
            curso = v.lower()
        elif k == "LEVEL" and v:
            niveles.append(f"{NIVELES.get(curso, curso)} {v}")
    audio = datos.get("WAVE", "")
    if not nombre_valido(audio) or not audio.lower().endswith((".ogg", ".mp3")):
        raise ValueError(f"WAVE debe ser un .ogg o .mp3 de la misma carpeta (dice: {audio!r})")
    info = {}
    if (carpeta / "info.json").exists():
        info = json.loads((carpeta / "info.json").read_text("utf-8"))
    # comparacion exacta: GitHub distingue mayusculas
    archivos = tjas + [p for p in carpeta.iterdir() if p.name == audio]
    salida = []
    for p in archivos:
        if not nombre_valido(p.name):
            raise ValueError(f"nombre de archivo no válido: {p.name}")
        if not 0 < p.stat().st_size <= MAX:
            raise ValueError(f"{p.name} está vacío o pasa de 64 MB")
        salida.append({"nombre": p.name, "url": quote(f"canciones/{carpeta.name}/{p.name}"), "bytes": p.stat().st_size})
    e = {"id": carpeta.name, "titulo": datos.get("TITLE") or carpeta.name,
         "artista": info.get("artista") or datos.get("SUBTITLE", "").lstrip("-+").strip(),
         "notas_por": info.get("notas_por") or datos.get("MAKER", ""),
         "licencia": info.get("licencia", ""), "niveles": " / ".join(niveles), "archivos": salida}
    if len(archivos) == 1:
        e["falta_audio"] = audio
    return e


def generar():
    lista, fallos = [], 0
    for c in sorted((RAIZ / "canciones").iterdir()):
        if not c.is_dir():
            continue
        try:
            lista.append(cancion(c))
            print(f"  ok     {c.name}" + ("  (solo notas)" if "falta_audio" in lista[-1] else ""))
        except (ValueError, OSError) as err:
            fallos += 1
            print(f"  ERROR  {c.name}: {err}")
    externas = RAIZ / "externas.json"
    if externas.exists():
        propias = {e["id"] for e in lista}
        nuevas = [e for e in json.loads(externas.read_text("utf-8")) if e["id"] not in propias]
        lista += nuevas
        print(f"  + {len(nuevas)} canciones externas")
    lista.sort(key=lambda e: e["titulo"].lower())
    (RAIZ / "catalogo.json").write_text(
        json.dumps({"nombre": "Mi tienda", "canciones": lista}, ensure_ascii=False, indent=1) + "\n", "utf-8")
    print(f"catalogo.json: {len(lista)} canciones, {fallos} con error")


def servir(puerto=8000):
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("192.0.2.1", 9)); ip = s.getsockname()[0]
    except OSError:
        ip = "IP-DE-TU-PC"
    finally:
        s.close()

    class Soloc(http.server.SimpleHTTPRequestHandler):
        def __init__(self, *a, **k):
            super().__init__(*a, directory=str(RAIZ), **k)

        def send_head(self):  # solo el catalogo y las canciones
            real = pathlib.Path(self.translate_path(self.path)).resolve()
            permitido = real == RAIZ / "catalogo.json" or (RAIZ / "canciones") in real.parents
            if not permitido or not real.is_file():
                return self.send_error(404)
            return super().send_head()

    print(f'\nEn tjafiles/tienda.json pon:  "url": "http://{ip}:{puerto}/catalogo.json"\nCtrl+C para parar.')
    http.server.ThreadingHTTPServer(("", puerto), Soloc).serve_forever()


if __name__ == "__main__":
    generar()
    if "--servir" in sys.argv:
        try:
            servir()
        except KeyboardInterrupt:
            pass

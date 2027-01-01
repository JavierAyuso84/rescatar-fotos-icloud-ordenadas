"""Sacar fotos de iCloud 1.4.1

Programa sencillo en dos pasos, pensado para quien no controla mucho
de informática:

  Paso 1 - Guardar ordenadas: copia las fotos y los vídeos de la
           carpeta de iCloud a la carpeta de destino, tal cual,
           ordenados por año y mes de captura junto a las fotos. No
           convierte nada, ni fotos ni vídeos, y no toca los
           originales.
  Paso 2 - Convertir a JPG: sobre la carpeta de destino ya ordenada,
           crea dentro la carpeta «Convertidas JPG» con todo otra vez
           ordenado igual, pero solo las HEIC/HEIF convertidas a JPG.
           Los vídeos no se convierten: se copian tal cual. No borra
           nada del paso 1.

El programa nunca borra fotos ni vídeos de iCloud ni de la carpeta
de origen. Solo se cerciora de tres cosas: que iCloud está
descargado, que ha sincronizado (sesión iniciada y «Fotos de
iCloud» activado) y que la carpeta origen está seleccionada. El
Paso 1 copia forzando la descarga de lo que falte al leer cada
archivo para copiarlo, que es la vía comprobada en Windows real,
y clasifica por la fecha leída del archivo ya copiado en destino,
nunca del marcador de iCloud. También puede copiar solo lo ya
descargado y saltar lo demás, listándolo. Revisar y copiar va en
un proceso hijo aparte que se puede parar al instante: cancelar,
salir y la X nunca esperan a iCloud, y el archivo que se atasque
se salta tras una espera y queda en la lista final.

Al abrir muestra un asistente corto en dos ventanas: primero si ya
has descargado iCloud, iniciado sesión y activado «Fotos de
iCloud»; después tu carpeta de iCloud, ya propuesta si se detecta.
Luego va a la ventana principal con la carpeta de destino y los
botones Paso 1 y Paso 2. Se puede marcar «No volver a mostrar el
asistente» y repetirlo con el botón «Asistente». No puede instalar
iCloud, iniciar sesión con la cuenta de Apple ni activar «Fotos de
iCloud» por ti, y nunca pide tu contraseña.

La lógica de fechas (EXIF, JSON de Google Takeout, fecha de vídeo y
fecha en el nombre), de formatos de foto/vídeo y de conversión HEIC
a JPG viene copiada y adaptada del Conversor y organizador de fotos
v1.1, ya probado. Este programa es autónomo: no necesita los otros
programas para funcionar.

Regla de la casa: nada de callejones sin salida. Lo que no se puede
hacer se salta, el resto sigue, y al final se dice qué pasó y
cuántos archivos se procesaron.
"""
import hashlib
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import threading
import traceback
import webbrowser
import time
from datetime import datetime, timedelta
from pathlib import Path

VERSION = "1.4.1"
CARPETA_CONVERTIDAS = "Convertidas JPG"
# Enlaces oficiales para preparar iCloud en Windows. El programa solo
# los abre; nunca pide la contraseña de Apple ni inicia sesión.
URL_ICLOUD_MICROSOFT_STORE = "ms-windows-store://pdp/?ProductId=9PKTQ5699M62"
URL_ICLOUD_WINDOWS = "https://support.apple.com/es-es/103232"
# Asistente corto en dos ventanas (v1.4): una cosa por ventana y
# poco texto. La primera no lleva botón de abrir la carpeta de
# iCloud: si aún no está o no se detecta, ese botón no vale para
# nada y solo confunde.
TEXTO_ASISTENTE_1 = (
    "En iCloud, activa «Fotos de iCloud» para que bajen tus fotos "
    "a este ordenador.\n\n"
    "Si no lo tienes, descárgalo, inicia sesión con la misma "
    "cuenta del iPhone, actívalo y vuelve aquí.\n"
    "Nunca te pediré tu contraseña."
)
TEXTO_ASISTENTE_2 = (
    "Esta es tu carpeta de iCloud. Si no es, elige otra.\n\n"
    "Continúa y pulsa el Paso 1: copia forzando la descarga de "
    "lo que falte y ordena por la fecha de cada foto."
)
CONVERT = {"heic", "heif"}
# Cualquier foto habitual entra. En el paso 1 todo se copia tal cual;
# en el paso 2 solo HEIC/HEIF se convierten a JPG y el resto se copia.
# HEICS/HEIFS (secuencias) se copian tal cual para no perder fotogramas.
# La extensión se compara en minúsculas: da igual .JPG, .PNG, .MOV...
COPY_PHOTO = {
    "jpg", "jpeg", "jpe", "jfif", "jfi", "pjpeg", "pjp", "png", "apng",
    "gif", "bmp", "dib", "webp", "tif", "tiff", "avif", "jxl", "heic",
    "heics", "heifs", "jp2", "j2k", "jpf", "jpx", "jpm", "tga", "icb",
    "vda", "vst", "pcx", "ppm", "pgm", "pbm", "pnm", "pam", "pfm", "hdr",
    "exr", "qoi", "svg", "svgz", "ico", "cur", "insp", "360",
    "dng", "raw", "cr2", "cr3", "crw", "nef", "nrw", "arw", "srf", "sr2",
    "orf", "rw2", "raf", "pef", "srw", "x3f", "erf", "kdc", "dcr", "mrw",
    "iiq", "3fr", "fff", "gpr", "bay", "rwl", "k25", "mef", "mos", "obm",
    "pxn", "rdc",
}
VIDEO = {
    "mov", "qt", "mp4", "m4v", "avi", "divx", "mpg", "mpeg", "mpe", "mpv",
    "m2v", "3gp", "3gpp", "3g2", "3gp2", "mkv", "mts", "m2ts", "ts", "webm",
    "wmv", "asf", "flv", "f4v", "vob", "ogv", "ogx", "rm", "rmvb", "wtv",
    "dvr-ms", "tod", "mod", "vro", "mxf", "gxf", "dv", "mjpg", "mjpeg",
    "mj2", "insv", "lrv",
}
IGNORE_NAMES = {"desktop.ini", "thumbs.db", ".ds_store"}

# Atributos de archivo de Windows para archivos de nube que aún no
# están descargados en el ordenador (marcadores). Solo se leen los
# atributos, nunca el contenido, para no forzar la descarga.
FILE_ATTRIBUTE_OFFLINE = 0x1000
FILE_ATTRIBUTE_RECALL_ON_OPEN = 0x40000
FILE_ATTRIBUTE_RECALL_ON_DATA_ACCESS = 0x400000
FILE_ATTRIBUTE_PINNED = 0x80000
FILE_ATTRIBUTE_UNPINNED = 0x100000
ATRIBUTOS_SIN_DESCARGAR = (
    FILE_ATTRIBUTE_OFFLINE
    | FILE_ATTRIBUTE_RECALL_ON_OPEN
    | FILE_ATTRIBUTE_RECALL_ON_DATA_ACCESS
)


def windows_file_attributes(path):
    """Atributos de Windows de un archivo, o None si no se saben.

    Fuera de Windows devuelve None sin fallar. No abre el archivo:
    así no se fuerza la descarga de un marcador de iCloud.
    """
    try:
        attrs = os.stat(path).st_file_attributes
        return int(attrs)
    except Exception:
        pass
    if os.name != "nt":
        return None
    try:
        import ctypes
        kernel32 = ctypes.windll.kernel32
        attrs = kernel32.GetFileAttributesW(str(path))
        if attrs == 0xFFFFFFFF:  # INVALID_FILE_ATTRIBUTES
            return None
        return int(attrs)
    except Exception:
        return None


def cloud_placeholder(path, attrs=None):
    """True si el archivo parece estar solo en la nube, sin descargar.

    Función pura si se pasan `attrs` (para pruebas). PINNED/UNPINNED
    solos no cuentan como sin descargar: solo informan de la marca
    «Mantener siempre» y un archivo puede estar descargado sin ella.
    """
    if attrs is None:
        attrs = windows_file_attributes(path)
    if attrs is None:
        return False
    return bool(int(attrs) & ATRIBUTOS_SIN_DESCARGAR)


def parar_hijo(proc):
    """Para el hijo al instante, sin esperar a que responda iCloud.

    Nunca bloquea: termina el proceso y un hilo daemon lo recoge.
    Si ya había terminado, no hace nada.
    """
    if proc is None:
        return
    try:
        if proc.poll() is not None:
            return
    except Exception:
        return
    try:
        proc.terminate()
    except Exception:
        try:
            proc.kill()
        except Exception:
            pass

    def recoger():
        try:
            proc.wait(timeout=5)
        except Exception:
            try:
                proc.kill()
            except Exception:
                pass
    threading.Thread(target=recoger, daemon=True).start()



# --- Paso 1/2 en proceso hijo matable (v1.4.1) --------------------
# Copiar forzando la descarga sí funciona (comprobado por Javier:
# copiando directamente, iCloud baja los
# archivos al leerlos), así que esa vía se mantiene y se refuerza:
# revisar y copiar va en un hijo aparte, con progreso por archivo
# y por trozos. Si un archivo se atasca descargando, la ventana lo
# salta tras una espera razonable y relanza el hijo con el resto
# (lo ya copiado se salta solo); cancelar y la X responden al
# instante porque matar al hijo no espera a iCloud.
SIN_RESPUESTA_PASO_SEGUNDOS = 120


def comando_hijo_paso(paso, origen, destino, protocolo,
                      simular_atasco=False):
    if getattr(sys, "frozen", False):
        comando = [sys.executable]
    else:
        comando = [sys.executable, str(Path(__file__).resolve())]
    comando += ["--paso-hijo", str(paso), str(origen), str(destino),
                "--protocolo", str(protocolo)]
    if simular_atasco:
        comando += ["--simular-atasco"]
    return comando


def lanzar_hijo_paso(paso, origen, destino, protocolo, saltar=(),
                     simular_atasco=False):
    """Lanza el hijo del Paso 1/2 sin esperar. `saltar`: rutas que
    ya se atascaron en un intento anterior y no se reintentan."""
    protocolo = Path(protocolo)
    protocolo.mkdir(parents=True, exist_ok=True)
    try:
        (protocolo / "saltar.json").write_text(
            json.dumps([str(p) for p in saltar], ensure_ascii=False),
            encoding="utf-8")
    except Exception:
        pass
    kwargs = {}
    if os.name == "nt":
        kwargs["creationflags"] = getattr(
            subprocess, "CREATE_NO_WINDOW", 0)
    return subprocess.Popen(
        comando_hijo_paso(paso, origen, destino, protocolo,
                          simular_atasco=simular_atasco),
        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL, **kwargs)


def hijo_paso(paso, origen, destino, protocolo, simular_atasco=False):
    """Proceso hijo del Paso 1/2. Mismo protocolo por archivos que
    el de descarga: eventos.jsonl y respuesta.txt («forzar»,
    «solo» o «cancelar»)."""
    protocolo = Path(protocolo)
    protocolo.mkdir(parents=True, exist_ok=True)
    ultimo_emitido = [0.0]

    def emitir(evento, forzar=True):
        ahora = time.monotonic()
        if not forzar and ahora - ultimo_emitido[0] < 1:
            return
        ultimo_emitido[0] = ahora
        try:
            with (protocolo / "eventos.jsonl").open(
                    "a", encoding="utf-8") as f:
                f.write(json.dumps(evento, ensure_ascii=False) + "\n")
                f.flush()
        except Exception:
            pass

    def aviso(titulo, texto):
        emitir({"tipo": "aviso", "titulo": titulo, "texto": texto})
        return 0

    try:
        aviso_validar = validar(origen, destino)
        if aviso_validar:
            return aviso("Antes de empezar", aviso_validar)
        if paso == 2 and not Path(destino).is_dir():
            return aviso(
                "Primero el Paso 1",
                "La carpeta de destino todavía no existe.\n\n"
                "Haz primero el Paso 1 para guardar las fotos "
                "ordenadas y después el Paso 2.")
        try:
            saltar = set(json.loads(
                (protocolo / "saltar.json").read_text(
                    encoding="utf-8")))
        except Exception:
            saltar = set()
        emitir({"tipo": "revisando", "cuantas": 0})
        if paso == 1:
            items, excluded, _ = scan(
                origen, exclude=[destino],
                progress=lambda n: emitir(
                    {"tipo": "revisando", "cuantas": n},
                    forzar=False))
            dest_root = Path(destino)
        else:
            convertidas = Path(destino) / CARPETA_CONVERTIDAS
            items, excluded, _ = scan(
                destino, exclude=[convertidas],
                progress=lambda n: emitir(
                    {"tipo": "revisando", "cuantas": n},
                    forzar=False))
            dest_root = convertidas
        if saltar:
            quedan = []
            for it in items:
                if str(it.path) in saltar:
                    excluded.append(
                        (it.path, "se atascó al copiar/descargar, "
                                  "saltada tras la espera"))
                else:
                    quedan.append(it)
            items = quedan
        if not items:
            if paso == 1:
                return aviso(
                    "Nada que hacer",
                    "No hay fotos ni vídeos en la carpeta de "
                    "iCloud elegida.\n\nElige otra carpeta con el "
                    "botón 1 y vuelve a intentarlo.")
            return aviso(
                "Nada que hacer",
                "No hay fotos ordenadas en el destino.\n\nHaz "
                "primero el Paso 1 y después el Paso 2.")
        ya, saltados = separar_sin_descargar(items)
        resumen = resumen_previo(paso, items, excluded, dest_root)
        if paso == 1 and aviso_destino_dentro(origen, destino):
            resumen += ("\n\nOjo: el destino está dentro de la "
                        "carpeta de iCloud. Vale, pero si puedes, "
                        "mejor en un disco externo.")
        resumen_solo = ""
        if saltados:
            resumen_solo = resumen_previo(
                paso, ya, excluded + saltados, dest_root)
            resumen_solo += (
                f"\n\nSe saltarán {len(saltados)} sin descargar, "
                "que quedarán en la lista final. Cuando estén "
                "bajadas, repite el Paso 1 y se copiarán solo esas.")
        emitir({"tipo": "previo", "total": len(items),
                "sin_descargar": len(saltados),
                "ya_descargadas": len(ya),
                "necesario": total_size(items),
                "necesario_descargadas": total_size(ya),
                "libre": free_space(dest_root),
                "resumen": resumen, "resumen_solo": resumen_solo,
                "aviso": aviso_sin_descargar(items) if paso == 1
                else ""})
        respuesta = ""
        limite_espera = time.monotonic() + 1800
        while time.monotonic() < limite_espera:
            try:
                respuesta = (protocolo / "respuesta.txt").read_text(
                    encoding="utf-8").strip()
            except Exception:
                respuesta = ""
            if respuesta:
                break
            time.sleep(0.2)
        if respuesta not in ("forzar", "solo"):
            emitir({"tipo": "resultado", "estado": "cancelado",
                    "done": {}, "errores": [],
                    "excluidos": [[str(p), e] for p, e in excluded]})
            return 0
        if respuesta == "solo" and saltados:
            items, excluded = ya, excluded + saltados
            if not items:
                return aviso(
                    "Todas sin descargar",
                    "Todas las fotos y vídeos están solo en "
                    "iCloud, sin descargar en este ordenador, así "
                    "que no hay ninguna que copiar todavía.\n\n"
                    "Pulsa el Paso 1 otra vez y elige «Copiar "
                    "forzando la descarga».")
        def detalle(i, total, ruta, tmp, done, errores):
            emitir({"tipo": "progreso", "i": i, "total": total,
                    "nombre": Path(ruta).name, "ruta": str(ruta),
                    "tmp": str(tmp), "done": done,
                    "errores": [[str(p), e] for p, e in errores]})
            if simular_atasco:
                # Solo para pruebas: archivo que nunca responde.
                while True:
                    time.sleep(3600)

        done, errores = procesar(
            items, dest_root, convertir=(paso == 2),
            progress=lambda i, total, nombre: emitir(
                {"tipo": "progreso", "i": i, "total": total,
                 "nombre": nombre}, forzar=False),
            latido=lambda: emitir({"tipo": "trabajando"},
                                  forzar=False),
            progress_detalle=detalle)
        emitir({"tipo": "resultado", "estado": "terminado",
                "done": done,
                "errores": [[str(p), e] for p, e in errores],
                "excluidos": [[str(p), e] for p, e in excluded]})
        return 0
    except Exception as e:
        return aviso(
            "Algo falló",
            f"El paso {paso} se paró por un error:\n{e}\n\nLo ya "
            "copiado se queda como está y los originales no se han "
            "tocado. Puedes volver a pulsar el mismo paso: lo que "
            "ya esté hecho se salta.")


def config_path():
    """Archivo donde recordar las últimas carpetas elegidas.

    Solo guarda dos rutas de carpeta, nunca contraseñas ni datos de
    la cuenta de Apple. Si no se puede guardar, el programa sigue
    igual sin recordar nada.
    """
    override = os.environ.get("SACAR_FOTOS_CONFIG")
    if override:
        return Path(override)
    if os.name == "nt" and os.environ.get("APPDATA"):
        return Path(os.environ["APPDATA"]) / "SacarFotosICloud" / "config.json"
    return Path.home() / ".sacar-fotos-icloud.json"


def cargar_config():
    """Preferencias locales: carpetas y si ocultar la preparación.

    Solo rutas y una casilla, nunca contraseñas ni datos de la
    cuenta de Apple. Si el archivo no existe o está mal, devuelve
    un diccionario vacío y el programa sigue igual.
    """
    try:
        data = json.loads(config_path().read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def guardar_config(cambios):
    """Guarda preferencias mezclándolas con las que ya hubiera."""
    try:
        data = cargar_config()
        data.update(cambios)
        ruta = config_path()
        ruta.parent.mkdir(parents=True, exist_ok=True)
        ruta.write_text(json.dumps(data, ensure_ascii=False, indent=2),
                        encoding="utf-8")
        return True
    except Exception:
        return False


def cargar_ultimas_carpetas():
    """(origen, destino) recordados si siguen existiendo, o ('', '')."""
    data = cargar_config()
    origen = str(data.get("origen", "") or "")
    destino = str(data.get("destino", "") or "")
    return (origen if origen and Path(origen).is_dir() else "",
            destino if destino and Path(destino).is_dir() else "")


def guardar_ultimas_carpetas(origen, destino):
    return guardar_config(
        {"origen": origen or "", "destino": destino or ""})


def mostrar_asistente_al_abrir():
    """True si toca enseñar el asistente al abrir.

    Se reutiliza la clave de la antigua pantalla de preparación,
    para que quien ya marcó no volver a verla entre directo.
    """
    return not bool(cargar_config().get("no_mostrar_preparacion"))


def guardar_no_mostrar_asistente(no_mostrar):
    return guardar_config(
        {"no_mostrar_preparacion": bool(no_mostrar)})


# Nombres antiguos, por si algo los usa.
mostrar_preparacion_al_abrir = mostrar_asistente_al_abrir
guardar_no_mostrar_preparacion = guardar_no_mostrar_asistente


def carpetas_icloud_habituales(home=None):
    """Rutas habituales de la carpeta de fotos de iCloud en Windows."""
    home = Path(home) if home else Path.home()
    return [
        home / "Pictures" / "iCloud Photos" / "Downloads",
        home / "Pictures" / "iCloud Photos",
        home / "Imágenes" / "iCloud Photos" / "Downloads",
        home / "Imágenes" / "iCloud Photos",
        home / "iCloudDrive" / "Photos",
        home / "iCloud Drive" / "Photos",
    ]


def proponer_carpeta_icloud(home=None):
    """Primera carpeta habitual de iCloud que exista, o ''."""
    for cand in carpetas_icloud_habituales(home):
        try:
            if cand.is_dir():
                return str(cand)
        except Exception:
            continue
    return ""

# Pillow y pillow-heif hacen falta para leer fechas EXIF y convertir,
# pero NO para abrir la ventana. Se cargan solo cuando hacen falta
# (al revisar fechas o convertir), nunca al arrancar: si una DLL de
# HEIC falla o el antivirus la retiene en un equipo, la ventana abre
# igual y el fallo se cuenta cuando se usa, sin callejón. Igual que
# nada frágil de Windows se carga al arrancar.
Image = ImageOps = None
PIL_OK = None  # None = aún no se ha intentado cargar
PIL_ERROR = ""


def cargar_pil():
    """Carga Pillow/pillow-heif la primera vez que hacen falta."""
    global Image, ImageOps, PIL_OK, PIL_ERROR
    if PIL_OK is not None:
        return PIL_OK
    try:
        from PIL import Image as _Image, ImageOps as _ImageOps
        from pillow_heif import register_heif_opener
        register_heif_opener()
        Image, ImageOps = _Image, _ImageOps
        PIL_OK, PIL_ERROR = True, ""
    except Exception as e:  # depende del equipo; se cuenta y se sigue
        Image = ImageOps = None
        PIL_OK = False
        PIL_ERROR = f"{type(e).__name__}: {e}"
    return PIL_OK


def ext(p):
    if p.name.lower().endswith(".dvr-ms"):
        return "dvr-ms"
    return p.suffix.lower()[1:]


def parse_exif_date(val):
    if not val:
        return None
    try:
        d = datetime.strptime(str(val)[:19], "%Y:%m:%d %H:%M:%S")
    except (ValueError, TypeError):
        return None
    return d if 1990 <= d.year <= 2100 else None


def movie_date(p):
    """Fecha de creación (mvhd) de un MOV/MP4, como en Fototeca Familiar."""
    try:
        with p.open("rb") as f:
            def atoms(end, level):
                while f.tell() + 8 <= end:
                    pos = f.tell()
                    head = f.read(8)
                    if len(head) < 8:
                        return None
                    size, name = struct.unpack(">I4s", head)
                    if size == 1:
                        size = struct.unpack(">Q", f.read(8))[0]
                    stop = pos + size if size else end
                    if stop < f.tell() or stop > end:
                        return None
                    if name == b"moov" and level == 0:
                        return atoms(stop, 1)
                    if name == b"mvhd" and level == 1:
                        n = 8 if f.read(4)[0] == 1 else 4
                        sec = int.from_bytes(f.read(n), "big")
                        if sec:
                            return datetime(1904, 1, 1) + timedelta(seconds=sec)
                        return None
                    f.seek(stop)
                return None
            return atoms(p.stat().st_size, 0)
    except Exception:
        return None


def filename_date(name):
    m = re.search(r"(?<!\d)((?:19|20)\d\d)[._-]?(\d\d)[._-]?(\d\d)(?!\d)", name)
    if not m:
        return None
    try:
        d = datetime(*map(int, m.groups()))
    except ValueError:
        return None
    return d if 1990 <= d.year <= 2100 else None


def json_date(data):
    for key in ("photoTakenTime", "creationTime"):
        node = data.get(key)
        if isinstance(node, dict) and node.get("timestamp"):
            try:
                return datetime.fromtimestamp(int(node["timestamp"]))
            except (ValueError, OverflowError, OSError):
                pass
    return None


def load_sidecars(folder):
    """Mapa nombre de foto -> fecha, desde los JSON de Google Takeout."""
    by_title = {}
    by_file = {}
    try:
        names = os.listdir(folder)
    except OSError:
        return by_title, by_file
    for name in names:
        if not name.lower().endswith(".json"):
            continue
        try:
            data = json.loads((folder / name).read_text(
                encoding="utf-8", errors="replace"))
        except Exception:
            continue
        if not isinstance(data, dict):
            continue
        d = json_date(data)
        if not d:
            continue
        by_file[name.lower()] = d
        title = data.get("title")
        if title:
            by_title[str(title).lower()] = d
    return by_title, by_file


def sidecar_date(p, cache):
    folder = p.parent
    if folder not in cache:
        cache[folder] = load_sidecars(folder)
    by_title, by_file = cache[folder]
    if p.name.lower() in by_title:
        return by_title[p.name.lower()]
    for cand in (p.name + ".json", p.name + ".supplemental-metadata.json",
                 p.stem + ".json", p.stem + ".supplemental-metadata.json"):
        if cand.lower() in by_file:
            return by_file[cand.lower()]
    return None


def photo_date(p, cache):
    """(fecha, fuente). Orden: EXIF captura, EXIF digitalización,
    JSON de Takeout, EXIF fecha general, fecha de vídeo, nombre de
    archivo, sin fecha. Nunca la fecha de descarga del archivo."""
    exif_general = None
    if ext(p) in CONVERT | COPY_PHOTO and cargar_pil():
        try:
            with Image.open(p) as im:
                e = im.getexif()
                try:
                    sub = e.get_ifd(34665)
                except Exception:
                    sub = {}
                for val in (sub.get(36867), e.get(36867),
                            sub.get(36868), e.get(36868)):
                    d = parse_exif_date(val)
                    if d:
                        return d, "EXIF"
                exif_general = parse_exif_date(e.get(306))
        except Exception:
            pass
    d = sidecar_date(p, cache)
    if d:
        return d, "JSON Takeout"
    if exif_general:
        return exif_general, "EXIF"
    if ext(p) in VIDEO:
        d = movie_date(p)
        if d and 1990 <= d.year <= 2100:
            return d, "Vídeo"
    d = filename_date(p.name)
    if d:
        return d, "Nombre"
    return None, "Sin fecha"


class Item:
    def __init__(self, path):
        self.path = path
        self.kind = ("convertir" if ext(path) in CONVERT else
                     "vídeo" if ext(path) in VIDEO else "copiar")
        self.date = None
        self.source = "Sin fecha"
        self.sin_descargar = False

    @property
    def folder(self):
        return carpeta_por_fecha(self.date)

    def out_name(self, convertir):
        if convertir and self.kind == "convertir":
            return self.path.stem + ".jpg"
        return self.path.name


def scan(origin, exclude=(), progress=None):
    """Lista de fotos/vídeos del origen, con sus subcarpetas.

    No entra en las carpetas de `exclude` (el destino si está dentro
    del origen, y la carpeta «Convertidas JPG» en el paso 2), para no
    reprocesar lo ya organizado. Los enlaces no se siguen: se listan
    como excluidos. Devuelve (items, excluidos, ignorados).
    `progress(cuántos)` avisa según avanza la revisión.
    """
    origin = Path(origin)
    excluded_paths = set()
    for e in exclude:
        try:
            excluded_paths.add(Path(e).resolve())
        except Exception:
            pass
    items, excluded, ignored = [], [], 0
    for root, dirs, files in os.walk(origin):
        root = Path(root)
        keep = []
        for d in dirs:
            p = root / d
            if p.is_symlink():
                excluded.append((p, "enlace, no se sigue"))
            elif p.resolve() in excluded_paths:
                excluded.append((p, "carpeta excluida para no reprocesarla"))
            else:
                keep.append(d)
        dirs[:] = keep
        for name in files:
            if name.lower() in IGNORE_NAMES or name.lower().endswith(".json"):
                ignored += 1
                continue
            p = root / name
            if p.is_symlink():
                excluded.append((p, "enlace, no se sigue"))
            elif ext(p) in CONVERT | COPY_PHOTO | VIDEO:
                it = Item(p)
                # Detectar sin descargar antes de leer fechas: abrir
                # un marcador forzaría a Windows/iCloud a bajarlo.
                it.sin_descargar = cloud_placeholder(p)
                items.append(it)
                if progress:
                    try:
                        progress(len(items))
                    except Exception:
                        pass
            else:
                ignored += 1
    cache = {}
    for n, it in enumerate(items, 1):
        if progress:
            try:
                progress(len(items) + n)
            except Exception:
                pass
        if it.sin_descargar:
            # No abrirlo: fecha solo por el nombre, o «Sin fecha».
            it.date = filename_date(it.path.name)
            it.source = "Nombre" if it.date else "Sin fecha"
        else:
            it.date, it.source = photo_date(it.path, cache)
    # Vídeo de Live Photo sin fecha propia: hereda la de su foto pareja.
    photos = {(it.path.parent, it.path.stem.lower()): it
              for it in items if it.kind != "vídeo" and it.date}
    for it in items:
        if it.kind == "vídeo" and it.source in ("Sin fecha", "Nombre"):
            pair = photos.get((it.path.parent, it.path.stem.lower()))
            if pair:
                it.date, it.source = pair.date, "Foto pareja"
    items.sort(key=lambda it: (it.date or datetime.max, str(it.path).lower()))
    return items, excluded, ignored


def total_size(items):
    size = 0
    for i in items:
        try:
            size += i.path.stat().st_size
        except OSError:
            pass
    return size


def size_text(size):
    gb = size / 1024 ** 3
    return f"{gb:.2f} GB" if gb >= 0.1 else f"{size / 1024 ** 2:.0f} MB"


def items_sin_descargar(items):
    return [i for i in items if getattr(i, "sin_descargar", False)]


def separar_sin_descargar(items):
    """(ya_descargados, saltados) para copiar solo lo que ya está.

    Saltados va como excluidos (ruta, motivo) para que salgan en
    la lista final con su conteo, sin abrirlos ni forzar a
    Windows/iCloud a bajarlos al copiar, que es donde se atasca.
    """
    ya = [i for i in items if not getattr(i, "sin_descargar", False)]
    saltados = [(i.path, "sin descargar en este ordenador, saltada; "
                         "descárgala y repite el Paso 1")
                for i in items_sin_descargar(items)]
    return ya, saltados


def aviso_sin_descargar(items, max_ejemplos=5):
    """Texto en lenguaje llano si hay archivos solo en la nube, o ''."""
    pendientes = items_sin_descargar(items)
    if not pendientes:
        return ""
    size = total_size(pendientes)
    lines = [
        f"Ojo: {len(pendientes)} de {len(items)} fotos o vídeos "
        f"parecen estar solo en iCloud, sin descargar en este "
        f"ordenador ({size_text(size)}).",
        "",
        "Puedes copiar forzando la descarga: al leer cada archivo "
        "para copiarlo, Windows/iCloud lo baja en ese momento. "
        "Puede tardar según tu conexión; el que se atasque se "
        "salta tras una espera y queda en la lista final, y "
        "cancelar responde siempre. O copiar solo las que ya "
        "están descargadas y saltar estas para repetir el Paso 1 "
        "cuando estén bajadas.",
        "",
        "Ejemplos sin descargar:",
    ]
    for it in pendientes[:max_ejemplos]:
        lines.append(f"• {it.path.name}")
    if len(pendientes) > max_ejemplos:
        lines.append(f"• … y {len(pendientes) - max_ejemplos} más")
    lines += [
        "",
        "Este programa no puede iniciar sesión en iCloud ni activar "
        "«Fotos de iCloud» por ti, y nunca te pedirá tu contraseña.",
    ]
    return "\n".join(lines)


def free_space(dest):
    """Espacio libre en el disco del destino, o None si no se sabe."""
    p = Path(dest)
    while not p.exists() and p.parent != p:
        p = p.parent
    try:
        return shutil.disk_usage(p).free
    except Exception:
        return None


def same_content(a, b):
    """True si dos archivos son idénticos byte a byte."""
    try:
        if a.stat().st_size != b.stat().st_size:
            return False
        def digest(p):
            h = hashlib.sha256()
            with p.open("rb") as f:
                for chunk in iter(lambda: f.read(1024 * 256), b""):
                    h.update(chunk)
            return h.hexdigest()
        return digest(a) == digest(b)
    except Exception:
        return False


def unique_path(folder, name, used):
    folder.mkdir(parents=True, exist_ok=True)
    stem, suffix = Path(name).stem, Path(name).suffix
    cand, n = name, 2
    while (folder / cand).exists() or (str(folder).lower(), cand.lower()) in used:
        cand = f"{stem} ({n}){suffix}"
        n += 1
    used.add((str(folder).lower(), cand.lower()))
    return folder / cand


def convert_heic(src, out, date):
    """Convierte HEIC/HEIF a JPG conservando EXIF y perfil de color,
    como en el Conversor v1.1 probado."""
    if not cargar_pil():
        raise RuntimeError(
            "Faltan Pillow/pillow-heif. Cierra el programa y ábrelo con "
            "Iniciar.bat, que los instala solo la primera vez. "
            f"Detalle: {PIL_ERROR}")
    with Image.open(src) as im:
        exif = im.getexif()
        icc = im.info.get("icc_profile")
        im = ImageOps.exif_transpose(im)
        if im.mode in ("RGBA", "LA", "P"):
            im = im.convert("RGBA")
            fondo = Image.new("RGB", im.size, (255, 255, 255))
            fondo.paste(im, mask=im.split()[-1])
            im = fondo
        else:
            im = im.convert("RGB")
        try:
            exif[274] = 1  # orientación ya aplicada, no girar dos veces
            if date:
                txt = date.strftime("%Y:%m:%d %H:%M:%S")
                if not parse_exif_date(exif.get(36867)):
                    exif[36867] = txt
                    exif[36868] = txt
                if not parse_exif_date(exif.get(306)):
                    exif[306] = txt
            exif_bytes = exif.tobytes()
        except Exception:
            exif_bytes = None
        kwargs = {"quality": 95, "optimize": True}
        if exif_bytes:
            kwargs["exif"] = exif_bytes
        if icc:
            kwargs["icc_profile"] = icc
        im.save(out, "JPEG", **kwargs)


def copiar_por_trozos(src, tmp, latido=None):
    """Copia leyendo por trozos, con latido según avanza.

    Leer un archivo sin descargar fuerza a Windows/iCloud a
    bajarlo al copiar, que es la vía comprobada en Windows real.
    Por trozos se sabe si la
    copia avanza o se ha quedado pillada en ese archivo.
    """
    with Path(src).open("rb") as entrada, Path(tmp).open("wb") as salida:
        while True:
            trozo = entrada.read(1024 * 1024)
            if not trozo:
                break
            salida.write(trozo)
            if latido:
                try:
                    latido()
                except Exception:
                    pass


def carpeta_por_fecha(fecha):
    if fecha:
        return Path(str(fecha.year), f"{fecha.year}-{fecha.month:02}")
    return Path("Sin fecha")


def fecha_de_copiado(copiado, original, cache=None):
    """Fecha de captura leída del archivo ya copiado en destino.

    Nunca se decide «Sin fecha» leyendo el marcador de iCloud en
    origen: sin descargar no se puede leer su EXIF sin forzarlo, y
    así fotos con EXIF acababan en «Sin fecha» (probado con una
    foto con fecha de captura en sus propiedades). Una vez
    copiado, el archivo ya está descargado en local y su EXIF,
    fecha de vídeo, JSON o nombre mandan. Nunca fecha de descarga.
    """
    exif_general = None
    if ext(original) in CONVERT | COPY_PHOTO and cargar_pil():
        try:
            with Image.open(copiado) as im:
                e = im.getexif()
                try:
                    sub = e.get_ifd(34665)
                except Exception:
                    sub = {}
                for val in (sub.get(36867), e.get(36867),
                            sub.get(36868), e.get(36868)):
                    d = parse_exif_date(val)
                    if d:
                        return d, "EXIF"
                exif_general = parse_exif_date(e.get(306))
        except Exception:
            pass
    d = sidecar_date(original, cache if cache is not None else {})
    if d:
        return d, "JSON Takeout"
    if exif_general:
        return exif_general, "EXIF"
    if ext(original) in VIDEO:
        d = movie_date(copiado)
        if d and 1990 <= d.year <= 2100:
            return d, "Vídeo"
    d = filename_date(original.name)
    if d:
        return d, "Nombre"
    return None, "Sin fecha"


def procesar(items, dest_root, convertir, progress=None, latido=None,
             progress_detalle=None):
    """Copia (paso 1) o convierte+copia (paso 2) los items a dest_root
    ordenados por año/mes. Nunca sobrescribe y nunca borra originales.
    Si el archivo ya estaba de una vez anterior, lo salta y lo cuenta.
    Lo que falla se salta y se lista; el resto sigue."""
    dest_root = Path(dest_root)
    used = set()
    done = {"convertidas": 0, "copiadas": 0, "vídeos": 0,
            "sin fecha": 0, "ya estaban": 0}
    errors = []
    cache = {}
    for idx, it in enumerate(items, 1):
        if progress:
            try:
                progress(idx, len(items), it.path.name)
            except Exception:
                pass
        tmp = None
        try:
            folder = dest_root / it.folder
            folder.mkdir(parents=True, exist_ok=True)
            name = it.out_name(convertir)
            es_conversion = convertir and it.kind == "convertir"
            sin_descargar = getattr(it, "sin_descargar", False)
            # Ya estaba de una ejecución anterior, con su nombre o con
            # el sufijo « (2)», « (3)»... de un nombre repetido. Si
            # estaba sin descargar, la carpeta provisional puede ser
            # «Sin fecha» por no haber podido leer su EXIF en origen:
            # no se salta ahí, se copia (o se aprovecha la copia ya
            # hecha) y se clasifica por la fecha del copiado.
            stem, suffix = Path(name).stem, Path(name).suffix
            n = 1
            ya_estaba = False
            copia_previa = None
            while n < 10000:
                cand_name = name if n == 1 else f"{stem} ({n}){suffix}"
                cand = folder / cand_name
                key = (str(folder).lower(), cand_name.lower())
                if not cand.exists() and key not in used:
                    break
                if cand.exists() and key not in used and (
                        es_conversion
                        or (sin_descargar
                            and cand.stat().st_size
                            == it.path.stat().st_size)
                        or same_content(it.path, cand)):
                    if sin_descargar and not es_conversion:
                        copia_previa = cand
                    else:
                        used.add(key)
                        ya_estaba = True
                    break
                n += 1
            if ya_estaba:
                done["ya estaban"] += 1
                if not it.date:
                    done["sin fecha"] += 1
                continue
            if copia_previa is not None:
                # Ya copiado otra vez a la carpeta provisional:
                # su fecha se lee de esa copia local, sin volver
                # a forzar la descarga, y se recoloca si toca.
                tmp = copia_previa
                if progress_detalle:
                    try:
                        progress_detalle(idx, len(items), it.path,
                                         tmp, dict(done),
                                         list(errors))
                    except Exception:
                        pass
            else:
                out = unique_path(folder, name, used)
                tmp = out.with_name(out.name + ".tmp")
                if progress_detalle:
                    try:
                        progress_detalle(idx, len(items), it.path,
                                         tmp, dict(done),
                                         list(errors))
                    except Exception:
                        pass
                if es_conversion:
                    convert_heic(it.path, tmp, it.date)
                else:
                    # Leer para copiar fuerza la descarga si estaba
                    # solo en iCloud: es la vía que sí funciona.
                    copiar_por_trozos(it.path, tmp, latido=latido)
            # Fecha definitiva: del archivo ya copiado en destino,
            # nunca del marcador de iCloud en origen.
            if sin_descargar or not it.date or it.source == "Nombre":
                fecha, fuente = fecha_de_copiado(tmp, it.path, cache)
                if fecha:
                    it.date, it.source = fecha, fuente
            carpeta_final = dest_root / carpeta_por_fecha(it.date)
            if carpeta_final == folder and copia_previa is not None:
                used.add((str(folder).lower(), tmp.name.lower()))
                done["ya estaban"] += 1
                if not it.date:
                    done["sin fecha"] += 1
                tmp = None
                continue
            carpeta_final.mkdir(parents=True, exist_ok=True)
            if carpeta_final == folder and copia_previa is None:
                # Misma carpeta provisional y definitiva: el nombre
                # ya reservado al copiar es el bueno.
                os.replace(tmp, out)
                tmp = None
                if it.date:
                    ts = time.mktime(it.date.timetuple())
                    try:
                        os.utime(out, (ts, ts))
                    except Exception:
                        pass
                if es_conversion:
                    done["convertidas"] += 1
                elif it.kind == "vídeo":
                    done["vídeos"] += 1
                else:
                    done["copiadas"] += 1
                if not it.date:
                    done["sin fecha"] += 1
                continue
            # ¿Ya estaba en su carpeta definitiva de otra vez?
            n = 1
            ya_en_final = False
            while n < 10000:
                cand_name = name if n == 1 else f"{stem} ({n}){suffix}"
                cand = carpeta_final / cand_name
                key = (str(carpeta_final).lower(), cand_name.lower())
                if cand == tmp:
                    break
                if not cand.exists() and key not in used:
                    break
                if cand.exists() and key not in used and (
                        es_conversion or same_content(tmp, cand)):
                    used.add(key)
                    ya_en_final = True
                    break
                n += 1
            if ya_en_final:
                # La copia temporal o la provisional mal colocada
                # sobra: la buena ya está en su carpeta definitiva.
                # Nunca se toca el original de iCloud.
                tmp.unlink(missing_ok=True)
                tmp = None
                done["ya estaban"] += 1
                if not it.date:
                    done["sin fecha"] += 1
                continue
            out = unique_path(carpeta_final, name, used)
            os.replace(tmp, out)
            tmp = None
            if it.date:
                ts = time.mktime(it.date.timetuple())
                try:
                    os.utime(out, (ts, ts))
                except Exception:
                    pass
            if es_conversion:
                done["convertidas"] += 1
            elif it.kind == "vídeo":
                done["vídeos"] += 1
            else:
                done["copiadas"] += 1
            if not it.date:
                done["sin fecha"] += 1
        except Exception as e:
            try:
                if tmp is not None:
                    tmp.unlink(missing_ok=True)
            except Exception:
                pass
            errors.append((it.path, f"{type(e).__name__}: {e}"))
    return done, errors


def resumen_previo(paso, items, excluded, dest):
    heic = sum(1 for i in items if i.kind == "convertir")
    vid = sum(1 for i in items if i.kind == "vídeo")
    resto = len(items) - heic - vid
    sin = sum(1 for i in items if not i.date)
    size = total_size(items)
    if paso == 1:
        lines = [
            "PASO 1: Guardar ordenadas",
            "",
            f"Se van a copiar {len(items)} archivos ({size_text(size)}) a:",
            str(dest),
            "",
            f"• {heic} fotos HEIC/HEIF se copian tal cual, sin convertir",
            f"• {resto} fotos se copian tal cual",
            f"• {vid} vídeos también entran: se copian tal cual, "
            "ordenados por fecha junto a las fotos, sin convertirlos",
            f"• {sin} sin fecha de captura irán a la carpeta «Sin fecha»",
            "• El resto, por año y mes: 2024/2024-05, etc.",
            "• Nunca se borra ninguna foto ni ningún vídeo de iCloud "
            "ni de la carpeta de origen.",
            "• Si algo ya estaba copiado de otra vez, se salta.",
        ]
    else:
        lines = [
            "PASO 2: Convertir a JPG",
            "",
            f"Se van a preparar {len(items)} archivos ({size_text(size)}) en:",
            str(dest),
            "",
            f"• {heic} fotos HEIC/HEIF se convierten a JPG",
            f"• {resto} fotos se copian tal cual",
            f"• {vid} vídeos también entran: no se convierten ni se "
            "borran, se copian tal cual a «Convertidas JPG» y se "
            "quedan también en las ordenadas del Paso 1",
            f"• {sin} sin fecha irán a «Sin fecha» dentro de "
            f"«{CARPETA_CONVERTIDAS}»",
            "• Queda todo ordenado por año y mes, igual que el paso 1.",
            "• Solo se convierten las HEIC/HEIF a JPG. Nada del paso 1 "
            "se borra: las HEIC y los vídeos ordenados se quedan, y de "
            "iCloud no se borra nada nunca.",
            "• Si una ya estaba convertida de otra vez, se salta.",
        ]
    if excluded:
        lines.append(f"• {len(excluded)} excluidos sin tocar "
                     "(enlaces o carpetas ya organizadas)")
    if paso == 1:
        aviso = aviso_sin_descargar(items)
        if aviso:
            lines += ["", aviso]
    libre = free_space(dest)
    if libre is not None:
        lines.append(f"• Espacio libre en ese disco: {size_text(libre)}")
    return "\n".join(lines)


def resumen_final(paso, done, errors, excluded):
    total = (done["convertidas"] + done["copiadas"] + done["vídeos"]
             + done["ya estaban"])
    lines = [
        f"Paso {paso} terminado. Resumen:",
        f"• Archivos procesados: {total + len(errors)}",
    ]
    if paso == 2:
        lines.append(f"• Convertidas de HEIC a JPG: {done['convertidas']}")
    lines += [
        f"• Copiadas tal cual: {done['copiadas'] + done['vídeos']} "
        f"({done['copiadas']} fotos y {done['vídeos']} vídeos)",
        f"• Ya estaban de otra vez y se saltaron: {done['ya estaban']}",
        f"• En «Sin fecha»: {done['sin fecha']}",
        f"• No se pudieron y se saltaron: {len(errors)}",
    ]
    if excluded:
        lines.append(f"• Excluidos sin tocar: {len(excluded)}")
    lines.append("• No se ha borrado ninguna foto ni ningún vídeo de "
                 "iCloud ni del origen.")
    if paso == 1:
        lines.append("")
        lines.append("Los vídeos han quedado copiados tal cual, sin "
                     "convertir. Cuando quieras, pulsa el Paso 2 para "
                     "convertir solo las HEIC a JPG.")
    else:
        lines.append("")
        lines.append(f"Las fotos y vídeos listos están en la carpeta "
                     f"«{CARPETA_CONVERTIDAS}», dentro del destino. "
                     "Los vídeos no se han convertido ni borrado.")
    for p, e in errors:
        lines.append(f"  No se pudo: {p} — {e}")
    for p, e in excluded:
        lines.append(f"  Excluido: {p} — {e}")
    return "\n".join(lines)


def validar(origen, destino):
    """Devuelve texto de aviso si algo impide empezar, o '' si vale.
    Siempre con salida: qué corregir."""
    if not origen:
        return ("Falta la carpeta de origen.\n\n"
                "Pulsa «1. Elegir carpeta de iCloud» y elige la carpeta "
                "donde están las fotos.")
    if not destino:
        return ("Falta la carpeta de destino.\n\n"
                "Pulsa «2. Elegir carpeta de destino» y elige, por "
                "ejemplo, una carpeta en un disco externo.")
    if not Path(origen).is_dir():
        return (f"La carpeta de origen no existe:\n{origen}\n\n"
                "Elige otra carpeta con el botón 1.")
    o, d = Path(origen).resolve(), Path(destino).resolve()
    if o == d:
        return ("El destino es la misma carpeta que el origen.\n\n"
                "Elige una carpeta de destino distinta, por ejemplo en "
                "un disco externo.")
    if o in d.parents:
        # Destino dentro del origen: vale, se excluye al revisar.
        return ""
    if d in o.parents:
        return ("La carpeta de iCloud está dentro de la de destino, y "
                "eso mezclaría las fotos originales con las ordenadas.\n\n"
                "Elige una carpeta de destino que no contenga a la de "
                "iCloud.")
    return ""


def aviso_destino_dentro(origen, destino):
    try:
        return Path(origen).resolve() in Path(destino).resolve().parents
    except Exception:
        return False


# ---------------------------------------------------------------- interfaz
def main():
    import tkinter as tk
    from tkinter import filedialog, messagebox, ttk

    root = tk.Tk()
    root.title(f"Sacar fotos de iCloud {VERSION}")
    root.minsize(700, 680)
    # La ventana principal se ve desde el primer momento. Antes se
    # ocultaba (withdraw) mientras salía la preparación como ventana
    # hija suya: en Windows una ventana hija de una oculta puede
    # quedar invisible y parecer que el programa «no hace nada».
    origen_var, destino_var = tk.StringVar(), tk.StringVar()
    state = {"errors": [], "running": False,
             "hijo_paso": None, "paso_id": 0}

    def cerrar_programa():
        # La X cierra siempre al instante, aunque iCloud no
        # responda: se paran los hijos sin esperarlos.
        parar_hijo(state.get("hijo_paso"))
        root.destroy()

    root.protocol("WM_DELETE_WINDOW", cerrar_programa)
    # NADA de tocar carpetas antes de enseñar la ventana. La v1.0
    # abría y la v1.1 dejó de abrir en un Windows real: lo único
    # nuevo al arrancar era cargar las carpetas recordadas y probar
    # con is_dir() las rutas habituales de iCloud, antes del
    # mainloop. Si iCloud (o un disco externo recordado) tarda o se
    # atasca al responder a esa comprobación, la ventana nunca
    # llega a verse: exe que «no hace nada» y .py en ventana negra.
    # Esas facilidades se buscan después, en segundo plano, con la
    # ventana ya visible y usable; si se atascan, se elige a mano.

    frm = ttk.Frame(root, padding=14)
    frm.pack(fill="both", expand=True)
    frm.columnconfigure(0, weight=1)

    ttk.Label(frm, text="Sacar fotos de iCloud, en dos pasos",
              font=("Segoe UI", 15, "bold")).grid(
        row=0, column=0, sticky="w", pady=(0, 6))
    ttk.Label(frm, wraplength=660, text=(
        "Elige la carpeta de destino y pulsa «Paso 1»: copia "
        "forzando la descarga de lo que falte y ordena por la "
        "fecha de cada foto ya copiada. Después, «Paso 2» crea "
        "«Convertidas JPG».\n"
        "Nunca se borra nada de iCloud ni del origen."
    )).grid(row=1, column=0, sticky="w", pady=(0, 10))

    def fila(r, texto_boton, var):
        def elegir():
            elegida = filedialog.askdirectory() or var.get()
            var.set(elegida)
            guardar_ultimas_carpetas(origen_var.get().strip(),
                                     destino_var.get().strip())
        ttk.Button(frm, text=texto_boton, command=elegir
                   ).grid(row=r, column=0, sticky="w", pady=3)
        ttk.Entry(frm, textvariable=var).grid(
            row=r + 1, column=0, sticky="ew", pady=(0, 8))

    fila(2, "1. Elegir carpeta de iCloud (origen)", origen_var)
    fila(4, "2. Elegir carpeta de destino (disco externo)", destino_var)

    botones = ttk.Frame(frm)
    botones.grid(row=6, column=0, sticky="w", pady=6)
    paso1_btn = ttk.Button(botones, text="Paso 1: Guardar ordenadas")
    paso1_btn.pack(side="left", ipadx=10, ipady=8)
    paso2_btn = ttk.Button(botones, text="Paso 2: Convertir a JPG")
    paso2_btn.pack(side="left", padx=10, ipadx=10, ipady=8)
    bar = ttk.Progressbar(frm, maximum=100)
    bar.grid(row=7, column=0, sticky="ew", pady=4)
    status = ttk.Label(frm, text="")
    status.grid(row=8, column=0, sticky="w")
    log = tk.Text(frm, height=9, wrap="word")
    log.grid(row=9, column=0, sticky="nsew", pady=6)
    frm.rowconfigure(9, weight=1)

    btns = ttk.Frame(frm)
    btns.grid(row=10, column=0, sticky="w")
    # Solo vale si hay carpeta elegida o detectada; si no, apagado
    # para que no confunda como en la antigua primera pantalla.
    open_origen_btn = ttk.Button(btns, text="Abrir carpeta de iCloud",
                                 state="disabled")
    open_origen_btn.pack(side="left")
    open_btn = ttk.Button(btns, text="Abrir carpeta de destino",
                          state="disabled")
    open_btn.pack(side="left", padx=6)
    copy_btn = ttk.Button(btns, text="Copiar lista de errores",
                          state="disabled")
    copy_btn.pack(side="left")
    prep_btn = ttk.Button(btns, text="Asistente")
    prep_btn.pack(side="left", padx=6)
    cancelar_paso_btn = ttk.Button(
        btns, text="Cancelar", state="disabled")
    cancelar_paso_btn.pack(side="left", padx=6)

    def say(txt):
        log.insert("end", txt + "\n")
        log.see("end")

    def buscar_carpetas_en_segundo_plano():
        """Recordadas/propuesta de iCloud, sin bloquear la ventana.

        Toca el disco y carpetas de nube: puede tardar o atascarse
        en algún equipo, así que va en un hilo aparte y solo rellena
        lo que la persona no haya elegido ya a mano.
        """
        def trabajar():
            try:
                ultimo_origen, ultimo_destino = cargar_ultimas_carpetas()
                propuesta = ("" if ultimo_origen
                             else proponer_carpeta_icloud())
            except Exception:
                return
            def aplicar():
                if ultimo_origen and not origen_var.get().strip():
                    origen_var.set(ultimo_origen)
                elif propuesta and not origen_var.get().strip():
                    origen_var.set(propuesta)
                    say("He encontrado tu carpeta habitual de iCloud "
                        f"y la he puesto como origen:\n{propuesta}\n"
                        "Si no es esa, cámbiala con el botón 1.")
                if ultimo_destino and not destino_var.get().strip():
                    destino_var.set(ultimo_destino)
                if (ultimo_origen or ultimo_destino) and not propuesta:
                    say("He puesto las últimas carpetas que elegiste. "
                        "Cámbialas con los botones 1 y 2 si quieres "
                        "otras.")
            try:
                root.after(0, aplicar)
            except Exception:
                pass
        threading.Thread(target=trabajar, daemon=True).start()

    def abrir_carpeta(ruta, titulo):
        # Sin probar exists(): en una carpeta de iCloud esa
        # comprobación puede atascarse y congelar la ventana.
        if ruta:
            try:
                os.startfile(ruta)  # Windows
                return True
            except Exception as e:
                messagebox.showinfo(
                    titulo,
                    f"No se pudo abrir sola. Ábrela tú:\n{ruta}\n\n{e}")
                return False
        return False

    def abrir_origen():
        o = origen_var.get().strip()
        if abrir_carpeta(o, "Abrir carpeta de iCloud"):
            status.configure(
                text="Carpeta de iCloud abierta en el Explorador.")
            return
        # Sin probar rutas de iCloud aquí: esa comprobación puede
        # atascarse en algún equipo y congelar la ventana. La
        # propuesta ya se busca en segundo plano al abrir.
        messagebox.showinfo(
            "Abrir carpeta de iCloud",
            "Todavía no hay carpeta de iCloud que abrir.\n\n"
            "Elígela con el botón 1. La ruta habitual es "
            "Imágenes\\iCloud Photos\\Downloads.")

    open_origen_btn.configure(command=abrir_origen)

    def _refrescar_abrir_origen(*_args):
        open_origen_btn.configure(
            state="normal" if origen_var.get().strip() else "disabled")
    origen_var.trace_add("write", _refrescar_abrir_origen)

    def abrir_microsoft_store():
        """Abre la ficha oficial de iCloud; si falla, la ayuda de Apple."""
        for url in (URL_ICLOUD_MICROSOFT_STORE, URL_ICLOUD_WINDOWS):
            try:
                if webbrowser.open(url):
                    status.configure(text=(
                        "Microsoft Store abierto. Instala «iCloud», "
                        "inicia sesión y vuelve aquí."))
                    return
            except Exception:
                continue
        messagebox.showinfo(
            "Descargar iCloud",
            "No se pudo abrir solo. Abre Microsoft Store, busca "
            "«iCloud» e instálalo. Después vuelve aquí.")

    def mostrar_asistente(inicial=False):
        """Asistente corto en dos ventanas. True si va a la principal.

        Ventana 1: ¿iCloud descargado, sesión iniciada y «Fotos de
        iCloud» activado? Sin botón de abrir la carpeta: si aún no
        está, no vale para nada. Ventana 2: carpeta de iCloud, ya
        propuesta si la búsqueda en segundo plano la ha encontrado.
        Salir siempre, sin tocar
        nada. Nunca pide la contraseña de Apple.
        """
        resultado = {"entrar": False}

        def ventana(titulo):
            dlg = tk.Toplevel(root)
            dlg.title(titulo)
            dlg.transient(root)
            dlg.lift()
            try:
                dlg.focus_force()
            except Exception:
                pass
            dlg.grab_set()
            return dlg

        # --- Ventana 1: preparar iCloud ---
        dlg = ventana("Asistente: primero iCloud")
        ttk.Label(dlg, wraplength=520, justify="left",
                  font=("Segoe UI", 13, "bold"), text=(
                      "¿Ya has descargado iCloud, iniciado sesión "
                      "con tu cuenta y activado «Fotos de iCloud»?")
                  ).pack(padx=16, pady=(14, 8), anchor="w")
        ttk.Label(dlg, text=TEXTO_ASISTENTE_1, wraplength=520,
                  justify="left").pack(padx=16, pady=(0, 12),
                                        anchor="w")
        fila = ttk.Frame(dlg)
        fila.pack(padx=16, pady=(0, 14), anchor="w")
        paso = {"seguir": False}

        def continuar_1():
            paso["seguir"] = True
            dlg.destroy()

        def salir_1():
            paso["seguir"] = False
            dlg.destroy()

        ttk.Button(fila, text="Abrir Microsoft Store",
                   command=abrir_microsoft_store).pack(
                       side="left", ipadx=8, ipady=6)
        ttk.Button(fila, text="Ya lo he hecho, continuar",
                   command=continuar_1).pack(
                       side="left", padx=8, ipadx=10, ipady=8)
        ttk.Button(fila, text="Salir del programa",
                   command=salir_1).pack(
                       side="left", ipadx=8, ipady=6)
        dlg.protocol("WM_DELETE_WINDOW", salir_1)
        dlg.wait_window()
        if not paso["seguir"]:
            return False

        # --- Ventana 2: carpeta origen ---
        # Solo cerciorarse de la carpeta origen: propuesta si se
        # detecta o se recuerda, elegir otra si no es esa. Nada de
        # escanear ni descargar aquí: el Paso 1 copia forzando la
        # descarga de lo que falte.
        dlg2 = ventana("Asistente: tu carpeta de iCloud")
        ttk.Label(dlg2, text="Tu carpeta de iCloud",
                  font=("Segoe UI", 13, "bold")).pack(
                      padx=16, pady=(14, 8), anchor="w")
        ttk.Label(dlg2, text=TEXTO_ASISTENTE_2, wraplength=520,
                  justify="left").pack(padx=16, pady=(0, 10),
                                        anchor="w")
        ttk.Entry(dlg2, textvariable=origen_var, width=72).pack(
            padx=16, fill="x", pady=(0, 6))
        no_mostrar_var = tk.BooleanVar(
            value=not mostrar_asistente_al_abrir())
        ttk.Checkbutton(
            dlg2, variable=no_mostrar_var,
            text="No volver a mostrar el asistente"
        ).pack(padx=16, pady=(0, 10), anchor="w")
        fila_elegir = ttk.Frame(dlg2)
        fila_elegir.pack(padx=16, pady=(0, 8), anchor="w")
        fila = ttk.Frame(dlg2)
        fila.pack(padx=16, pady=(0, 14), anchor="w")

        def cerrar(entrar):
            guardar_no_mostrar_asistente(no_mostrar_var.get())
            if origen_var.get().strip():
                guardar_ultimas_carpetas(
                    origen_var.get().strip(),
                    destino_var.get().strip())
            resultado["entrar"] = entrar
            dlg2.destroy()

        def elegir_carpeta():
            elegida = filedialog.askdirectory() or origen_var.get()
            origen_var.set(elegida)
            if elegida.strip():
                guardar_ultimas_carpetas(
                    elegida.strip(), destino_var.get().strip())

        def continuar_2():
            if origen_var.get().strip():
                cerrar(True)
            else:
                messagebox.showwarning(
                    "Falta la carpeta",
                    "Elige primero tu carpeta de iCloud con el "
                    "botón «Elegir carpeta». La habitual es "
                    "Imágenes\\iCloud Photos\\Downloads.")

        def salir_2():
            cerrar(False)

        elegir_btn = ttk.Button(fila_elegir, text="Elegir carpeta",
                                command=elegir_carpeta)
        elegir_btn.pack(side="left", ipadx=8, ipady=6)
        continuar_btn = ttk.Button(
            fila, text="Ya lo he hecho, continuar",
            command=continuar_2)
        continuar_btn.pack(side="left", ipadx=10, ipady=8)
        ttk.Button(fila, text="Salir del programa",
                   command=salir_2).pack(side="left", padx=8,
                                         ipadx=8, ipady=6)
        dlg2.protocol("WM_DELETE_WINDOW", salir_2)
        dlg2.wait_window()
        return resultado["entrar"]

    def abrir_asistente():
        if not mostrar_asistente(False):
            root.destroy()
            return
        root.lift()

    prep_btn.configure(command=abrir_asistente)

    def abrir_destino():
        d = destino_var.get().strip()
        if d:
            try:
                os.startfile(d)  # Windows
            except Exception as e:
                messagebox.showinfo(
                    "Abrir destino",
                    f"No se pudo abrir sola. Ábrela tú:\n{d}\n\n{e}")
        else:
            messagebox.showinfo(
                "Abrir destino",
                "Todavía no hay carpeta de destino que abrir. "
                "Elígela con el botón 2 y haz el Paso 1.")

    open_btn.configure(command=abrir_destino)

    def copiar_errores():
        txt = "\n".join(f"{p} — {e}" for p, e in state["errors"])
        root.clipboard_clear()
        root.clipboard_append(txt or "Sin errores.")
        status.configure(text="Lista de errores copiada.")

    copy_btn.configure(command=copiar_errores)

    def set_running(running):
        state["running"] = running
        estado = "disabled" if running else "normal"
        paso1_btn.configure(state=estado)
        paso2_btn.configure(state=estado)

    def ejecutar(paso):
        """Paso 1/2 en proceso hijo matable, sin colgar la ventana.

        Copiar forzando la descarga se mantiene: al leer cada
        archivo sin descargar para copiarlo, iCloud lo baja en ese
        momento (comprobado en Windows real). Si un archivo se
        atasca, tras SIN_RESPUESTA_PASO_SEGUNDOS sin avance se
        salta, queda en la lista y se sigue con el resto
        relanzando el hijo; lo ya copiado se salta solo. Cancelar
        y la X responden al instante.
        """
        if state["running"]:
            return
        origen = origen_var.get().strip()
        destino = destino_var.get().strip()
        # Solo texto vacío se mira aquí: probar carpetas de iCloud
        # en el hilo de la ventana puede atascarla si iCloud no
        # responde. Validar, revisar y copiar va en el hijo.
        if not origen or not destino:
            messagebox.showwarning(
                "Antes de empezar",
                validar(origen, destino) or "Falta una carpeta.")
            return
        guardar_ultimas_carpetas(origen, destino)
        set_running(True)
        bar.configure(value=0)
        status.configure(text="Revisando las fotos…")
        state["paso_id"] = state.get("paso_id", 0) + 1
        mi_id = state["paso_id"]
        sesion = {
            "proc": None, "protocolo": None, "offset": 0,
            "fase": "revisando", "ultimo_evento": time.monotonic(),
            "ruta_actual": "", "tmp_actual": "", "done": {},
            "errores": [], "saltar": [], "atascados": [],
            "terminada": False, "respuesta": "",
        }

        def viva():
            return (not sesion["terminada"]
                    and state.get("paso_id") == mi_id)

        def terminar_con_aviso(titulo, txt):
            if not viva():
                return
            sesion["terminada"] = True
            parar_hijo(sesion["proc"])
            state["hijo_paso"] = None
            cancelar_paso_btn.configure(state="disabled")
            set_running(False)
            status.configure(text="")
            messagebox.showwarning(titulo, txt)

        def terminar(estado, done=None, errores=None, excluidos=None):
            if not viva():
                return
            sesion["terminada"] = True
            parar_hijo(sesion["proc"])
            state["hijo_paso"] = None
            cancelar_paso_btn.configure(state="disabled")
            set_running(False)
            done = done or sesion["done"] or {
                "convertidas": 0, "copiadas": 0, "vídeos": 0,
                "sin fecha": 0, "ya estaban": 0}
            for clave in ("convertidas", "copiadas", "vídeos",
                          "sin fecha", "ya estaban"):
                done.setdefault(clave, 0)
            errores = (errores if errores is not None
                       else sesion["errores"]) + sesion["atascados"]
            excluidos = excluidos or []
            state["errors"] = errores + excluidos
            bar.configure(value=100 if estado == "terminado" else 0)
            open_btn.configure(state="normal")
            copy_btn.configure(
                state="normal" if state["errors"] else "disabled")
            if estado == "cancelado":
                status.configure(text=f"Paso {paso} cancelado.")
                say(f"Paso {paso} cancelado sin esperar a iCloud. "
                    "Lo ya copiado se queda como está, los "
                    "originales no se han tocado y puedes repetir "
                    "el paso: lo hecho se salta.")
            elif estado == "sin_respuesta":
                status.configure(
                    text="iCloud no responde revisando.")
                say("iCloud no responde al revisar la carpeta, "
                    "así que he parado para no dejarte esperando. "
                    "No se ha tocado nada. Vuelve a pulsar el "
                    "paso otro rato.")
            else:
                status.configure(text=f"Paso {paso} terminado.")
            if sesion["atascados"]:
                say(f"Se saltaron {len(sesion['atascados'])} "
                    "archivos que se atascaron al copiar/"
                    "descargar, tras la espera. Quedan en la "
                    "lista; repite el Paso 1 otro rato y se "
                    "intentarán solo esos y los que falten.")
            if estado == "terminado" or done.get("copiadas") or \
                    done.get("convertidas") or done.get("vídeos") or \
                    done.get("ya estaban"):
                say(resumen_final(paso, done, errores, excluidos))
            say("")

        def cancelar_paso():
            if not viva():
                return
            # Borrar el temporal a medias del destino, si lo hay:
            # es un archivo nuestro, no un original.
            if sesion["tmp_actual"]:
                try:
                    Path(sesion["tmp_actual"]).unlink(missing_ok=True)
                except Exception:
                    pass
            parar_hijo(sesion["proc"])
            terminar("cancelado")

        cancelar_paso_btn.configure(
            state="normal", command=cancelar_paso)

        def responder(texto):
            sesion["respuesta"] = texto
            try:
                (sesion["protocolo"] / "respuesta.txt").write_text(
                    texto, encoding="utf-8")
            except Exception:
                pass
            sesion["fase"] = "copiando"
            sesion["ultimo_evento"] = time.monotonic()

        def preguntar_sin_descargar(aviso):
            """Devuelve 'forzar', 'solo' o 'cancelar'."""
            resultado = {"opcion": "cancelar"}
            dlg = tk.Toplevel(root)
            dlg.title("Fotos o vídeos sin descargar")
            dlg.transient(root)
            dlg.grab_set()
            ttk.Label(dlg, text=aviso, wraplength=560,
                      justify="left").pack(padx=16, pady=14, anchor="w")
            fila_btns = ttk.Frame(dlg)
            fila_btns.pack(padx=16, pady=(0, 14), anchor="w")

            def elegir(opcion):
                resultado["opcion"] = opcion
                dlg.destroy()

            ttk.Button(
                fila_btns, text="Copiar forzando la descarga",
                command=lambda: elegir("forzar")).pack(
                    side="left", ipadx=8, ipady=6)
            ttk.Button(
                fila_btns, text="Copiar solo las ya descargadas",
                command=lambda: elegir("solo")).pack(
                    side="left", padx=8, ipadx=8, ipady=6)
            ttk.Button(
                fila_btns, text="Cancelar",
                command=lambda: elegir("cancelar")).pack(
                    side="left", ipadx=8, ipady=6)
            dlg.protocol("WM_DELETE_WINDOW", lambda: elegir("cancelar"))
            dlg.wait_window()
            return resultado["opcion"]

        def al_previo(evento):
            sesion["fase"] = "esperando_respuesta"
            necesario = evento.get("necesario", 0)
            necesario_ya = evento.get("necesario_descargadas", 0)
            libre = evento.get("libre")
            sin = evento.get("sin_descargar", 0)
            opcion = "forzar"
            if paso == 1 and sin and evento.get("aviso"):
                opcion = preguntar_sin_descargar(evento["aviso"])
                if not viva():
                    return
                if opcion == "cancelar":
                    responder("cancelar")
                    return
                if opcion == "solo" and not evento.get(
                        "ya_descargadas"):
                    responder("cancelar")
                    terminar_con_aviso(
                        "Todas sin descargar",
                        "Todas las fotos y vídeos están solo en "
                        "iCloud, sin descargar en este ordenador, "
                        "así que no hay ninguna que copiar "
                        "todavía.\n\nPulsa el Paso 1 otra vez y "
                        "elige «Copiar forzando la descarga».")
                    return
            hace_falta = necesario_ya if opcion == "solo" else necesario
            if libre is not None and libre < hace_falta:
                responder("cancelar")
                terminar_con_aviso(
                    "No cabe en ese disco",
                    f"Hacen falta unos {size_text(hace_falta)} y "
                    f"en ese disco quedan {size_text(libre)} "
                    "libres.\n\nNo se ha tocado nada. Libera "
                    "espacio o elige otra carpeta de destino con "
                    "el botón 2.")
                return
            txt = (evento.get("resumen_solo")
                   if opcion == "solo" and evento.get("resumen_solo")
                   else evento.get("resumen", ""))
            if opcion == "forzar" and sin:
                txt += (f"\n\n{sin} están sin descargar: al "
                        "copiarlos se forzará su descarga. Puede "
                        "tardar; el que se atasque se saltará tras "
                        "la espera y quedará en la lista final.")
            if not messagebox.askokcancel(
                    "Esto es lo que va a pasar", txt):
                responder("cancelar")
                return
            say(txt)
            say("")
            responder(opcion)

        def lanzar():
            protocolo = Path(tempfile.mkdtemp(prefix="sacar_paso_"))
            sesion["protocolo"] = protocolo
            sesion["offset"] = 0
            sesion["fase"] = "revisando"
            sesion["ultimo_evento"] = time.monotonic()
            sesion["ruta_actual"] = ""
            sesion["tmp_actual"] = ""
            try:
                proc = lanzar_hijo_paso(
                    paso, origen, destino, protocolo,
                    saltar=sesion["saltar"])
            except Exception as e:
                terminar_con_aviso(
                    "Algo falló",
                    f"No se ha podido arrancar el paso {paso} en "
                    f"este ordenador:\n{e}\n\nNo se ha tocado nada.")
                return
            sesion["proc"] = proc
            state["hijo_paso"] = proc
            # Si ya se respondió en un intento anterior (relaunch
            # tras saltar un atascado), no volver a preguntar.
            if sesion["respuesta"] in ("forzar", "solo"):
                try:
                    (protocolo / "respuesta.txt").write_text(
                        sesion["respuesta"], encoding="utf-8")
                except Exception:
                    pass
            root.after(200, revisar_eventos)

        def saltar_atascado_y_seguir():
            ruta = sesion["ruta_actual"]
            if sesion["tmp_actual"]:
                try:
                    Path(sesion["tmp_actual"]).unlink(missing_ok=True)
                except Exception:
                    pass
            parar_hijo(sesion["proc"])
            if not ruta or len(sesion["saltar"]) >= 50:
                terminar("sin_respuesta")
                return
            sesion["saltar"].append(ruta)
            sesion["atascados"].append((
                Path(ruta),
                "se atascó al copiar/descargar y se saltó tras "
                f"{SIN_RESPUESTA_PASO_SEGUNDOS} segundos sin "
                "avance"))
            say(f"Ese archivo no responde y lo salto para seguir "
                f"con el resto:\n{ruta}")
            status.configure(
                text="Un archivo se atascó; lo salto y sigo…")
            lanzar()

        def revisar_eventos():
            if not viva():
                return
            proc = sesion["proc"]
            protocolo = sesion["protocolo"]
            try:
                datos = (protocolo / "eventos.jsonl").read_bytes()
            except Exception:
                datos = b""
            if len(datos) > sesion["offset"]:
                trozo = datos[sesion["offset"]:]
                sesion["offset"] = len(datos)
                for linea in trozo.decode(
                        "utf-8", errors="replace").splitlines():
                    if not viva():
                        return
                    try:
                        evento = json.loads(linea)
                    except Exception:
                        continue
                    sesion["ultimo_evento"] = time.monotonic()
                    tipo = evento.get("tipo")
                    if tipo == "revisando":
                        sesion["fase"] = "revisando"
                        status.configure(text=(
                            "Revisando las fotos… "
                            f"({evento.get('cuantas', 0)})"))
                    elif tipo == "previo":
                        if sesion["respuesta"] in ("forzar", "solo"):
                            # Relanzado tras saltar un atascado: la
                            # respuesta ya está escrita, no se
                            # pregunta otra vez.
                            sesion["fase"] = "copiando"
                        else:
                            al_previo(evento)
                    elif tipo == "progreso":
                        sesion["fase"] = "copiando"
                        if evento.get("ruta"):
                            sesion["ruta_actual"] = evento["ruta"]
                        if evento.get("tmp"):
                            sesion["tmp_actual"] = evento["tmp"]
                        if evento.get("done"):
                            sesion["done"] = evento["done"]
                        if evento.get("errores") is not None:
                            sesion["errores"] = [
                                (Path(p), e)
                                for p, e in evento["errores"]]
                        total = evento.get("total", 0)
                        i = evento.get("i", 0)
                        bar.configure(
                            value=100 * i / total if total else 100)
                        status.configure(text=(
                            f"{i} de {total}: "
                            f"{evento.get('nombre', '')}"))
                    elif tipo == "trabajando":
                        pass
                    elif tipo == "aviso":
                        terminar_con_aviso(
                            evento.get("titulo", "Aviso"),
                            evento.get("texto", ""))
                        return
                    elif tipo == "resultado":
                        if evento.get("estado") == "cancelado":
                            terminar("cancelado")
                        else:
                            terminar(
                                "terminado",
                                done=evento.get("done") or {},
                                errores=[(Path(p), e) for p, e in
                                         evento.get("errores", [])],
                                excluidos=[
                                    (Path(p), e) for p, e in
                                    evento.get("excluidos", [])])
                        return
            if not viva():
                return
            if sesion["fase"] != "esperando_respuesta" and (
                    time.monotonic() - sesion["ultimo_evento"]
                    > SIN_RESPUESTA_PASO_SEGUNDOS):
                if sesion["fase"] == "copiando" and \
                        sesion["ruta_actual"]:
                    saltar_atascado_y_seguir()
                else:
                    parar_hijo(proc)
                    terminar("sin_respuesta")
                return
            if proc.poll() is not None:
                # Murió sin resultado: si era copiando un archivo,
                # se salta ese y se sigue con el resto.
                if sesion["fase"] == "copiando" and \
                        sesion["ruta_actual"]:
                    saltar_atascado_y_seguir()
                else:
                    terminar("sin_respuesta")
                return
            try:
                root.after(200, revisar_eventos)
            except Exception:
                pass

        lanzar()

    paso1_btn.configure(command=lambda: ejecutar(1))
    paso2_btn.configure(command=lambda: ejecutar(2))
    # Ventana visible y usable antes que nada que toque disco/nube.
    root.update_idletasks()
    root.update()
    root.lift()
    try:
        root.focus_force()
    except Exception:
        pass
    root.after(150, buscar_carpetas_en_segundo_plano)
    if mostrar_asistente_al_abrir():
        if not mostrar_asistente(inicial=True):
            root.destroy()
            return
        root.lift()
    root.mainloop()


def cli(argv):
    """Uso sin ventana, para pruebas:
    SacarFotos.py --paso1 ORIGEN DESTINO
    SacarFotos.py --paso2 DESTINO
    Modo interno del proceso hijo (ventana):
    SacarFotos.py --paso-hijo PASO ORIGEN DESTINO --protocolo DIR
    """
    if argv[:1] == ["--paso-hijo"]:
        resto = argv[1:]
        protocolo = ""
        simular = "--simular-atasco" in resto
        posicionales = []
        i = 0
        while i < len(resto):
            if resto[i] == "--protocolo" and i + 1 < len(resto):
                protocolo = resto[i + 1]
                i += 2
            elif resto[i] == "--simular-atasco":
                i += 1
            else:
                posicionales.append(resto[i])
                i += 1
        if protocolo and len(posicionales) >= 3:
            return hijo_paso(int(posicionales[0]), posicionales[1],
                             posicionales[2], protocolo,
                             simular_atasco=simular)
        return 2
    if len(argv) >= 2 and argv[0] == "--paso1":
        origen, destino = argv[1], argv[2]
        aviso = validar(origen, destino)
        if aviso:
            print(aviso)
            return 2
        items, excluded, _ = scan(origen, exclude=[destino])
        print(resumen_previo(1, items, excluded, Path(destino)))
        if not items:
            print("Nada que hacer.")
            return 0
        done, errors = procesar(items, Path(destino), convertir=False)
        print(resumen_final(1, done, errors, excluded))
        return 0
    if len(argv) >= 2 and argv[0] == "--paso2":
        destino = argv[1]
        convertidas = Path(destino) / CARPETA_CONVERTIDAS
        items, excluded, _ = scan(destino, exclude=[convertidas])
        print(resumen_previo(2, items, excluded, convertidas))
        if not items:
            print("Nada que hacer. Haz primero el Paso 1.")
            return 0
        done, errors = procesar(items, convertidas, convertir=True)
        print(resumen_final(2, done, errors, excluded))
        return 0
    main()
    return 0


def _carpeta_del_programa():
    """Carpeta del .exe (o del .py), para dejar ultimo_error.txt."""
    try:
        if getattr(sys, "frozen", False):
            return Path(sys.executable).resolve().parent
        return Path(__file__).resolve().parent
    except Exception:
        return Path.cwd()


def guardar_ultimo_error(texto):
    """Deja ultimo_error.txt junto al programa; si no puede, en Temp.

    Devuelve la ruta escrita o ''. Nunca lanza: es la red de
    seguridad para que un fallo al arrancar no sea invisible en el
    .exe sin consola.
    """
    candidatas = []
    try:
        candidatas.append(_carpeta_del_programa())
    except Exception:
        pass
    for var in ("TEMP", "TMP", "APPDATA"):
        if os.environ.get(var):
            candidatas.append(Path(os.environ[var]))
    candidatas.append(Path.home())
    for carpeta in candidatas:
        try:
            ruta = carpeta / "ultimo_error.txt"
            ruta.write_text(texto, encoding="utf-8")
            return str(ruta)
        except Exception:
            continue
    return ""


def avisar_error_arranque(texto, ruta_error):
    """Mensaje visible aunque tkinter sea lo que ha fallado."""
    mensaje = (
        "Sacar fotos de iCloud no ha podido abrirse.\n\n"
        "No se ha tocado ninguna foto.\n"
        + (f"El detalle ha quedado en:\n{ruta_error}\n\n"
           if ruta_error else "")
        + "Pásale ese archivo (o una foto de esta ventana) a quien "
          "te pasó el programa.\n\n" + texto[:1200])
    if os.name == "nt":
        try:
            import ctypes
            ctypes.windll.user32.MessageBoxW(
                None, mensaje, "Sacar fotos de iCloud", 0x10)
            return
        except Exception:
            pass
    try:
        import tkinter as tk
        from tkinter import messagebox
        raiz = tk.Tk()
        raiz.withdraw()
        messagebox.showerror("Sacar fotos de iCloud", mensaje)
        raiz.destroy()
    except Exception:
        print(mensaje, file=sys.stderr)


def arranque(argv):
    """Entrada con red de seguridad: nada de fallar en silencio.

    El .exe va sin consola (--windowed), así que cualquier error
    antes de la ventana era invisible («no hace nada»). Ahora queda
    ultimo_error.txt junto al programa y sale un mensaje.
    """
    if argv[:1] == ["--comprobar-arranque"]:
        # Prueba automática en Windows: abre y cierra la ventana de
        # verdad, sin enseñar la preparación ni tocar fotos. Si esto
        # falla, el error queda en ultimo_error.txt y sale código 1.
        import tkinter as tk
        raiz = tk.Tk()
        raiz.title(f"Sacar fotos de iCloud {VERSION}")
        raiz.update_idletasks()
        raiz.update()
        raiz.destroy()
        return 0
    return cli(argv)


if __name__ == "__main__":
    try:
        raise SystemExit(arranque(sys.argv[1:]))
    except SystemExit:
        raise
    except BaseException:
        detalle = traceback.format_exc()
        ruta = guardar_ultimo_error(
            f"Sacar fotos de iCloud {VERSION}\n"
            f"{datetime.now():%Y-%m-%d %H:%M:%S}\n\n{detalle}")
        avisar_error_arranque(detalle, ruta)
        raise SystemExit(1)

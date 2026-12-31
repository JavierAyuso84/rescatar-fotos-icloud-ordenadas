"""Sacar fotos de iCloud 1.2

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
de origen. Antes del Paso 1 avisa si detecta fotos o vídeos que solo
están en la nube sin descargar en Windows, sin abrirlos para no
forzar una descarga masiva, y deja abrir la carpeta para marcar
«Mantener siempre en este dispositivo» o seguir igualmente.

Al abrir muestra una primera pantalla de preparación para descargar
iCloud para Windows, iniciar sesión y activar «Fotos de iCloud», y
solo entra cuando el usuario acepta que ya lo ha hecho. Se puede
marcar «no volver a mostrar» y volver a verla desde la ventana
principal. No puede instalar iCloud, iniciar sesión con la cuenta
de Apple ni activar «Fotos de iCloud» por ti, y nunca pide tu
contraseña.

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
import sys
import threading
import webbrowser
import time
from datetime import datetime, timedelta
from pathlib import Path

VERSION = "1.2"
CARPETA_CONVERTIDAS = "Convertidas JPG"
# Enlaces oficiales para preparar iCloud en Windows. El programa solo
# los abre; nunca pide la contraseña de Apple ni inicia sesión.
URL_ICLOUD_MICROSOFT_STORE = "ms-windows-store://pdp/?ProductId=9PKTQ5699M62"
URL_ICLOUD_WINDOWS = "https://support.apple.com/es-es/103232"
TEXTO_PREPARACION_ICLOUD = (
    "Antes de empezar, prepara iCloud en este ordenador:\n\n"
    "1. Descarga e instala «iCloud» desde Microsoft Store, "
    "si no lo tienes.\n"
    "2. Abre iCloud e inicia sesión con la misma cuenta de "
    "Apple del iPhone.\n"
    "3. Activa «Fotos de iCloud».\n"
    "4. Espera a que descargue las fotos y vídeos. Si hace "
    "falta, en el Explorador selecciónalos, clic derecho y "
    "«Mantener siempre en este dispositivo».\n"
    "5. Conecta el disco externo donde guardarás la copia.\n\n"
    "Solo pulsa «Ya lo he hecho, aceptar y entrar» cuando "
    "lo hayas hecho. Si ya tienes tus fotos en una carpeta, "
    "pulsa «Entrar igualmente» y elígela a mano como origen. "
    "Esta pantalla solo guía: nunca te bloquea. Este programa "
    "nunca te pedirá tu contraseña de Apple."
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


def mostrar_preparacion_al_abrir():
    """True si toca enseñar la primera pantalla de preparación."""
    return not bool(cargar_config().get("no_mostrar_preparacion"))


def guardar_no_mostrar_preparacion(no_mostrar):
    return guardar_config(
        {"no_mostrar_preparacion": bool(no_mostrar)})


def texto_preparacion(carpeta_icloud=""):
    """Texto de la primera pantalla, con buena señal si ya hay carpeta."""
    if carpeta_icloud:
        return (TEXTO_PREPARACION_ICLOUD + "\n\n"
                "Buena señal: ya he encontrado tu carpeta de iCloud:\n"
                f"{carpeta_icloud}\n"
                "Aun así, confirma que has iniciado sesión y que "
                "«Fotos de iCloud» está activado antes de aceptar.")
    return (TEXTO_PREPARACION_ICLOUD + "\n\n"
            "Todavía no he encontrado la carpeta habitual de iCloud. "
            "Puede ser normal si aún no lo has instalado o no ha "
            "terminado de descargar.")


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

# Pillow y pillow-heif hacen falta para leer fechas EXIF y convertir.
# Si faltan, el programa lo dice claro y no se queda pillado: el
# Iniciar.bat los instala solo la primera vez.
try:
    from PIL import Image, ImageOps
    from pillow_heif import register_heif_opener
    register_heif_opener()
    PIL_OK = True
    PIL_ERROR = ""
except Exception as e:  # pragma: no cover - depende del equipo
    Image = ImageOps = None
    PIL_OK = False
    PIL_ERROR = f"{type(e).__name__}: {e}"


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
    if PIL_OK and ext(p) in CONVERT | COPY_PHOTO:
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
        if self.date:
            return Path(str(self.date.year),
                        f"{self.date.year}-{self.date.month:02}")
        return Path("Sin fecha")

    def out_name(self, convertir):
        if convertir and self.kind == "convertir":
            return self.path.stem + ".jpg"
        return self.path.name


def scan(origin, exclude=()):
    """Lista de fotos/vídeos del origen, con sus subcarpetas.

    No entra en las carpetas de `exclude` (el destino si está dentro
    del origen, y la carpeta «Convertidas JPG» en el paso 2), para no
    reprocesar lo ya organizado. Los enlaces no se siguen: se listan
    como excluidos. Devuelve (items, excluidos, ignorados).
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
            else:
                ignored += 1
    cache = {}
    for it in items:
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
        "Si sigues así, Windows/iCloud intentará descargarlos al "
        "copiarlos: puede tardar mucho y alguno puede fallar. Los "
        "que fallen se saltarán y quedarán en la lista final; el "
        "resto seguirá.",
        "",
        "Lo fácil y seguro: abre la carpeta de iCloud, selecciona "
        "las fotos y vídeos, clic derecho y «Mantener siempre en "
        "este dispositivo» o «Descargar ahora». Espera a que "
        "termine y vuelve a pulsar el Paso 1.",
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
    if not PIL_OK:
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


def procesar(items, dest_root, convertir, progress=None):
    """Copia (paso 1) o convierte+copia (paso 2) los items a dest_root
    ordenados por año/mes. Nunca sobrescribe y nunca borra originales.
    Si el archivo ya estaba de una vez anterior, lo salta y lo cuenta.
    Lo que falla se salta y se lista; el resto sigue."""
    dest_root = Path(dest_root)
    used = set()
    done = {"convertidas": 0, "copiadas": 0, "vídeos": 0,
            "sin fecha": 0, "ya estaban": 0}
    errors = []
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
            # Ya estaba de una ejecución anterior, con su nombre o con
            # el sufijo « (2)», « (3)»... de un nombre repetido.
            stem, suffix = Path(name).stem, Path(name).suffix
            n = 1
            ya_estaba = False
            while n < 10000:
                cand_name = name if n == 1 else f"{stem} ({n}){suffix}"
                cand = folder / cand_name
                key = (str(folder).lower(), cand_name.lower())
                if not cand.exists() and key not in used:
                    break
                if cand.exists() and key not in used and (
                        es_conversion
                        # Sin descargar: no leerlo para comparar y
                        # forzar la descarga; mismo nombre y tamaño
                        # cuenta como ya estaba.
                        or (getattr(it, "sin_descargar", False)
                            and cand.stat().st_size
                            == it.path.stat().st_size)
                        or same_content(it.path, cand)):
                    used.add(key)
                    ya_estaba = True
                    break
                n += 1
            if ya_estaba:
                done["ya estaban"] += 1
                if not it.date:
                    done["sin fecha"] += 1
                continue
            out = unique_path(folder, name, used)
            tmp = out.with_name(out.name + ".tmp")
            if es_conversion:
                convert_heic(it.path, tmp, it.date)
            else:
                shutil.copyfile(it.path, tmp)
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
    if not Path(origen).is_dir():
        return (f"La carpeta de origen no existe:\n{origen}\n\n"
                "Elige otra carpeta con el botón 1.")
    if not destino:
        return ("Falta la carpeta de destino.\n\n"
                "Pulsa «2. Elegir carpeta de destino» y elige, por "
                "ejemplo, una carpeta en un disco externo.")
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
    if mostrar_preparacion_al_abrir():
        root.withdraw()
    origen_var, destino_var = tk.StringVar(), tk.StringVar()
    state = {"errors": [], "running": False}
    # Facilidades seguras: recordar las últimas carpetas y proponer
    # la carpeta habitual de iCloud si existe. Solo rutas, nada de
    # contraseñas. Si algo falla, se eligen a mano como siempre.
    ultimo_origen, ultimo_destino = cargar_ultimas_carpetas()
    carpeta_propuesta = ""
    if ultimo_origen:
        origen_var.set(ultimo_origen)
    else:
        carpeta_propuesta = proponer_carpeta_icloud()
        if carpeta_propuesta:
            origen_var.set(carpeta_propuesta)
    if ultimo_destino:
        destino_var.set(ultimo_destino)

    frm = ttk.Frame(root, padding=14)
    frm.pack(fill="both", expand=True)
    frm.columnconfigure(0, weight=1)

    ttk.Label(frm, text="Sacar fotos de iCloud, en dos pasos",
              font=("Segoe UI", 15, "bold")).grid(
        row=0, column=0, sticky="w", pady=(0, 6))
    ttk.Label(frm, wraplength=660, text=(
        "1. Elige la carpeta de iCloud donde están las fotos y vídeos.\n"
        "2. Elige la carpeta de destino, por ejemplo en un disco externo.\n"
        "3. Pulsa «Paso 1» y espera a que termine: copia las fotos y "
        "los vídeos ordenados por fecha, sin convertir nada y sin "
        "tocar los originales.\n"
        "4. Pulsa «Paso 2»: crea la carpeta «Convertidas JPG» con todo "
        "ordenado y solo las HEIC convertidas a JPG. Los vídeos se "
        "copian tal cual, sin convertir.\n"
        "Este programa nunca borra fotos ni vídeos de iCloud ni de la "
        "carpeta de origen. Antes del Paso 1 te avisará si detecta "
        "fotos o vídeos sin descargar. Si necesitas repasar la "
        "preparación de iCloud, pulsa «Preparación iCloud» abajo."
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
    open_origen_btn = ttk.Button(btns, text="Abrir carpeta de iCloud")
    open_origen_btn.pack(side="left")
    open_btn = ttk.Button(btns, text="Abrir carpeta de destino",
                          state="disabled")
    open_btn.pack(side="left", padx=6)
    copy_btn = ttk.Button(btns, text="Copiar lista de errores",
                          state="disabled")
    copy_btn.pack(side="left")
    prep_btn = ttk.Button(btns, text="Preparación iCloud")
    prep_btn.pack(side="left", padx=6)

    def say(txt):
        log.insert("end", txt + "\n")
        log.see("end")

    if carpeta_propuesta:
        say("He encontrado tu carpeta habitual de iCloud y la he "
            f"puesto como origen:\n{carpeta_propuesta}\n"
            "Si no es esa, cámbiala con el botón 1.")
    elif ultimo_origen or ultimo_destino:
        say("He puesto las últimas carpetas que elegiste. "
            "Cámbialas con los botones 1 y 2 si quieres otras.")

    if not PIL_OK:
        say("Aviso: faltan Pillow/pillow-heif y así no se pueden "
            "convertir las HEIC ni leer todas las fechas.\n"
            "Cierra el programa y ábrelo con Iniciar.bat, que los "
            f"instala solo la primera vez.\nDetalle: {PIL_ERROR}")

    def abrir_carpeta(ruta, titulo):
        if ruta and Path(ruta).exists():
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
        propuesta = proponer_carpeta_icloud()
        if propuesta and propuesta != o:
            origen_var.set(propuesta)
            guardar_ultimas_carpetas(propuesta, destino_var.get().strip())
            say("He puesto tu carpeta habitual de iCloud como "
                f"origen:\n{propuesta}")
            if abrir_carpeta(propuesta, "Abrir carpeta de iCloud"):
                return
        messagebox.showinfo(
            "Abrir carpeta de iCloud",
            "Todavía no hay carpeta de iCloud que abrir.\n\n"
            "Elígela con el botón 1. La ruta habitual es "
            "Imágenes\\iCloud Photos\\Downloads.")

    open_origen_btn.configure(command=abrir_origen)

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

    def mostrar_preparacion(inicial=False):
        """Primera pantalla de preparación. True si acepta entrar.

        No pide contraseña ni comprueba credenciales: solo recuerda
        los pasos y espera a que la persona confirme que ya están.
        Salir/Ahora no no toca nada.
        """
        resultado = {"entrar": False}
        dlg = tk.Toplevel(root)
        dlg.title("Preparación de iCloud")
        dlg.transient(root)
        dlg.grab_set()
        carpeta = origen_var.get().strip()
        if not carpeta or not Path(carpeta).is_dir():
            carpeta = proponer_carpeta_icloud()
        ttk.Label(dlg, text="Primero, prepara iCloud",
                  font=("Segoe UI", 15, "bold")).pack(
                      padx=16, pady=(14, 6), anchor="w")
        ttk.Label(dlg, text=texto_preparacion(carpeta),
                  wraplength=600, justify="left").pack(
                      padx=16, pady=(0, 10), anchor="w")
        no_mostrar_var = tk.BooleanVar(
            value=not mostrar_preparacion_al_abrir())
        ttk.Checkbutton(
            dlg, variable=no_mostrar_var,
            text="Ya lo tengo hecho, no volver a mostrar esta pantalla"
        ).pack(padx=16, pady=(0, 10), anchor="w")
        fila1 = ttk.Frame(dlg)
        fila1.pack(padx=16, pady=(0, 8), anchor="w")
        ttk.Button(fila1, text="Abrir Microsoft Store",
                   command=abrir_microsoft_store).pack(
                       side="left", ipadx=8, ipady=6)
        ttk.Button(fila1, text="Abrir carpeta de iCloud",
                   command=abrir_origen).pack(
                       side="left", padx=8, ipadx=8, ipady=6)
        fila2 = ttk.Frame(dlg)
        fila2.pack(padx=16, pady=(0, 14), anchor="w")

        def aceptar():
            guardar_no_mostrar_preparacion(no_mostrar_var.get())
            resultado["entrar"] = True
            dlg.destroy()

        def salir():
            resultado["entrar"] = False
            dlg.destroy()

        ttk.Button(fila2, text="Ya lo he hecho, aceptar y entrar",
                   command=aceptar).pack(side="left", ipadx=10, ipady=8)
        ttk.Button(fila2, text="Entrar igualmente",
                   command=aceptar).pack(
                       side="left", padx=8, ipadx=8, ipady=6)
        ttk.Button(fila2, text="Salir ahora" if inicial else "Ahora no",
                   command=salir).pack(
                       side="left", padx=8, ipadx=8, ipady=6)
        dlg.protocol("WM_DELETE_WINDOW", salir)
        dlg.wait_window()
        return resultado["entrar"]

    prep_btn.configure(command=lambda: mostrar_preparacion(False))

    def abrir_destino():
        d = destino_var.get().strip()
        if d and Path(d).exists():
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
        if state["running"]:
            return
        origen = origen_var.get().strip()
        destino = destino_var.get().strip()
        aviso = validar(origen, destino)
        if aviso:
            messagebox.showwarning("Antes de empezar", aviso)
            return
        guardar_ultimas_carpetas(origen, destino)
        if paso == 2 and not Path(destino).is_dir():
            messagebox.showwarning(
                "Primero el Paso 1",
                "La carpeta de destino todavía no existe.\n\n"
                "Haz primero el Paso 1 para guardar las fotos ordenadas "
                "y después el Paso 2.")
            return
        set_running(True)
        bar.configure(value=0)
        status.configure(text="Revisando las fotos…")

        def revisar():
            try:
                if paso == 1:
                    items, excluded, _ = scan(origen, exclude=[destino])
                    dest_root = Path(destino)
                else:
                    convertidas = Path(destino) / CARPETA_CONVERTIDAS
                    items, excluded, _ = scan(destino, exclude=[convertidas])
                    dest_root = convertidas
            except Exception as e:
                root.after(0, lambda e=e: terminar_con_aviso(
                    "No se pudo revisar",
                    f"Algo falló al revisar las carpetas:\n{e}\n\n"
                    "No se ha tocado nada. Revisa que las carpetas "
                    "existen y vuelve a intentarlo."))
                return
            if not items:
                if paso == 1:
                    txt = ("No hay fotos ni vídeos en la carpeta de "
                           "iCloud elegida.\n\nElige otra carpeta con "
                           "el botón 1 y vuelve a intentarlo.")
                else:
                    txt = ("No hay fotos ordenadas en el destino.\n\n"
                           "Haz primero el Paso 1 y después el Paso 2.")
                root.after(0, lambda txt=txt: terminar_con_aviso(
                    "Nada que hacer", txt))
                return
            # Espacio: avisar antes, con salida, nunca a mitad.
            necesario = total_size(items)
            libre = free_space(dest_root)
            if libre is not None and libre < necesario:
                root.after(0, lambda: terminar_con_aviso(
                    "No cabe en ese disco",
                    f"Hacen falta unos {size_text(necesario)} y en ese "
                    f"disco quedan {size_text(libre)} libres.\n\n"
                    "No se ha tocado nada. Libera espacio o elige otra "
                    "carpeta de destino con el botón 2."))
                return
            txt = resumen_previo(paso, items, excluded, dest_root)
            if paso == 1 and aviso_destino_dentro(origen, destino):
                txt += ("\n\nOjo: el destino está dentro de la carpeta "
                        "de iCloud. Vale, pero si puedes, mejor en un "
                        "disco externo.")
            root.after(0, lambda: confirmar(paso, items, excluded,
                                            dest_root, txt))

        def terminar_con_aviso(titulo, txt):
            set_running(False)
            status.configure(text="")
            messagebox.showwarning(titulo, txt)

        def preguntar_sin_descargar(aviso):
            """Diálogo con salida en un clic. Devuelve 'abrir',
            'seguir' o 'cancelar'. Cancelar no toca nada."""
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
                fila_btns, text="Abrir carpeta de iCloud",
                command=lambda: elegir("abrir")).pack(
                    side="left", ipadx=8, ipady=6)
            ttk.Button(
                fila_btns, text="Seguir igualmente",
                command=lambda: elegir("seguir")).pack(
                    side="left", padx=8, ipadx=8, ipady=6)
            ttk.Button(
                fila_btns, text="Cancelar",
                command=lambda: elegir("cancelar")).pack(
                    side="left", ipadx=8, ipady=6)
            dlg.protocol("WM_DELETE_WINDOW", lambda: elegir("cancelar"))
            dlg.wait_window()
            return resultado["opcion"]

        def confirmar(paso, items, excluded, dest_root, txt):
            if paso == 1:
                aviso = aviso_sin_descargar(items)
                if aviso:
                    opcion = preguntar_sin_descargar(aviso)
                    if opcion == "abrir":
                        set_running(False)
                        abrir_origen()
                        status.configure(text=(
                            "Marca «Mantener siempre en este "
                            "dispositivo», espera a que descargue y "
                            "vuelve a pulsar el Paso 1."))
                        say("No se ha copiado nada todavía. En la "
                            "carpeta de iCloud, selecciona las fotos "
                            "y vídeos, clic derecho y «Mantener "
                            "siempre en este dispositivo» o "
                            "«Descargar ahora». Cuando termine, "
                            "vuelve a pulsar el Paso 1.")
                        return
                    if opcion != "seguir":
                        set_running(False)
                        status.configure(
                            text="Cancelado. No se ha tocado nada.")
                        return
            if not messagebox.askokcancel("Esto es lo que va a pasar", txt):
                set_running(False)
                status.configure(text="Cancelado. No se ha tocado nada.")
                return
            say(txt)
            say("")
            threading.Thread(
                target=trabajar, args=(paso, items, excluded, dest_root),
                daemon=True).start()

        def trabajar(paso, items, excluded, dest_root):
            def prog(i, total, name):
                root.after(0, lambda i=i, total=total, name=name: (
                    bar.configure(value=100 * i / total if total else 100),
                    status.configure(text=f"{i} de {total}: {name}")))
            try:
                done, errors = procesar(items, dest_root,
                                        convertir=(paso == 2),
                                        progress=prog)
            except Exception as e:
                # Ni un fallo gordo deja callejón: se cuenta y se sigue
                # pudiendo corregir y reintentar.
                root.after(0, lambda e=e: terminar_con_aviso(
                    "Algo falló",
                    f"El paso {paso} se paró por un error:\n{e}\n\n"
                    "Lo ya copiado se queda como está y los originales "
                    "no se han tocado. Puedes volver a pulsar el mismo "
                    "paso: lo que ya esté hecho se salta."))
                return
            state["errors"] = errors + excluded

            def finish():
                set_running(False)
                bar.configure(value=100)
                open_btn.configure(state="normal")
                copy_btn.configure(
                    state="normal" if state["errors"] else "disabled")
                status.configure(text=f"Paso {paso} terminado.")
                say(resumen_final(paso, done, errors, excluded))
                say("")
            root.after(0, finish)

        threading.Thread(target=revisar, daemon=True).start()

    paso1_btn.configure(command=lambda: ejecutar(1))
    paso2_btn.configure(command=lambda: ejecutar(2))
    if mostrar_preparacion_al_abrir():
        if mostrar_preparacion(inicial=True):
            root.deiconify()
        else:
            root.destroy()
            return
    root.mainloop()


def cli(argv):
    """Uso sin ventana, para pruebas:
    SacarFotos.py --paso1 ORIGEN DESTINO
    SacarFotos.py --paso2 DESTINO
    """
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


if __name__ == "__main__":
    raise SystemExit(cli(sys.argv[1:]))

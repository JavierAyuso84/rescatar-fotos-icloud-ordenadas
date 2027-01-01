"""Sacar fotos de iCloud 1.4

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
forzar una descarga masiva. Como opción, nunca obligatoria, el botón
«Descargarlas por mí» marca él mismo «Mantener siempre en este
dispositivo» en la carpeta y en todo lo que hay dentro y espera a
que iCloud descargue, con salidas para seguir con las ya descargadas
o cancelar la espera sin tocar nada si se atasca o no funciona.
También se puede abrir la carpeta para marcarlo a mano o seguir
igualmente.

Al abrir muestra un asistente corto en dos ventanas: primero si ya
has descargado iCloud, iniciado sesión y activado «Fotos de
iCloud»; después tu carpeta de iCloud, ya propuesta si se detecta,
con la opción «Descárgalas por mí». Luego va a la ventana principal
con la carpeta de destino y los botones Paso 1 y Paso 2. Se puede
marcar «No volver a mostrar el asistente» y repetirlo con el botón
«Asistente». No puede instalar iCloud, iniciar sesión con la cuenta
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
import traceback
import webbrowser
import time
from datetime import datetime, timedelta
from pathlib import Path

VERSION = "1.4"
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
    "Si alguna foto aún no está descargada, pulsa «Descárgalas "
    "por mí» y el programa la baja por ti. Es opcional: si se "
    "atasca, sigue con las ya descargadas."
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


# --- «Descargarlas por mí» (opcional, v1.3) -------------------------
# Lógica comprobada primero en módulo aparte con atributos simulados
# y después incorporada aquí. Marcar «Mantener siempre en este
# dispositivo» es poner el estado anclado (pinned) del marcador de
# nube; iCloud para Windows es quien descarga después. Nunca se
# abre el contenido de un marcador para marcarlo, nunca se borra
# nada y, si el marcado falla o la descarga se atasca, el resto del
# programa sigue igual: es una opción, no un requisito.
CF_PIN_STATE_PINNED = 1
CF_SET_PIN_FLAG_NONE = 0
CF_SET_PIN_FLAG_RECURSE = 1


def atributos_mantener(attrs):
    """Atributos con «Mantener siempre» puesto y «Liberar» quitado.

    Función pura para pruebas: conserva el resto de atributos.
    """
    return (int(attrs) | FILE_ATTRIBUTE_PINNED) & ~FILE_ATTRIBUTE_UNPINNED


def _marcar_con_cfapi(path, recursivo):
    """CfSetPinState de Windows (cldapi.dll). (True, '') o (False, motivo).

    Es la vía oficial: cualquier aplicación puede fijar el estado
    anclado de un marcador, igual que el clic derecho del
    Explorador. El archivo se abre solo con acceso a atributos y
    como punto de reanálisis, sin leer su contenido, para no forzar
    la descarga al abrirlo.
    """
    import ctypes
    from ctypes import wintypes
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    cldapi = ctypes.WinDLL("cldapi", use_last_error=True)
    FILE_READ_ATTRIBUTES = 0x0080
    FILE_WRITE_ATTRIBUTES = 0x0100
    FILE_SHARE_ALL = 0x0001 | 0x0002 | 0x0004
    OPEN_EXISTING = 3
    FILE_FLAG_BACKUP_SEMANTICS = 0x02000000
    FILE_FLAG_OPEN_REPARSE_POINT = 0x00200000
    kernel32.CreateFileW.argtypes = [
        wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD,
        ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD,
        wintypes.HANDLE]
    kernel32.CreateFileW.restype = wintypes.HANDLE
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel32.CloseHandle.restype = wintypes.BOOL
    cldapi.CfSetPinState.argtypes = [
        wintypes.HANDLE, ctypes.c_int, ctypes.c_int, ctypes.c_void_p]
    cldapi.CfSetPinState.restype = ctypes.c_long  # HRESULT
    handle = kernel32.CreateFileW(
        str(path), FILE_READ_ATTRIBUTES | FILE_WRITE_ATTRIBUTES,
        FILE_SHARE_ALL, None, OPEN_EXISTING,
        FILE_FLAG_BACKUP_SEMANTICS | FILE_FLAG_OPEN_REPARSE_POINT, None)
    if not handle or handle == wintypes.HANDLE(-1).value:
        return False, f"CreateFileW error {ctypes.get_last_error()}"
    try:
        flags = (CF_SET_PIN_FLAG_RECURSE if recursivo
                 else CF_SET_PIN_FLAG_NONE)
        hr = cldapi.CfSetPinState(handle, CF_PIN_STATE_PINNED, flags, None)
        if hr < 0:
            return False, f"CfSetPinState HRESULT 0x{hr & 0xFFFFFFFF:08X}"
        return True, ""
    finally:
        kernel32.CloseHandle(handle)


def _marcar_con_atributos(path):
    """Respaldo: SetFileAttributesW poniendo PINNED y quitando UNPINNED.

    Solo se pasan atributos que Windows deja cambiar, para que un
    atributo de directorio o de marcador no haga fallar la llamada.
    """
    import ctypes
    from ctypes import wintypes
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.SetFileAttributesW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD]
    kernel32.SetFileAttributesW.restype = wintypes.BOOL
    attrs = windows_file_attributes(path)
    if attrs is None:
        attrs = 0
    cambiables = (0x0001 | 0x0002 | 0x0004 | 0x0020 | 0x2000
                  | FILE_ATTRIBUTE_PINNED | FILE_ATTRIBUTE_UNPINNED)
    nuevos = atributos_mantener(attrs) & cambiables
    if kernel32.SetFileAttributesW(str(path), nuevos):
        return True, ""
    return False, f"SetFileAttributesW error {ctypes.get_last_error()}"


def marcar_mantener_siempre(path, recursivo=False):
    """Marca «Mantener siempre en este dispositivo». (ok, motivo).

    Primero la vía oficial CfSetPinState y, si esa no vale en ese
    equipo, el atributo PINNED a pelo. Fuera de Windows devuelve
    (False, motivo) sin fallar: la opción simplemente no se usa.
    """
    if os.name != "nt":
        return False, "solo funciona en Windows"
    errores = []
    for intento in (lambda: _marcar_con_cfapi(path, recursivo),
                    lambda: _marcar_con_atributos(path)):
        try:
            ok, motivo = intento()
        except Exception as e:
            ok, motivo = False, f"{type(e).__name__}: {e}"
        if ok:
            return True, ""
        errores.append(motivo)
    return False, "; ".join(errores)


def listar_para_descargar(origen, exclude=()):
    """(carpetas, archivos) foto/vídeo del origen, sin abrir nada.

    Archivos: lista de (ruta, tamaño, sin_descargar). No sigue
    enlaces y no entra en las carpetas excluidas (el destino si está
    dentro del origen). Solo mira nombres, tamaños y atributos.
    """
    origen = Path(origen)
    excluidas = set()
    for e in exclude:
        try:
            excluidas.add(Path(e).resolve())
        except Exception:
            pass
    carpetas, archivos = [], []
    for root, dirs, files in os.walk(origen):
        root = Path(root)
        keep = []
        for d in dirs:
            p = root / d
            if p.is_symlink():
                continue
            try:
                if p.resolve() in excluidas:
                    continue
            except Exception:
                pass
            keep.append(d)
            carpetas.append(p)
        dirs[:] = keep
        for name in files:
            if name.lower() in IGNORE_NAMES or name.lower().endswith(".json"):
                continue
            p = root / name
            if p.is_symlink() or ext(p) not in CONVERT | COPY_PHOTO | VIDEO:
                continue
            try:
                size = p.stat().st_size
            except OSError:
                size = 0
            archivos.append((p, size, cloud_placeholder(p)))
    return carpetas, archivos


def descargar_por_mi(origen, exclude=(), progress=None, cancelado=None,
                     marcar=None, attrs_func=None, dormir=None,
                     intervalo=3, limite_bytes=None):
    """Marca «Mantener siempre» y espera a que iCloud descargue.

    Opcional y sin callejón: si no se puede marcar nada, vuelve
    enseguida; si se cancela la espera, vuelve con la lista de los
    que faltan; los errores se cuentan y se listan, el resto sigue.
    Con `limite_bytes` solo marca una parte que quepa (por orden de
    ruta), para cuando no cabe todo en el disco.

    Devuelve un diccionario con el resultado en cristiano. Las
    funciones de marcar/atributos/dormir se pueden inyectar en
    pruebas con atributos simulados.
    """
    marcar = marcar or marcar_mantener_siempre
    attrs_func = attrs_func or windows_file_attributes
    dormir = dormir or time.sleep
    origen = Path(origen)
    carpetas, archivos = listar_para_descargar(origen, exclude=exclude)
    pendientes = [(p, s) for p, s, sin in archivos if sin]
    resultado = {
        "total": len(archivos),
        "pendientes_antes": len(pendientes),
        "bytes_pendientes": sum(s for _, s in pendientes),
        "marcadas": 0, "errores": [], "faltan": [],
        "cancelado": False, "parcial": False, "estado": "",
    }
    if not pendientes:
        resultado["estado"] = "ya_descargadas"
        return resultado
    a_marcar = pendientes
    if limite_bytes is not None:
        a_marcar, acumulado = [], 0
        for p, s in sorted(pendientes, key=lambda x: str(x[0]).lower()):
            if a_marcar and acumulado + s > limite_bytes:
                continue
            a_marcar.append((p, s))
            acumulado += s
        resultado["parcial"] = len(a_marcar) < len(pendientes)
        resultado["bytes_a_descargar"] = acumulado
    # La carpeta raíz y las subcarpetas primero (recursivo en la raíz
    # si la vía oficial vale), y después cada archivo pendiente: así
    # vale tanto si iCloud obedece a la carpeta como si solo obedece
    # archivo a archivo. Lo ya descargado no se marca: no hace falta
    # y así no se cambia su estado sin necesidad. En modo parcial no
    # se marca la raíz recursiva, porque bajaría también lo que no
    # cabe; solo los archivos elegidos.
    if not resultado["parcial"]:
        for carpeta in [origen] + carpetas:
            ok, motivo = marcar(carpeta, recursivo=(carpeta == origen))
            if ok:
                resultado["marcadas"] += 1
            else:
                resultado["errores"].append((carpeta, motivo))
    for p, _s in a_marcar:
        ok, motivo = marcar(p, recursivo=False)
        if ok:
            resultado["marcadas"] += 1
        else:
            resultado["errores"].append((p, motivo))
    resultado["a_descargar"] = len(a_marcar)
    rutas = [p for p, _ in a_marcar]
    if resultado["marcadas"] == 0:
        resultado["faltan"] = rutas
        resultado["estado"] = "no_se_pudo_marcar"
        return resultado
    while True:
        faltan = [p for p in rutas
                  if cloud_placeholder(p, attrs=attrs_func(p))]
        if progress:
            try:
                progress(len(faltan), len(rutas))
            except Exception:
                pass
        resultado["faltan"] = faltan
        if not faltan:
            resultado["estado"] = ("descargadas_parcial"
                                   if resultado["parcial"]
                                   else "descargadas")
            return resultado
        if cancelado and cancelado():
            resultado["cancelado"] = True
            resultado["estado"] = "cancelado"
            return resultado
        dormir(intervalo)


def resumen_descarga(resultado):
    """Texto en cristiano del resultado de «Descargarlas por mí»."""
    estado = resultado.get("estado", "")
    faltan = resultado.get("faltan", [])
    errores = resultado.get("errores", [])
    if estado == "ya_descargadas":
        lines = ["Ya están todas descargadas en este ordenador. "
                 "Puedes pulsar el Paso 1 cuando quieras."]
    elif estado == "descargadas":
        lines = ["Descarga terminada: ya están todas en este "
                 "ordenador. Puedes pulsar el Paso 1 cuando quieras."]
    elif estado == "descargadas_parcial":
        quedan = (resultado["pendientes_antes"]
                  - resultado.get("a_descargar", 0))
        lines = ["La parte que cabía ya está descargada. Quedan "
                 f"{quedan} por bajar; cuando copies esta parte "
                 "con el Paso 1 y liberes espacio, vuelve a pulsar "
                 "«Descargarlas por mí» para seguir con el resto."]
    elif estado == "no_se_pudo_marcar":
        lines = ["No se ha podido marcar «Mantener siempre en este "
                 "dispositivo» desde el programa en este ordenador. "
                 "No pasa nada: no se ha tocado nada y puedes seguir "
                 "con las ya descargadas, marcarlo a mano en el "
                 "Explorador o seguir igualmente con el Paso 1."]
    elif estado == "cancelado":
        lines = [f"Espera cancelada sin tocar nada. Todavía faltan "
                 f"{len(faltan)} por descargar; iCloud puede seguir "
                 "bajándolas por su cuenta. Puedes seguir con las ya "
                 "descargadas o volver a pulsar «Descargarlas por "
                 "mí» otro rato."]
    else:
        lines = [f"Quedan {len(faltan)} por descargar."]
    if errores:
        lines.append(f"No se pudieron marcar {len(errores)} "
                     "(se saltaron y el resto siguió):")
        for p, e in errores[:20]:
            lines.append(f"  No se pudo marcar: {p} — {e}")
        if len(errores) > 20:
            lines.append(f"  … y {len(errores) - 20} más")
    if faltan and estado in ("cancelado", "no_se_pudo_marcar"):
        lines.append("Faltan por descargar, por si quieres "
                     "reintentarlo:")
        for p in faltan[:20]:
            lines.append(f"  Falta: {p}")
        if len(faltan) > 20:
            lines.append(f"  … y {len(faltan) - 20} más")
    lines.append("No se ha borrado ninguna foto ni ningún vídeo de "
                 "iCloud ni del origen.")
    return "\n".join(lines)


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
# «Descargarlas por mí», nada frágil de Windows se carga al arrancar.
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
        "Lo fácil: pulsa «Descargarlas por mí» y el programa marca "
        "«Mantener siempre en este dispositivo» por ti y espera a "
        "que iCloud descargue. Es opcional: si se atasca o no "
        "funciona, puedes seguir con las ya descargadas. También "
        "puedes hacerlo a mano abriendo la carpeta de iCloud, "
        "seleccionando las fotos y vídeos, clic derecho y "
        "«Mantener siempre en este dispositivo» o «Descargar ahora».",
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
    # La ventana principal se ve desde el primer momento. Antes se
    # ocultaba (withdraw) mientras salía la preparación como ventana
    # hija suya: en Windows una ventana hija de una oculta puede
    # quedar invisible y parecer que el programa «no hace nada».
    origen_var, destino_var = tk.StringVar(), tk.StringVar()
    state = {"errors": [], "running": False, "descargando": False,
             "cancelar_descarga": None, "seguir_tras_descarga": False,
             "parar_descarga": None}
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
        "Elige la carpeta de destino y pulsa «Paso 1». Después, "
        "«Paso 2» crea «Convertidas JPG».\n"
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
    descargar_btn = ttk.Button(
        botones, text="Descargarlas por mí (opcional)")
    descargar_btn.pack(side="left", ipadx=10, ipady=8)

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
    seguir_descarga_btn = ttk.Button(
        btns, text="Seguir con las que ya están", state="disabled")
    seguir_descarga_btn.pack(side="left", padx=6)
    cancelar_espera_btn = ttk.Button(
        btns, text="Cancelar espera", state="disabled")
    cancelar_espera_btn.pack(side="left")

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
        propuesta si la búsqueda en segundo plano la ha encontrado,
        con «Descárgalas por mí» opcional. Salir siempre, sin tocar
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

        # --- Ventana 2: carpeta de iCloud y descarga opcional ---
        dlg2 = ventana("Asistente: tu carpeta de iCloud")
        ttk.Label(dlg2, text="Tu carpeta de iCloud",
                  font=("Segoe UI", 13, "bold")).pack(
                      padx=16, pady=(14, 8), anchor="w")
        ttk.Label(dlg2, text=TEXTO_ASISTENTE_2, wraplength=520,
                  justify="left").pack(padx=16, pady=(0, 10),
                                        anchor="w")
        # La carpeta propuesta o recordada ya viene en origen_var
        # (buscada en segundo plano, sin atascar el arranque). Solo
        # hay que elegir a mano si no viene o se quiere otra.
        ttk.Entry(dlg2, textvariable=origen_var, width=72).pack(
            padx=16, fill="x", pady=(0, 6))
        progreso = ttk.Label(dlg2, text="", wraplength=520,
                             justify="left")
        progreso.pack(padx=16, pady=(0, 6), anchor="w")
        no_mostrar_var = tk.BooleanVar(
            value=not mostrar_asistente_al_abrir())
        ttk.Checkbutton(
            dlg2, variable=no_mostrar_var,
            text="No volver a mostrar el asistente"
        ).pack(padx=16, pady=(0, 10), anchor="w")
        fila_elegir = ttk.Frame(dlg2)
        fila_elegir.pack(padx=16, pady=(0, 8), anchor="w")
        fila = ttk.Frame(dlg2)
        fila.pack(padx=16, pady=(0, 8), anchor="w")
        fila_espera = ttk.Frame(dlg2)
        fila_espera.pack(padx=16, pady=(0, 14), anchor="w")
        salir_pendiente = {"si": False}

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

        def carpeta_valida():
            origen = origen_var.get().strip()
            if origen:
                return True
            messagebox.showwarning(
                "Falta la carpeta",
                "Elige primero tu carpeta de iCloud con el botón "
                "«Elegir carpeta». La habitual es "
                "Imágenes\\iCloud Photos\\Downloads.")
            return False

        def continuar_2():
            if state["descargando"]:
                return
            if carpeta_valida():
                cerrar(True)

        def salir_2():
            if state["descargando"]:
                # Salir siempre: se cancela la espera y, al parar,
                # se sale del programa sin tocar nada.
                salir_pendiente["si"] = True
                progreso.configure(
                    text="Cancelando la espera para salir…")
                parar = state.get("parar_descarga")
                if parar:
                    parar(False)
                return
            cerrar(False)

        def al_progresar(quedan, total):
            if quedan is None:
                progreso.configure(text="Parando la espera…")
            else:
                progreso.configure(text=(
                    f"Descargando tus fotos, quedan {quedan} de "
                    f"{total}, no cierres iCloud."))

        def al_terminar_descarga(res, seguir):
            seguir_btn.configure(state="disabled")
            cancelar_btn.configure(state="disabled")
            descargar_2_btn.configure(state="normal")
            continuar_btn.configure(state="normal")
            elegir_btn.configure(state="normal")
            if salir_pendiente["si"]:
                cerrar(False)
            elif seguir or res.get("estado") in (
                    "descargadas", "ya_descargadas"):
                # Ya descargadas, o ha pedido seguir con las que
                # están: a la ventana principal.
                cerrar(True)
            else:
                # Atascada, cancelada o parcial: se queda aquí con
                # el resumen y puede continuar o reintentar.
                progreso.configure(text=resumen_descarga(res))

        def descargar_2():
            if not carpeta_valida():
                return
            progreso.configure(
                text="Mirando qué falta por descargar…")
            if iniciar_descarga(al_terminar=al_terminar_descarga,
                                al_progresar=al_progresar):
                seguir_btn.configure(state="normal")
                cancelar_btn.configure(state="normal")
                descargar_2_btn.configure(state="disabled")
                continuar_btn.configure(state="disabled")
                elegir_btn.configure(state="disabled")
            else:
                progreso.configure(text="")

        def parar_desde_asistente(seguir):
            parar = state.get("parar_descarga")
            if parar:
                parar(seguir)

        elegir_btn = ttk.Button(fila_elegir, text="Elegir carpeta",
                                command=elegir_carpeta)
        elegir_btn.pack(side="left", ipadx=8, ipady=6)
        continuar_btn = ttk.Button(
            fila, text="Ya lo he hecho, continuar",
            command=continuar_2)
        continuar_btn.pack(side="left", ipadx=10, ipady=8)
        descargar_2_btn = ttk.Button(
            fila, text="Descárgalas por mí", command=descargar_2)
        descargar_2_btn.pack(side="left", padx=8, ipadx=8, ipady=6)
        ttk.Button(fila, text="Salir del programa",
                   command=salir_2).pack(side="left", ipadx=8, ipady=6)
        seguir_btn = ttk.Button(
            fila_espera, text="Seguir con las que ya están",
            state="disabled",
            command=lambda: parar_desde_asistente(True))
        seguir_btn.pack(side="left", ipadx=8, ipady=6)
        cancelar_btn = ttk.Button(
            fila_espera, text="Cancelar espera", state="disabled",
            command=lambda: parar_desde_asistente(False))
        cancelar_btn.pack(side="left", padx=8, ipadx=8, ipady=6)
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
        descargar_btn.configure(state=estado)

    def preguntar_espacio_descarga(necesario, libre, pendientes):
        """Si no cabe todo: parte que quepa, seguir o cancelar."""
        resultado = {"opcion": "cancelar"}
        dlg = tk.Toplevel(root)
        dlg.title("No cabe todo en este disco")
        dlg.transient(root)
        dlg.grab_set()
        ttk.Label(dlg, wraplength=560, justify="left", text=(
            f"Quedan {pendientes} fotos o vídeos por descargar "
            f"({size_text(necesario)}) y en este disco solo quedan "
            f"{size_text(libre)} libres. Si se descarga todo, el "
            "disco se llenaría.\n\n"
            "Puedes descargar solo una parte que quepa, copiarla con "
            "el Paso 1, liberar espacio y repetir; seguir con las "
            "que ya están descargadas; o cancelar sin tocar nada."
        )).pack(padx=16, pady=14, anchor="w")
        fila_btns = ttk.Frame(dlg)
        fila_btns.pack(padx=16, pady=(0, 14), anchor="w")

        def elegir(opcion):
            resultado["opcion"] = opcion
            dlg.destroy()

        ttk.Button(fila_btns, text="Descargar una parte que quepa",
                   command=lambda: elegir("parte")).pack(
                       side="left", ipadx=8, ipady=6)
        ttk.Button(fila_btns, text="Seguir con las que ya están",
                   command=lambda: elegir("seguir")).pack(
                       side="left", padx=8, ipadx=8, ipady=6)
        ttk.Button(fila_btns, text="Cancelar",
                   command=lambda: elegir("cancelar")).pack(
                       side="left", ipadx=8, ipady=6)
        dlg.protocol("WM_DELETE_WINDOW", lambda: elegir("cancelar"))
        dlg.wait_window()
        return resultado["opcion"]

    def iniciar_descarga(despues_paso1=False, al_terminar=None,
                         al_progresar=None):
        """«Descargarlas por mí»: opcional, con salidas siempre.

        Marca «Mantener siempre en este dispositivo» y espera
        mirando cuántas quedan. «Seguir con las que ya están» y
        «Cancelar espera» están activos durante toda la espera; si
        se atasca o no funciona, el Paso 1 sigue pudiendo hacerse.
        Desde el asistente, `al_terminar(resultado, seguir)` decide
        si se va a la ventana principal o se queda en el asistente,
        y `al_progresar(quedan, total)` enseña el progreso allí.
        Devuelve True si la descarga ha arrancado.
        """
        if state["running"] or state["descargando"]:
            return False
        origen = origen_var.get().strip()
        destino = destino_var.get().strip()
        if not origen or not Path(origen).is_dir():
            messagebox.showwarning(
                "Antes de empezar",
                "Falta la carpeta de iCloud.\n\n"
                "Pulsa «1. Elegir carpeta de iCloud» y elige la "
                "carpeta donde están las fotos. Después, si quieres, "
                "pulsa «Descargarlas por mí».")
            return False
        guardar_ultimas_carpetas(origen, destino)
        set_running(True)
        state["descargando"] = True
        state["seguir_tras_descarga"] = False
        cancelar = threading.Event()
        state["cancelar_descarga"] = cancelar
        bar.configure(value=0)
        status.configure(text="Mirando qué falta por descargar…")

        def parar(seguir):
            state["seguir_tras_descarga"] = seguir
            if al_progresar:
                try:
                    al_progresar(None, None)
                except Exception:
                    pass
            cancelar.set()
            status.configure(text=(
                "Vale, paro la espera y sigo con las que ya están…"
                if seguir else "Cancelando la espera…"))

        state["parar_descarga"] = parar
        seguir_descarga_btn.configure(
            state="normal", command=lambda: parar(True))
        cancelar_espera_btn.configure(
            state="normal", command=lambda: parar(False))

        def terminar(resultado):
            state["descargando"] = False
            state["cancelar_descarga"] = None
            state["parar_descarga"] = None
            seguir_descarga_btn.configure(state="disabled")
            cancelar_espera_btn.configure(state="disabled")
            set_running(False)
            bar.configure(value=100 if not resultado.get("faltan") else 0)
            faltan = [(p, "todavía sin descargar")
                      for p in resultado.get("faltan", [])]
            state["errors"] = resultado.get("errores", []) + faltan
            copy_btn.configure(
                state="normal" if state["errors"] else "disabled")
            say(resumen_descarga(resultado))
            say("")
            status.configure(text="Descarga terminada." if not faltan
                             else "Quedan fotos por descargar.")
            if al_terminar is not None:
                al_terminar(resultado,
                            bool(state["seguir_tras_descarga"]))
            elif state["seguir_tras_descarga"] or (
                    despues_paso1 and resultado.get("estado") in (
                        "descargadas", "descargadas_parcial",
                        "ya_descargadas")):
                # Venía del aviso del Paso 1 y la descarga acabó, o
                # ha pedido seguir con las que ya están: se vuelve a
                # revisar y copiar. Cancelar la espera no sigue solo.
                ejecutar(1)

        def trabajar():
            try:
                _carpetas, archivos = listar_para_descargar(
                    origen, exclude=[destino] if destino else [])
                pendientes = [(p, s) for p, s, sin in archivos if sin]
                if not pendientes:
                    root.after(0, lambda: terminar({
                        "estado": "ya_descargadas", "faltan": [],
                        "errores": [], "pendientes_antes": 0}))
                    return
                necesario = sum(s for _p, s in pendientes)
                libre = free_space(origen)
                limite = None
                if libre is not None and libre < necesario:
                    opcion_caja = {}

                    def preguntar():
                        opcion_caja["opcion"] = (
                            preguntar_espacio_descarga(
                                necesario, libre, len(pendientes)))
                    # Preguntar en el hilo de la ventana y esperar.
                    hecho = threading.Event()
                    root.after(0, lambda: (preguntar(), hecho.set()))
                    hecho.wait()
                    opcion = opcion_caja.get("opcion", "cancelar")
                    if opcion == "seguir":
                        # Salida pedida: seguir con las ya descargadas.
                        state["seguir_tras_descarga"] = True
                        root.after(0, lambda: terminar({
                            "estado": "cancelado",
                            "faltan": [p for p, _s in pendientes],
                            "errores": [],
                            "pendientes_antes": len(pendientes)}))
                        return
                    if opcion != "parte":
                        root.after(0, lambda: terminar({
                            "estado": "cancelado",
                            "faltan": [p for p, _s in pendientes],
                            "errores": [],
                            "pendientes_antes": len(pendientes)}))
                        return
                    # Dejar un margen para que el disco no quede a cero.
                    limite = max(0, libre - 500 * 1024 * 1024)
                txt = (
                    f"Se van a marcar «Mantener siempre en este "
                    f"dispositivo» {len(pendientes)} fotos o vídeos "
                    f"sin descargar ({size_text(necesario)}) y se "
                    "esperará a que iCloud los baje a este ordenador."
                    + ("\n\nComo no cabe todo, solo se descargará una "
                       "parte que quepa." if limite is not None else "")
                    + "\n\nPuede tardar según tu conexión. No cierres "
                    "iCloud. Si se atasca, pulsa «Seguir con las que "
                    "ya están» o «Cancelar espera»: no se borra nada "
                    "y el Paso 1 sigue pudiendo hacerse.\n\n"
                    "¿Seguimos?")
                confirmado = {}

                def confirmar_descarga():
                    confirmado["ok"] = messagebox.askokcancel(
                        "Descargarlas por mí (opcional)", txt)
                hecho2 = threading.Event()
                root.after(0, lambda: (confirmar_descarga(),
                                       hecho2.set()))
                hecho2.wait()
                if not confirmado.get("ok"):
                    root.after(0, lambda: terminar({
                        "estado": "cancelado",
                        "faltan": [p for p, _s in pendientes],
                        "errores": [],
                        "pendientes_antes": len(pendientes)}))
                    return

                def prog(quedan, total):
                    hechas = total - quedan

                    def pintar(quedan=quedan, total=total,
                               hechas=hechas):
                        bar.configure(
                            value=100 * hechas / total if total else 100)
                        status.configure(text=(
                            f"Descargando tus fotos, quedan {quedan} "
                            f"de {total}, no cierres iCloud. Puedes "
                            "seguir con las que ya están o cancelar "
                            "la espera."))
                        if al_progresar:
                            al_progresar(quedan, total)
                    root.after(0, pintar)
                resultado = descargar_por_mi(
                    origen, exclude=[destino] if destino else [],
                    progress=prog, cancelado=cancelar.is_set,
                    limite_bytes=limite)
            except Exception as e:
                resultado = {"estado": "no_se_pudo_marcar",
                             "faltan": [], "pendientes_antes": 0,
                             "errores": [(Path(origen),
                                          f"{type(e).__name__}: {e}")]}
            root.after(0, lambda: terminar(resultado))

        threading.Thread(target=trabajar, daemon=True).start()
        return True

    descargar_btn.configure(command=lambda: iniciar_descarga(False))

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
                fila_btns, text="Descargarlas por mí",
                command=lambda: elegir("descargar")).pack(
                    side="left", ipadx=8, ipady=6)
            ttk.Button(
                fila_btns, text="Abrir carpeta de iCloud",
                command=lambda: elegir("abrir")).pack(
                    side="left", padx=8, ipadx=8, ipady=6)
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
                    if opcion == "descargar":
                        set_running(False)
                        say("Vale, las descargo por ti. Es opcional: "
                            "si se atasca, pulsa «Seguir con las que "
                            "ya están» o «Cancelar espera».")
                        iniciar_descarga(despues_paso1=True)
                        return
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
    SacarFotos.py --descargar ORIGEN [DESTINO_A_EXCLUIR]
    SacarFotos.py --paso1 ORIGEN DESTINO
    SacarFotos.py --paso2 DESTINO
    """
    if len(argv) >= 2 and argv[0] == "--descargar":
        origen = argv[1]
        excluir = [argv[2]] if len(argv) >= 3 else []
        if not Path(origen).is_dir():
            print(f"La carpeta de origen no existe:\n{origen}")
            return 2
        _carpetas, archivos = listar_para_descargar(
            origen, exclude=excluir)
        pendientes = [(p, s) for p, s, sin in archivos if sin]
        necesario = sum(s for _p, s in pendientes)
        libre = free_space(origen)
        limite = None
        if pendientes and libre is not None and libre < necesario:
            print(f"Ojo: quedan {len(pendientes)} por descargar "
                  f"({size_text(necesario)}) y solo quedan "
                  f"{size_text(libre)} libres en ese disco. Se "
                  "descargará solo una parte que quepa.")
            limite = max(0, libre - 500 * 1024 * 1024)
        try:
            resultado = descargar_por_mi(
                origen, exclude=excluir, limite_bytes=limite,
                progress=lambda quedan, total: print(
                    f"Descargando tus fotos, quedan {quedan} de "
                    f"{total}, no cierres iCloud. Ctrl+C para "
                    "cancelar la espera."))
        except KeyboardInterrupt:
            print("Espera cancelada sin tocar nada. iCloud puede "
                  "seguir bajándolas por su cuenta.")
            return 0
        print(resumen_descarga(resultado))
        return 0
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

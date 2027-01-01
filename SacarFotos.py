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
de origen. Antes del Paso 1 avisa si detecta fotos o vídeos que solo
están en la nube sin descargar en Windows, sin abrirlos para no
forzar una descarga masiva. Como opción, nunca obligatoria, el botón
«Descargarlas por mí» marca él mismo «Mantener siempre en este
dispositivo» en la carpeta y en todo lo que hay dentro y espera a
que iCloud descargue, con salidas para seguir con las ya descargadas
o cancelar la espera sin tocar nada si se atasca o no funciona.
Esa descarga va en un proceso hijo aparte que se puede parar al
instante: en la v1.4, si iCloud no respondía al mirar qué faltaba,
«Seguir», «Cancelar», «Salir» y la X esperaban a un hilo atascado
y la ventana quedaba pillada. Desde la v1.4.1 ninguna salida
espera a iCloud, no hay escaneo automático al llegar a la segunda
ventana del asistente y, si iCloud deja de responder, el intento
se abandona solo y se puede seguir con lo ya descargado. El Paso 1
también puede copiar solo lo ya descargado y saltar lo demás,
listándolo, sin abrirlo.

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


def listar_para_descargar(origen, exclude=(), progress=None):
    """(carpetas, archivos) foto/vídeo del origen, sin abrir nada.

    Archivos: lista de (ruta, tamaño, sin_descargar). No sigue
    enlaces y no entra en las carpetas excluidas (el destino si está
    dentro del origen). Solo mira nombres, tamaños y atributos.
    `progress(cuántos)` avisa según avanza, para que quien espera
    sepa que sigue vivo; si iCloud se atasca en un archivo, dejan
    de llegar avisos y el proceso hijo se puede parar.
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
            if progress:
                try:
                    progress(len(archivos))
                except Exception:
                    pass
    return carpetas, archivos


def descargar_por_mi(origen, exclude=(), progress=None, cancelado=None,
                     marcar=None, attrs_func=None, dormir=None,
                     intervalo=3, limite_bytes=None, listado=None,
                     latido=None):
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
    # Con `listado` ya hecho no se vuelve a escanear la carpeta:
    # escanear iCloud dos veces es pedir dos veces el atasco.
    if listado is None:
        carpetas, archivos = listar_para_descargar(
            origen, exclude=exclude)
    else:
        carpetas, archivos = listado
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
    def avisar_latido():
        if latido:
            try:
                latido()
            except Exception:
                pass

    if not resultado["parcial"]:
        for carpeta in [origen] + carpetas:
            avisar_latido()
            ok, motivo = marcar(carpeta, recursivo=(carpeta == origen))
            if ok:
                resultado["marcadas"] += 1
            else:
                resultado["errores"].append((carpeta, motivo))
    for p, _s in a_marcar:
        avisar_latido()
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
        avisar_latido()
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
    elif estado in ("sin_respuesta", "atascado"):
        lines = ["iCloud no responde en este ordenador, así que he "
                 "parado el intento para no dejarte esperando. No "
                 "se ha borrado ni movido nada. Puedes seguir con "
                 "las ya descargadas en el Paso 1, que copia solo "
                 "esas y salta las demás, o volver a intentarlo "
                 "otro rato con «Descargarlas por mí»."]
    else:
        lines = [f"Quedan {len(faltan)} por descargar."]
    if errores:
        lines.append(f"No se pudieron marcar {len(errores)} "
                     "(se saltaron y el resto siguió):")
        for p, e in errores[:20]:
            lines.append(f"  No se pudo marcar: {p} — {e}")
        if len(errores) > 20:
            lines.append(f"  … y {len(errores) - 20} más")
    if faltan and estado in ("cancelado", "no_se_pudo_marcar",
                             "sin_respuesta", "atascado"):
        lines.append("Faltan por descargar, por si quieres "
                     "reintentarlo:")
        for p in faltan[:20]:
            lines.append(f"  Falta: {p}")
        if len(faltan) > 20:
            lines.append(f"  … y {len(faltan) - 20} más")
    lines.append("No se ha borrado ninguna foto ni ningún vídeo de "
                 "iCloud ni del origen.")
    return "\n".join(lines)


# --- Descarga en proceso hijo matable (v1.4.1) --------------------
# En la v1.4 la descarga iba en un hilo y las salidas esperaban a
# que ese hilo terminara. Probado en un Windows real: iCloud no
# respondía al mirar qué faltaba (ni en una carpeta normal de
# iCloud Drive ni en Fotos de iCloud), el hilo no volvía nunca y
# ni «Seguir con las que ya están», ni «Cancelar espera», ni
# «Salir del programa», ni la X cerraban la ventana. Hubo que
# finalizar el proceso a mano. Un hilo atascado en una llamada a
# iCloud no se puede matar; un proceso hijo sí, al instante y sin
# esperar a que responda. Por eso escanear, marcar y esperar a
# iCloud va ahora en un hijo aparte (--descargar-hijo) y la
# ventana nunca espera a ese hijo para seguir, cancelar o cerrar.
# El hijo habla con la ventana por archivos en una carpeta
# temporal (eventos.jsonl y respuesta.txt), no por la salida
# estándar: el .exe va sin consola (--windowed) y ahí la salida
# estándar no es fiable, un archivo sí.
SIN_RESPUESTA_SEGUNDOS = 90
SIN_AVANCE_SEGUNDOS = 300


def descarga_atascada(ahora, ultimo_evento, ultimo_avance, fase):
    """'' si va bien, o el estado de atasco. Función pura.

    Sin ningún evento del hijo en SIN_RESPUESTA_SEGUNDOS, iCloud
    no responde: se abandona el intento. Esperando la descarga,
    si en SIN_AVANCE_SEGUNDOS no baja ni una foto más, también se
    abandona (lo marcado puede seguir bajando por su cuenta).
    Esperando a que la persona responda a un diálogo no cuenta:
    ahí quien tarda es la persona, no iCloud.
    """
    if fase == "esperando_respuesta":
        return ""
    if ahora - ultimo_evento > SIN_RESPUESTA_SEGUNDOS:
        return "sin_respuesta"
    if (fase == "esperando_descarga"
            and ahora - ultimo_avance > SIN_AVANCE_SEGUNDOS):
        return "atascado"
    return ""


def resultado_para_archivo(resultado):
    """Resultado de descarga con rutas como texto, para JSON."""
    return {
        "estado": resultado.get("estado", ""),
        "total": resultado.get("total", 0),
        "pendientes_antes": resultado.get("pendientes_antes", 0),
        "a_descargar": resultado.get("a_descargar", 0),
        "parcial": bool(resultado.get("parcial")),
        "cancelado": bool(resultado.get("cancelado")),
        "faltan": [str(p) for p in resultado.get("faltan", [])],
        "errores": [[str(p), str(e)]
                    for p, e in resultado.get("errores", [])],
    }


def resultado_desde_archivo(datos):
    """Inverso de resultado_para_archivo, con rutas Path."""
    datos = datos if isinstance(datos, dict) else {}
    return {
        "estado": datos.get("estado", ""),
        "total": datos.get("total", 0),
        "pendientes_antes": datos.get("pendientes_antes", 0),
        "a_descargar": datos.get("a_descargar", 0),
        "parcial": bool(datos.get("parcial")),
        "cancelado": bool(datos.get("cancelado")),
        "faltan": [Path(p) for p in datos.get("faltan", [])],
        "errores": [(Path(p), e) for p, e in datos.get("errores", [])],
    }


def comando_hijo_descarga(origen, excluir, protocolo,
                          simular_atasco=False):
    """Comando para lanzar este mismo programa como hijo de descarga.

    En el .exe se relanza el propio .exe; con el .py, el mismo
    Python con este archivo. Así no hace falta ningún programa
    aparte instalado.
    """
    if getattr(sys, "frozen", False):
        comando = [sys.executable]
    else:
        comando = [sys.executable,
                   str(Path(__file__).resolve())]
    comando += ["--descargar-hijo", str(origen)]
    for e in excluir or []:
        if e:
            comando += ["--excluir", str(e)]
    comando += ["--protocolo", str(protocolo)]
    if simular_atasco:
        comando += ["--simular-atasco"]
    return comando


def lanzar_hijo_descarga(origen, excluir, protocolo,
                         simular_atasco=False):
    """Lanza el hijo de descarga y devuelve el proceso, sin esperar."""
    Path(protocolo).mkdir(parents=True, exist_ok=True)
    kwargs = {}
    if os.name == "nt":
        # Sin ventana de consola nueva en Windows.
        kwargs["creationflags"] = getattr(
            subprocess, "CREATE_NO_WINDOW", 0)
    return subprocess.Popen(
        comando_hijo_descarga(origen, excluir, protocolo,
                              simular_atasco=simular_atasco),
        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL, **kwargs)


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


def hijo_descargar(origen, excluir, protocolo, simular_atasco=False):
    """Proceso hijo: escanea, pregunta, marca y espera a iCloud.

    Habla por archivos en `protocolo`: añade eventos JSON a
    eventos.jsonl y espera la respuesta de la ventana en
    respuesta.txt («todo», «parte», «seguir» o «cancelar»). Si la
    ventana lo para, muere sin más: no toca ni borra nada.
    """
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

    def latido():
        emitir({"tipo": "trabajando"}, forzar=False)

    try:
        emitir({"tipo": "mirando", "cuantas": 0})
        if simular_atasco:
            # Solo para pruebas: iCloud que nunca responde.
            while True:
                time.sleep(3600)
        carpetas, archivos = listar_para_descargar(
            origen, exclude=excluir,
            progress=lambda n: emitir(
                {"tipo": "mirando", "cuantas": n}, forzar=False))
        pendientes = [(p, s) for p, s, sin in archivos if sin]
        if not pendientes:
            emitir({"tipo": "resultado", "resultado":
                    resultado_para_archivo({
                        "estado": "ya_descargadas", "faltan": [],
                        "errores": [], "pendientes_antes": 0,
                        "total": len(archivos)})})
            return 0
        necesario = sum(s for _p, s in pendientes)
        emitir({"tipo": "pendientes",
                "pendientes": len(pendientes), "bytes": necesario,
                "libre": free_space(origen),
                "faltan": [str(p) for p, _s in pendientes]})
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
        if respuesta not in ("todo", "parte"):
            emitir({"tipo": "resultado", "resultado":
                    resultado_para_archivo({
                        "estado": "cancelado",
                        "faltan": [p for p, _s in pendientes],
                        "errores": [],
                        "pendientes_antes": len(pendientes),
                        "total": len(archivos)})})
            return 0
        limite = None
        if respuesta == "parte":
            libre = free_space(origen) or 0
            limite = max(0, libre - 500 * 1024 * 1024)
        resultado = descargar_por_mi(
            origen, exclude=excluir, limite_bytes=limite,
            listado=(carpetas, archivos), latido=latido,
            progress=lambda quedan, total: emitir(
                {"tipo": "progreso", "quedan": quedan,
                 "total": total}))
        emitir({"tipo": "resultado",
                "resultado": resultado_para_archivo(resultado)})
        return 0
    except Exception as e:
        emitir({"tipo": "resultado", "resultado":
                resultado_para_archivo({
                    "estado": "no_se_pudo_marcar", "faltan": [],
                    "pendientes_antes": 0,
                    "errores": [(Path(origen),
                                 f"{type(e).__name__}: {e}")]})})
        return 0


# --- Paso 1/2 en proceso hijo matable (v1.4.1) --------------------
# Copiar forzando la descarga sí funciona (comprobado por Javier:
# pasando de «Descárgalas por mí» y copiando, iCloud baja los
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
                    "forzando la descarga» o «Descargarlas por mí».")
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
        "Lo fácil: pulsa «Descargarlas por mí» y el programa marca "
        "«Mantener siempre en este dispositivo» por ti y espera a "
        "que iCloud descargue. Es opcional: si se atasca o no "
        "funciona, puedes seguir con las ya descargadas al "
        "instante. En algunos Windows también sale a mano con "
        "clic derecho, «Mantener siempre en este dispositivo» o "
        "«Descargar ahora», pero en otros no sale esa opción: no "
        "es que lo hagas mal.",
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
    bajarlo al copiar, que es la vía que sí funciona cuando
    «Descargarlas por mí» se atasca. Por trozos se sabe si la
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
            if progress_detalle:
                try:
                    progress_detalle(idx, len(items), it.path, tmp,
                                     dict(done), list(errors))
                except Exception:
                    pass
            if es_conversion:
                convert_heic(it.path, tmp, it.date)
            else:
                copiar_por_trozos(it.path, tmp, latido=latido)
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
    state = {"errors": [], "running": False, "descargando": False,
             "cancelar_descarga": None, "seguir_tras_descarga": False,
             "parar_descarga": None, "hijo_descarga": None,
             "descarga_id": 0, "hijo_paso": None, "paso_id": 0}

    def cerrar_programa():
        # La X cierra siempre al instante, aunque iCloud no
        # responda: se paran los hijos sin esperarlos.
        parar_hijo(state.get("hijo_descarga"))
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
            if not carpeta_valida():
                return
            if state["descargando"]:
                # Continuar al instante aunque iCloud no responda:
                # se para el proceso hijo sin esperarlo y se entra.
                parar = state.get("parar_descarga")
                if parar:
                    parar(True)
                    return
            cerrar(True)

        def salir_2():
            if state["descargando"]:
                # Salir al instante, también con la X: se para el
                # proceso hijo sin esperarlo y se sale. En la v1.4
                # esto esperaba al hilo atascado y no cerraba.
                salir_pendiente["si"] = True
                parar = state.get("parar_descarga")
                if parar:
                    parar(False)
                    return
            cerrar(False)

        def al_progresar(quedan, total):
            if quedan is None:
                progreso.configure(text="Parando la espera…")
            elif total is None:
                progreso.configure(text=quedan)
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
                text="Mirando qué falta por descargar… "
                     "Puedes seguir o salir cuando quieras.")
            if iniciar_descarga(al_terminar=al_terminar_descarga,
                                al_progresar=al_progresar):
                seguir_btn.configure(state="normal")
                cancelar_btn.configure(state="normal")
                descargar_2_btn.configure(state="disabled")
                # Continuar y salir siguen activos durante la
                # descarga: nunca esperan a iCloud.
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

        Escanear, marcar y esperar a iCloud va en un proceso hijo
        aparte que se puede parar al instante. «Seguir con las que
        ya están», «Cancelar espera», continuar, salir y la X
        nunca esperan a ese hijo ni a iCloud: en la v1.4 esperaban
        a un hilo atascado y la ventana quedaba pillada. Si iCloud
        deja de responder, el intento se abandona solo
        (descarga_atascada) y se puede seguir con lo ya descargado.
        Desde el asistente, `al_terminar(resultado, seguir)` decide
        si se va a la ventana principal o se queda en el asistente,
        y `al_progresar(quedan, total)` enseña el progreso allí
        (con total None, quedan es un texto ya hecho).
        Devuelve True si la descarga ha arrancado.
        """
        if state["running"] or state["descargando"]:
            return False
        origen = origen_var.get().strip()
        destino = destino_var.get().strip()
        if not origen:
            messagebox.showwarning(
                "Antes de empezar",
                "Falta la carpeta de iCloud.\n\n"
                "Elige la carpeta donde están las fotos. Después, "
                "si quieres, pulsa «Descargarlas por mí».")
            return False
        # Nada de probar la carpeta aquí (is_dir/resolve): esa
        # comprobación puede atascarse en iCloud y congelar la
        # ventana. Si la carpeta no vale, lo cuenta el hijo.
        guardar_ultimas_carpetas(origen, destino)
        set_running(True)
        state["descargando"] = True
        state["seguir_tras_descarga"] = False
        state["descarga_id"] = state.get("descarga_id", 0) + 1
        mi_id = state["descarga_id"]
        protocolo = Path(tempfile.mkdtemp(prefix="sacar_fotos_"))
        try:
            proc = lanzar_hijo_descarga(
                origen, [destino] if destino else [], protocolo)
        except Exception as e:
            state["descargando"] = False
            set_running(False)
            messagebox.showwarning(
                "Descargarlas por mí",
                "No se ha podido arrancar la descarga en este "
                f"ordenador:\n{e}\n\nNo se ha tocado nada. Puedes "
                "seguir con las ya descargadas en el Paso 1.")
            return False
        state["hijo_descarga"] = proc
        bar.configure(value=0)
        status.configure(
            text="Mirando qué falta por descargar… Puedes seguir "
                 "con las que ya están o cancelar cuando quieras.")
        if al_progresar:
            al_progresar(
                "Mirando qué falta por descargar… Puedes seguir "
                "con las que ya están, continuar o salir cuando "
                "quieras.", None)
        sesion = {
            "offset": 0, "fase": "mirando",
            "ultimo_evento": time.monotonic(),
            "ultimo_avance": time.monotonic(),
            "ultimo_quedan": None, "faltan": [],
            "pendientes": 0, "terminada": False,
        }

        def viva():
            return (not sesion["terminada"]
                    and state.get("descarga_id") == mi_id)

        def terminar(resultado):
            if not viva():
                return
            sesion["terminada"] = True
            parar_hijo(proc)
            if state.get("hijo_descarga") is proc:
                state["hijo_descarga"] = None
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
            shutil.rmtree(protocolo, ignore_errors=True)
            if al_terminar is not None:
                al_terminar(resultado,
                            bool(state["seguir_tras_descarga"]))
            elif state["seguir_tras_descarga"] or (
                    despues_paso1 and resultado.get("estado") in (
                        "descargadas", "descargadas_parcial",
                        "ya_descargadas")):
                # Venía del aviso del Paso 1 y la descarga acabó, o
                # ha pedido seguir con las que ya están: se vuelve a
                # revisar y copiar solo lo ya descargado. Cancelar
                # la espera no sigue solo.
                ejecutar(1)

        def parar(seguir):
            """Seguir/cancelar/salir al instante, sin esperar al hijo."""
            if not viva():
                return
            state["seguir_tras_descarga"] = seguir
            parar_hijo(proc)
            terminar({
                "estado": "cancelado",
                "faltan": [Path(p) for p in sesion["faltan"]],
                "errores": [],
                "pendientes_antes": sesion["pendientes"]})

        state["parar_descarga"] = parar
        seguir_descarga_btn.configure(
            state="normal", command=lambda: parar(True))
        cancelar_espera_btn.configure(
            state="normal", command=lambda: parar(False))

        def responder(texto):
            try:
                (protocolo / "respuesta.txt").write_text(
                    texto, encoding="utf-8")
            except Exception:
                pass
            sesion["fase"] = "marcando"
            sesion["ultimo_evento"] = time.monotonic()
            sesion["ultimo_avance"] = time.monotonic()

        def preguntar_pendientes(evento):
            """Diálogo de confirmación/espacio y respuesta al hijo."""
            pendientes = evento.get("pendientes", 0)
            necesario = evento.get("bytes", 0)
            libre = evento.get("libre")
            sesion["pendientes"] = pendientes
            sesion["faltan"] = evento.get("faltan", [])
            sesion["fase"] = "esperando_respuesta"
            if libre is not None and libre < necesario:
                opcion = preguntar_espacio_descarga(
                    necesario, libre, pendientes)
                if not viva():
                    return
                if opcion == "seguir":
                    state["seguir_tras_descarga"] = True
                    responder("seguir")
                elif opcion == "parte":
                    responder("parte")
                else:
                    responder("cancelar")
                return
            confirmado = messagebox.askokcancel(
                "Descargarlas por mí (opcional)",
                f"Se van a marcar «Mantener siempre en este "
                f"dispositivo» {pendientes} fotos o vídeos sin "
                f"descargar ({size_text(necesario)}) y se esperará "
                "a que iCloud los baje a este ordenador.\n\n"
                "Puede tardar según tu conexión. No cierres "
                "iCloud. Si se atasca, pulsa «Seguir con las que "
                "ya están» o «Cancelar espera»: responden al "
                "instante, no se borra nada y el Paso 1 sigue "
                "pudiendo hacerse.\n\n¿Seguimos?")
            if not viva():
                return
            responder("todo" if confirmado else "cancelar")

        def pintar_progreso(quedan, total):
            hechas = total - quedan
            bar.configure(
                value=100 * hechas / total if total else 100)
            status.configure(text=(
                f"Descargando tus fotos, quedan {quedan} de "
                f"{total}, no cierres iCloud. Puedes seguir con "
                "las que ya están o cancelar la espera."))
            if al_progresar:
                al_progresar(quedan, total)

        def revisar_eventos():
            if not viva():
                return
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
                    if tipo == "mirando":
                        sesion["fase"] = "mirando"
                        cuantas = evento.get("cuantas", 0)
                        status.configure(text=(
                            "Mirando qué falta por descargar… "
                            f"({cuantas} revisadas) Puedes seguir "
                            "con las que ya están o cancelar."))
                        if al_progresar:
                            al_progresar(
                                "Mirando qué falta por descargar… "
                                f"({cuantas} revisadas) Puedes "
                                "seguir, continuar o salir cuando "
                                "quieras.", None)
                    elif tipo == "trabajando":
                        if sesion["fase"] == "marcando":
                            status.configure(text=(
                                "Marcando «Mantener siempre en "
                                "este dispositivo»… Puedes seguir "
                                "con las que ya están o cancelar."))
                    elif tipo == "pendientes":
                        preguntar_pendientes(evento)
                    elif tipo == "progreso":
                        sesion["fase"] = "esperando_descarga"
                        quedan = evento.get("quedan", 0)
                        if (sesion["ultimo_quedan"] is None
                                or quedan < sesion["ultimo_quedan"]):
                            sesion["ultimo_avance"] = time.monotonic()
                        sesion["ultimo_quedan"] = quedan
                        pintar_progreso(quedan, evento.get("total", 0))
                    elif tipo == "resultado":
                        terminar(resultado_desde_archivo(
                            evento.get("resultado")))
                        return
            if not viva():
                return
            atasco = descarga_atascada(
                time.monotonic(), sesion["ultimo_evento"],
                sesion["ultimo_avance"], sesion["fase"])
            if atasco:
                parar_hijo(proc)
                terminar({
                    "estado": atasco,
                    "faltan": [Path(p) for p in sesion["faltan"]],
                    "errores": [],
                    "pendientes_antes": sesion["pendientes"]})
                return
            if proc.poll() is not None:
                # El hijo murió sin dar resultado: se cuenta y se
                # sigue, nunca se espera a quien no va a volver.
                terminar({
                    "estado": "sin_respuesta",
                    "faltan": [Path(p) for p in sesion["faltan"]],
                    "errores": [],
                    "pendientes_antes": sesion["pendientes"]})
                return
            try:
                root.after(200, revisar_eventos)
            except Exception:
                pass

        root.after(200, revisar_eventos)
        return True

    descargar_btn.configure(command=lambda: iniciar_descarga(False))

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
            """Devuelve 'descargar', 'forzar', 'solo' o 'cancelar'."""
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
                fila_btns, text="Descargarlas por mí",
                command=lambda: elegir("descargar")).pack(
                    side="left", padx=8, ipadx=8, ipady=6)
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
                if opcion == "descargar":
                    responder("cancelar")
                    # Esperar a que el hijo de paso muera no hace
                    # falta: se para y se arranca la descarga.
                    sesion["terminada"] = True
                    parar_hijo(sesion["proc"])
                    state["hijo_paso"] = None
                    cancelar_paso_btn.configure(state="disabled")
                    set_running(False)
                    say("Vale, las descargo por ti. Es opcional: "
                        "si se atasca, pulsa «Seguir con las que "
                        "ya están» o «Cancelar espera», o vuelve "
                        "al Paso 1 y copia forzando la descarga.")
                    iniciar_descarga(despues_paso1=True)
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
                        "elige «Copiar forzando la descarga» o "
                        "«Descargarlas por mí».")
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
    SacarFotos.py --descargar ORIGEN [DESTINO_A_EXCLUIR]
    SacarFotos.py --paso1 ORIGEN DESTINO
    SacarFotos.py --paso2 DESTINO
    Modos internos del proceso hijo (ventana):
    SacarFotos.py --descargar-hijo ORIGEN [--excluir D] --protocolo DIR
    SacarFotos.py --paso-hijo PASO ORIGEN DESTINO --protocolo DIR
    """
    if argv[:1] in (["--descargar-hijo"], ["--paso-hijo"]):
        modo = argv[0]
        resto = argv[1:]
        protocolo = ""
        excluir = []
        simular = "--simular-atasco" in resto
        posicionales = []
        i = 0
        while i < len(resto):
            if resto[i] == "--protocolo" and i + 1 < len(resto):
                protocolo = resto[i + 1]
                i += 2
            elif resto[i] == "--excluir" and i + 1 < len(resto):
                excluir.append(resto[i + 1])
                i += 2
            elif resto[i] == "--simular-atasco":
                i += 1
            else:
                posicionales.append(resto[i])
                i += 1
        if not protocolo:
            return 2
        if modo == "--descargar-hijo" and posicionales:
            return hijo_descargar(posicionales[0], excluir, protocolo,
                                  simular_atasco=simular)
        if modo == "--paso-hijo" and len(posicionales) >= 3:
            return hijo_paso(int(posicionales[0]), posicionales[1],
                             posicionales[2], protocolo,
                             simular_atasco=simular)
        return 2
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

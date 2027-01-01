"""Pruebas de Sacar fotos de iCloud con archivos ficticios.

Uso: python pruebas.py
Crea una carpeta temporal, monta fotos de mentira y comprueba el
paso 1 (ordenar sin convertir) y el paso 2 (convertir sin borrar).
"""
import os
import pathlib
import shutil
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import SacarFotos as sf


def jpg_con_exif(path, fecha="2024:05:10 12:00:00", color=(200, 30, 30)):
    from PIL import Image
    im = Image.new("RGB", (40, 30), color)
    exif = im.getexif()
    exif[36867] = fecha
    exif[36868] = fecha
    exif[306] = fecha
    im.save(path, "JPEG", exif=exif.tobytes())


def main():
    base = Path(tempfile.mkdtemp(prefix="sacar_fotos_prueba_"))
    origen = base / "iCloud"
    destino = base / "Externo"
    (origen / "sub").mkdir(parents=True)
    fallos = []

    def check(nombre, cond):
        print(("OK  " if cond else "MAL ") + nombre)
        if not cond:
            fallos.append(nombre)

    jpg_con_exif(origen / "IMG_0001.JPG")                      # 2024-05
    jpg_con_exif(origen / "sub" / "IMG_0001.JPG",
                 color=(30, 30, 200))                          # repetida, otra foto
    from PIL import Image
    Image.new("RGB", (20, 20), (0, 200, 0)).save(origen / "sinfecha.png")
    (origen / "VID_20240301_120000.MOV").write_bytes(b"\x00" * 500)
    (origen / "corrupta.heic").write_bytes(b"esto no es un heic")
    (origen / "notas.txt").write_text("ignorar")
    heic_real = False
    sf.cargar_pil()  # registra HEIF, como al convertir de verdad
    try:
        Image.new("RGB", (40, 30), (10, 100, 200)).save(
            origen / "IMG_20240615_100000.HEIC", format="HEIF")
        heic_real = (origen / "IMG_20240615_100000.HEIC").stat().st_size > 0
    except Exception as e:
        print(f"(sin HEIC real de prueba: {e})")
    try:
        os.symlink(origen / "IMG_0001.JPG", origen / "enlace.jpg")
        hay_enlace = True
    except Exception:
        hay_enlace = False

    # Paso 1: destino dentro del origen en una segunda prueba aparte.
    items, excluded, _ = sf.scan(origen, exclude=[destino])
    print(sf.resumen_previo(1, items, excluded, destino))
    done, errors = sf.procesar(items, destino, convertir=False)
    print(sf.resumen_final(1, done, errors, excluded))
    check("paso1 sin errores de copia", not errors)
    check("paso1 ordena JPG por año/mes",
          (destino / "2024" / "2024-05" / "IMG_0001.JPG").exists())
    check("paso1 nombre repetido no sobrescribe",
          (destino / "2024" / "2024-05" / "IMG_0001 (2).JPG").exists())
    check("paso1 sin fecha aparte",
          (destino / "Sin fecha" / "sinfecha.png").exists())
    check("paso1 vídeo por fecha del nombre",
          (destino / "2024" / "2024-03" / "VID_20240301_120000.MOV").exists())
    check("paso1 no convierte HEIC",
          (destino / "Sin fecha" / "corrupta.heic").exists())
    check("originales intactos", (origen / "IMG_0001.JPG").exists())
    if hay_enlace:
        check("enlace excluido y listado",
              any("enlace" in e for _, e in excluded))

    # Repetir paso 1: todo ya estaba, sin duplicados.
    items2, excluded2, _ = sf.scan(origen, exclude=[destino])
    done2, errors2 = sf.procesar(items2, destino, convertir=False)
    check("repetir paso1 salta lo ya copiado",
          done2["ya estaban"] == len(items2) and not errors2)
    check("repetir paso1 no duplica",
          not (destino / "2024" / "2024-05" / "IMG_0001 (3).JPG").exists())

    # Paso 2: convierte, copia el resto, no borra el paso 1.
    convertidas = destino / sf.CARPETA_CONVERTIDAS
    items3, excluded3, _ = sf.scan(destino, exclude=[convertidas])
    print(sf.resumen_previo(2, items3, excluded3, convertidas))
    done3, errors3 = sf.procesar(items3, convertidas, convertir=True)
    print(sf.resumen_final(2, done3, errors3, excluded3))
    check("paso2 HEIC corrupta saltada y listada",
          len(errors3) == 1 and "corrupta" in str(errors3[0][0]))
    check("paso2 copia el resto ordenado",
          (convertidas / "2024" / "2024-05" / "IMG_0001.JPG").exists()
          and (convertidas / "2024" / "2024-03"
               / "VID_20240301_120000.MOV").exists())
    check("paso2 no borra las ordenadas del paso 1",
          (destino / "Sin fecha" / "corrupta.heic").exists())
    if heic_real:
        jpg = convertidas / "2024" / "2024-06" / "IMG_20240615_100000.jpg"
        check("paso2 convierte HEIC real a JPG", jpg.exists())
        check("paso2 conserva la HEIC ordenada",
              (destino / "2024" / "2024-06"
               / "IMG_20240615_100000.HEIC").exists())
        if jpg.exists():
            with Image.open(jpg) as im:
                check("JPG convertido se abre y es JPEG",
                      im.format == "JPEG" and im.size == (40, 30))

    # Repetir paso 2: lo convertido se salta, la corrupta vuelve a fallar.
    items4, excluded4, _ = sf.scan(destino, exclude=[convertidas])
    done4, errors4 = sf.procesar(items4, convertidas, convertir=True)
    check("repetir paso2 salta lo ya hecho",
          done4["convertidas"] == 0 and done4["copiadas"] == 0
          and done4["ya estaban"] == len(items4) - 1
          and len(errors4) == 1)

    # Destino dentro del origen: se excluye y no se reprocesa.
    destino_dentro = origen / "Ordenadas"
    items5, excluded5, _ = sf.scan(origen, exclude=[destino_dentro])
    done5, errors5 = sf.procesar(items5, destino_dentro, convertir=False)
    items6, _, _ = sf.scan(origen, exclude=[destino_dentro])
    check("destino dentro del origen no se reprocesa",
          len(items6) == len(items5) and not errors5)

    # Validación con salida clara.
    check("validar misma carpeta avisa",
          "misma carpeta" in sf.validar(str(origen), str(origen)))
    check("validar sin destino avisa",
          "Falta la carpeta de destino" in sf.validar(str(origen), ""))

    # --- v1.1: detección de sin descargar, sin abrir el archivo ---
    check("placeholder OFFLINE",
          sf.cloud_placeholder("x", attrs=sf.FILE_ATTRIBUTE_OFFLINE))
    check("placeholder RECALL_ON_OPEN",
          sf.cloud_placeholder("x", attrs=sf.FILE_ATTRIBUTE_RECALL_ON_OPEN))
    check("placeholder RECALL_ON_DATA_ACCESS",
          sf.cloud_placeholder(
              "x", attrs=sf.FILE_ATTRIBUTE_RECALL_ON_DATA_ACCESS))
    check("PINNED solo no es sin descargar",
          not sf.cloud_placeholder("x", attrs=sf.FILE_ATTRIBUTE_PINNED))
    check("UNPINNED solo no es sin descargar",
          not sf.cloud_placeholder("x", attrs=sf.FILE_ATTRIBUTE_UNPINNED))
    check("sin atributos no es sin descargar",
          not sf.cloud_placeholder("x", attrs=None)
          or os.name == "nt")
    check("archivo normal no es sin descargar",
          not sf.cloud_placeholder(origen / "IMG_0001.JPG"))

    # Scan con atributos simulados: no debe abrir EXIF del marcador.
    nube = base / "Nube"
    nube.mkdir()
    jpg_con_exif(nube / "IMG_9999.JPG")  # EXIF 2024-05, nombre sin fecha
    jpg_con_exif(nube / "IMG_20240102_030405.JPG")
    jpg_con_exif(nube / "normal.JPG")
    orig_attrs = sf.windows_file_attributes
    try:
        sf.windows_file_attributes = lambda path: (
            sf.FILE_ATTRIBUTE_RECALL_ON_DATA_ACCESS
            if Path(path).name.startswith("IMG_") else 0)
        items_nube, _, _ = sf.scan(nube)
    finally:
        sf.windows_file_attributes = orig_attrs
    por_nombre = {i.path.name: i for i in items_nube}
    check("scan marca sin descargar",
          por_nombre["IMG_9999.JPG"].sin_descargar
          and por_nombre["IMG_20240102_030405.JPG"].sin_descargar
          and not por_nombre["normal.JPG"].sin_descargar)
    check("sin descargar no abre EXIF",
          por_nombre["IMG_9999.JPG"].date is None
          and por_nombre["IMG_9999.JPG"].source == "Sin fecha")
    check("sin descargar fecha por nombre",
          por_nombre["IMG_20240102_030405.JPG"].date is not None
          and por_nombre["IMG_20240102_030405.JPG"].date.year == 2024)
    aviso = sf.aviso_sin_descargar(items_nube)
    check("aviso sin descargar con número y ejemplos",
          "2 de 3" in aviso and "IMG_9999.JPG" in aviso
          and "Mantener siempre" in aviso)
    check("resumen previo paso1 avisa sin descargar",
          "sin descargar" in sf.resumen_previo(1, items_nube, [], destino))
    check("sin pendientes no hay aviso",
          sf.aviso_sin_descargar(
              [i for i in items_nube if not i.sin_descargar]) == "")

    # --- Facilidades seguras ---
    cfg = base / "config.json"
    os.environ["SACAR_FOTOS_CONFIG"] = str(cfg)
    try:
        check("guardar últimas carpetas",
              sf.guardar_ultimas_carpetas(str(origen), str(destino)))
        check("cargar últimas carpetas",
              sf.cargar_ultimas_carpetas() == (str(origen), str(destino)))
        sf.guardar_ultimas_carpetas(str(base / "no-existe"), str(destino))
        check("carpeta recordada que ya no existe se descarta",
              sf.cargar_ultimas_carpetas() == ("", str(destino)))
    finally:
        os.environ.pop("SACAR_FOTOS_CONFIG", None)
    casa = base / "Casa"
    habitual = casa / "Pictures" / "iCloud Photos" / "Downloads"
    habitual.mkdir(parents=True)
    check("propone carpeta iCloud habitual si existe",
          sf.proponer_carpeta_icloud(casa) == str(habitual))
    check("sin carpeta habitual propone nada",
          sf.proponer_carpeta_icloud(base / "CasaVacia") == "")

    # --- v1.4: asistente corto en dos ventanas ---
    cfg2 = base / "config-asistente.json"
    os.environ["SACAR_FOTOS_CONFIG"] = str(cfg2)
    try:
        check("asistente se muestra por defecto",
              sf.mostrar_asistente_al_abrir())
        check("guardar no volver a mostrar el asistente",
              sf.guardar_no_mostrar_asistente(True)
              and not sf.mostrar_asistente_al_abrir())
        check("guardar carpetas no borra la preferencia",
              sf.guardar_ultimas_carpetas(str(origen), str(destino))
              and not sf.mostrar_asistente_al_abrir()
              and sf.cargar_ultimas_carpetas()
              == (str(origen), str(destino)))
        check("volver a mostrar el asistente",
              sf.guardar_no_mostrar_asistente(False)
              and sf.mostrar_asistente_al_abrir())
        # Quien marcó no ver la antigua preparación entra directo:
        # se reutiliza la misma clave de configuración.
        check("preferencia antigua de preparación se respeta",
              sf.guardar_no_mostrar_preparacion(True)
              and not sf.mostrar_asistente_al_abrir())
    finally:
        os.environ.pop("SACAR_FOTOS_CONFIG", None)
    check("asistente 1 corto, una línea Fotos de iCloud",
          "activa «Fotos de iCloud» para que bajen tus fotos"
          in sf.TEXTO_ASISTENTE_1
          and "misma cuenta del iPhone" in sf.TEXTO_ASISTENTE_1
          and "contraseña" in sf.TEXTO_ASISTENTE_1
          and len(sf.TEXTO_ASISTENTE_1) < 320)
    check("asistente 2 carpeta y Descárgalas por mí opcional",
          "carpeta de iCloud" in sf.TEXTO_ASISTENTE_2
          and "Descárgalas por mí" in sf.TEXTO_ASISTENTE_2
          and "opcional" in sf.TEXTO_ASISTENTE_2
          and len(sf.TEXTO_ASISTENTE_2) < 320)
    fuente_asistente = pathlib.Path(sf.__file__).read_text(
        encoding="utf-8")
    asistente_txt = fuente_asistente[
        fuente_asistente.index("def mostrar_asistente(inicial"):
        fuente_asistente.index("def abrir_destino")]
    check("asistente botones exactos y salir siempre",
          asistente_txt.count("Ya lo he hecho, continuar") == 2
          and "Abrir Microsoft Store" in asistente_txt
          and asistente_txt.count("Salir del programa") == 2
          and "Descárgalas por mí" in asistente_txt
          and "No volver a mostrar el asistente" in asistente_txt
          and "Seguir con las que ya están" in asistente_txt
          and "Cancelar espera" in asistente_txt)
    check("primera ventana sin botón abrir carpeta iCloud",
          'text="Abrir carpeta de iCloud"' not in asistente_txt
          and "Entrar igualmente" not in asistente_txt)
    check("botón Asistente en la principal para repetirlo",
          'text="Asistente"' in fuente_asistente)
    check("enlaces oficiales del asistente",
          sf.URL_ICLOUD_MICROSOFT_STORE.startswith("ms-windows-store://")
          and sf.URL_ICLOUD_WINDOWS.startswith(
              "https://support.apple.com/"))

    # --- v1.3: «Descargarlas por mí» opcional, atributos simulados ---
    check("atributos_mantener pone PINNED y quita UNPINNED",
          sf.atributos_mantener(sf.FILE_ATTRIBUTE_UNPINNED | 0x20)
          == sf.FILE_ATTRIBUTE_PINNED | 0x20)
    if os.name != "nt":
        ok_marcar, motivo_marcar = sf.marcar_mantener_siempre(origen)
        check("marcar fuera de Windows no falla, avisa",
              not ok_marcar and "Windows" in motivo_marcar)
    check("aviso sin descargar ofrece Descargarlas por mí opcional",
          "Descargarlas por mí" in aviso and "opcional" in aviso)

    nube2 = base / "Nube2"
    (nube2 / "sub").mkdir(parents=True)
    (nube2 / "a.jpg").write_bytes(b"a" * 100)
    (nube2 / "sub" / "b.mov").write_bytes(b"b" * 100)
    (nube2 / "ya.jpg").write_bytes(b"c" * 100)
    estado_attrs = {
        nube2 / "a.jpg": sf.FILE_ATTRIBUTE_RECALL_ON_DATA_ACCESS,
        nube2 / "sub" / "b.mov": sf.FILE_ATTRIBUTE_OFFLINE,
        nube2 / "ya.jpg": 0,
    }
    marcados = []

    def marcar_fake(path, recursivo=False):
        marcados.append((Path(path), recursivo))
        return True, ""

    def dormir_fake(_segundos):
        # iCloud simulado: cada espera baja un archivo pendiente.
        for ruta in list(estado_attrs):
            if estado_attrs[ruta] & sf.ATRIBUTOS_SIN_DESCARGAR:
                estado_attrs[ruta] = sf.FILE_ATTRIBUTE_PINNED
                break

    orig_attrs2 = sf.windows_file_attributes
    try:
        sf.windows_file_attributes = (
            lambda path: estado_attrs.get(Path(path), 0))
        progresos = []
        res = sf.descargar_por_mi(
            nube2, marcar=marcar_fake,
            attrs_func=lambda path: estado_attrs.get(Path(path), 0),
            dormir=dormir_fake,
            progress=lambda quedan, total: progresos.append(
                (quedan, total)))
        check("descargar por mí completa con simulación",
              res["estado"] == "descargadas" and not res["faltan"]
              and res["pendientes_antes"] == 2)
        check("descargar por mí marca raíz recursiva y pendientes",
              (nube2, True) in marcados
              and (nube2 / "a.jpg", False) in marcados
              and (nube2 / "sub" / "b.mov", False) in marcados)
        check("descargar por mí no marca lo ya descargado",
              (nube2 / "ya.jpg", False) not in marcados)
        check("descargar por mí progreso en cristiano",
              progresos[0] == (2, 2) and progresos[-1] == (0, 2))
        check("resumen descarga completa",
              "ya están todas" in sf.resumen_descarga(res))

        # Cancelar la espera: salida sin tocar nada, lista de faltan.
        estado_attrs[nube2 / "a.jpg"] = (
            sf.FILE_ATTRIBUTE_RECALL_ON_DATA_ACCESS)
        res_cancel = sf.descargar_por_mi(
            nube2, marcar=marcar_fake,
            attrs_func=lambda path: estado_attrs.get(Path(path), 0),
            dormir=lambda _s: None, cancelado=lambda: True)
        check("cancelar espera devuelve faltan sin bloquear",
              res_cancel["estado"] == "cancelado"
              and res_cancel["cancelado"]
              and res_cancel["faltan"] == [nube2 / "a.jpg"])
        check("resumen cancelado ofrece seguir",
              "seguir con las ya" in sf.resumen_descarga(res_cancel))

        # Si no se puede marcar nada, vuelve enseguida sin esperar.
        res_fallo = sf.descargar_por_mi(
            nube2, marcar=lambda path, recursivo=False: (False, "no"),
            attrs_func=lambda path: estado_attrs.get(Path(path), 0),
            dormir=lambda _s: (_ for _ in ()).throw(
                AssertionError("no debe esperar")))
        check("si no se puede marcar no espera ni bloquea",
              res_fallo["estado"] == "no_se_pudo_marcar"
              and res_fallo["marcadas"] == 0
              and len(res_fallo["errores"]) >= 1)
        check("resumen fallo al marcar con salida",
              "seguir" in sf.resumen_descarga(res_fallo)
              and "No se ha borrado" in sf.resumen_descarga(res_fallo))

        # Parte que quepa: solo marca lo que cabe, sin raíz recursiva.
        estado_attrs[nube2 / "sub" / "b.mov"] = sf.FILE_ATTRIBUTE_OFFLINE
        marcados.clear()
        estado_parcial = dict(estado_attrs)
        res_parcial = sf.descargar_por_mi(
            nube2, marcar=marcar_fake, limite_bytes=150,
            attrs_func=lambda path: sf.FILE_ATTRIBUTE_PINNED,
            dormir=lambda _s: None)
        check("descarga parcial solo la parte que cabe",
              res_parcial["estado"] == "descargadas_parcial"
              and res_parcial["parcial"]
              and res_parcial["a_descargar"] == 1)
        check("descarga parcial no marca raíz recursiva",
              (nube2, True) not in marcados)
        check("resumen parcial dice cuántas quedan",
              "Quedan 1" in sf.resumen_descarga(res_parcial))

        # Ya descargadas: no marca nada.
        for ruta in list(estado_attrs):
            estado_attrs[ruta] = 0
        marcados.clear()
        res_ya = sf.descargar_por_mi(
            nube2, marcar=marcar_fake,
            attrs_func=lambda path: 0, dormir=lambda _s: None)
        check("ya descargadas no marca nada",
              res_ya["estado"] == "ya_descargadas" and not marcados)
    finally:
        sf.windows_file_attributes = orig_attrs2

    # --- v1.3.1: arranque que no falla en silencio ---
    # Pillow/HEIC y cldapi no se cargan al importar ni al abrir:
    # solo cuando hacen falta o al pulsar «Descargarlas por mí».
    import subprocess
    codigo = (
        "import sys; sys.path.insert(0, r'%s'); import SacarFotos as sf;"
        "assert sf.PIL_OK is None, sf.PIL_OK;"
        "assert 'PIL' not in sys.modules;"
        "assert 'pillow_heif' not in sys.modules;"
        "assert 'ctypes' not in sys.modules;"
        "print('arranque ligero ok')" % str(base))
    r = subprocess.run([sys.executable, "-c", codigo],
                       capture_output=True, text=True)
    check("al importar no se carga Pillow ni HEIC ni ctypes",
          r.returncode == 0 and "arranque ligero" in r.stdout)
    check("cargar_pil carga al usarse y recuerda el resultado",
          sf.cargar_pil() in (True, False)
          and sf.PIL_OK is not None)
    # ultimo_error.txt: se escribe donde se le diga y no lanza.
    carpeta_error = base / "errores"
    carpeta_error.mkdir()
    orig_carpeta = sf._carpeta_del_programa
    try:
        sf._carpeta_del_programa = lambda: carpeta_error
        ruta_error = sf.guardar_ultimo_error("detalle de prueba")
    finally:
        sf._carpeta_del_programa = orig_carpeta
    check("ultimo_error.txt se deja junto al programa",
          ruta_error == str(carpeta_error / "ultimo_error.txt")
          and "detalle de prueba" in
          (carpeta_error / "ultimo_error.txt").read_text(
              encoding="utf-8"))

    # La ventana se enseña antes de tocar carpetas de iCloud o
    # recordadas: eso fue lo que dejó sin abrir la v1.1 en un
    # Windows real (la v1.0, sin esa comprobación, sí abría).
    fuente = (base.parent / "SacarFotos.py")
    texto_main = pathlib.Path(sf.__file__).read_text(encoding="utf-8")
    main_txt = texto_main[texto_main.index("def main():"):]
    check("al arrancar no se prueban carpetas antes de la ventana",
          "cargar_ultimas_carpetas()" not in
          main_txt.split("def buscar_carpetas_en_segundo_plano")[0]
          and "proponer_carpeta_icloud()" not in
          main_txt.split("def buscar_carpetas_en_segundo_plano")[0]
          and main_txt.index("root.update()")
          < main_txt.index("root.after(150, buscar_carpetas"))

    # --- v1.4.1: atasco de iCloud no cuelga la ventana ---
    # Probado en Windows real: «Descárgalas por mí» se quedó en
    # «Mirando qué falta por descargar…» y ni seguir, ni cancelar,
    # ni salir, ni la X cerraban. Ahora va en proceso hijo matable
    # y copiar forzando la descarga se mantiene, que sí descarga.
    import json as _json
    import time as _time
    check("vigilancia sin eventos abandona",
          sf.descarga_atascada(1000, 1000 - sf.SIN_RESPUESTA_SEGUNDOS - 1,
                               1000, "mirando") == "sin_respuesta")
    check("vigilancia con eventos recientes sigue",
          sf.descarga_atascada(1000, 999, 999, "mirando") == "")
    check("vigilancia esperando a la persona no cuenta",
          sf.descarga_atascada(100000, 0, 0,
                               "esperando_respuesta") == "")
    check("vigilancia sin avance en descarga abandona",
          sf.descarga_atascada(
              10000, 9999, 10000 - sf.SIN_AVANCE_SEGUNDOS - 1,
              "esperando_descarga") == "atascado")
    check("resumen sin respuesta con salida",
          "no responde" in sf.resumen_descarga(
              {"estado": "sin_respuesta", "faltan": [],
               "errores": []})
          and "Paso 1" in sf.resumen_descarga(
              {"estado": "sin_respuesta", "faltan": [],
               "errores": []}))
    ya_sep, saltados_sep = sf.separar_sin_descargar(items_nube)
    check("separar sin descargar lista los saltados",
          len(ya_sep) == 1 and len(saltados_sep) == 2
          and all("sin descargar" in e for _p, e in saltados_sep))
    latidos = []
    copia_tmp = base / "copia_trozos.bin"
    sf.copiar_por_trozos(origen / "IMG_0001.JPG", copia_tmp,
                         latido=lambda: latidos.append(1))
    check("copiar por trozos copia y avisa",
          copia_tmp.read_bytes()
          == (origen / "IMG_0001.JPG").read_bytes() and latidos)
    avances_scan = []
    sf.scan(origen, progress=avances_scan.append)
    check("scan avisa según avanza", len(avances_scan) >= 2)

    def leer_eventos(protocolo):
        try:
            return [_json.loads(linea) for linea in
                    (protocolo / "eventos.jsonl").read_text(
                        encoding="utf-8").splitlines() if linea.strip()]
        except Exception:
            return []

    def esperar_evento(protocolo, tipo, segundos=20):
        fin = _time.monotonic() + segundos
        while _time.monotonic() < fin:
            for evento in leer_eventos(protocolo):
                if evento.get("tipo") == tipo:
                    return evento
            _time.sleep(0.1)
        return None

    # Hijo de descarga con carpeta ya descargada: resultado solo.
    proto1 = base / "proto-descarga-ok"
    proc = sf.lanzar_hijo_descarga(origen, [destino], proto1)
    evento = esperar_evento(proto1, "resultado")
    proc.wait(timeout=20)
    check("hijo descarga ya descargadas responde",
          evento is not None
          and evento["resultado"]["estado"] == "ya_descargadas")
    # Hijo de descarga atascado (iCloud que nunca responde):
    # pararlo es al instante, sin esperar a iCloud.
    proto2 = base / "proto-descarga-atasco"
    proc = sf.lanzar_hijo_descarga(origen, [], proto2,
                                   simular_atasco=True)
    check("hijo atascado avisa mirando y se queda",
          esperar_evento(proto2, "mirando") is not None
          and proc.poll() is None)
    t0 = _time.monotonic()
    sf.parar_hijo(proc)
    proc.wait(timeout=10)
    check("parar hijo atascado es al instante",
          _time.monotonic() - t0 < 5 and proc.poll() is not None)
    # Hijo Paso 1 forzando: previo, respuesta y copia hecha.
    origen_hijo = base / "OrigenHijo"
    destino_hijo = base / "DestinoHijo"
    origen_hijo.mkdir()
    jpg_con_exif(origen_hijo / "IMG_0007.JPG")
    proto3 = base / "proto-paso-ok"
    proc = sf.lanzar_hijo_paso(1, origen_hijo, destino_hijo, proto3)
    previo = esperar_evento(proto3, "previo")
    check("hijo paso1 previo con resumen",
          previo is not None and previo["total"] == 1
          and "PASO 1" in previo["resumen"])
    (proto3 / "respuesta.txt").write_text("forzar", encoding="utf-8")
    evento = esperar_evento(proto3, "resultado")
    proc.wait(timeout=20)
    check("hijo paso1 forzando copia y termina",
          evento is not None and evento["estado"] == "terminado"
          and (destino_hijo / "2024" / "2024-05"
               / "IMG_0007.JPG").exists())
    # Hijo Paso 1 atascado copiando un archivo: parar al instante
    # y relanzar saltando ese archivo sigue con el resto.
    proto4 = base / "proto-paso-atasco"
    proc = sf.lanzar_hijo_paso(
        1, origen_hijo, base / "DestinoHijoAtasco", proto4,
        simular_atasco=True)
    esperar_evento(proto4, "previo")
    (proto4 / "respuesta.txt").write_text("forzar", encoding="utf-8")
    progreso = esperar_evento(proto4, "progreso")
    check("hijo paso atascado avisa el archivo y se queda",
          progreso is not None and progreso.get("ruta")
          and proc.poll() is None)
    t0 = _time.monotonic()
    sf.parar_hijo(proc)
    proc.wait(timeout=10)
    check("cancelar paso atascado es al instante",
          _time.monotonic() - t0 < 5 and proc.poll() is not None)
    proto5 = base / "proto-paso-saltando"
    proc = sf.lanzar_hijo_paso(
        1, origen_hijo, destino_hijo, proto5,
        saltar=[origen_hijo / "IMG_0007.JPG"])
    # Al saltar el único archivo queda nada que hacer o previo
    # sin él; en cualquier caso responde y no se cuelga.
    evento = esperar_evento(proto5, "aviso") or esperar_evento(
        proto5, "previo")
    if evento and evento.get("tipo") == "previo":
        (proto5 / "respuesta.txt").write_text(
            "forzar", encoding="utf-8")
        evento = esperar_evento(proto5, "resultado")
    proc.wait(timeout=20)
    check("relanzar saltando el atascado responde",
          evento is not None and proc.poll() is not None)
    # La ventana nunca espera al hijo para salir/continuar/cancelar.
    fuente_v141 = pathlib.Path(sf.__file__).read_text(encoding="utf-8")
    check("salir del asistente no espera a la descarga",
          "Cancelando la espera para salir" not in fuente_v141
          and "salir_pendiente" in fuente_v141)
    check("continuar del asistente no se bloquea descargando",
          'if state["descargando"]:\n                return' not in
          fuente_v141)
    check("paso1 ofrece copiar forzando la descarga",
          "Copiar forzando la descarga" in fuente_v141
          and "Copiar solo las ya descargadas" in fuente_v141)
    check("descarga y paso van en proceso hijo matable",
          "lanzar_hijo_descarga" in fuente_v141
          and "lanzar_hijo_paso" in fuente_v141
          and "parar_hijo" in fuente_v141)

    print(f"\nCarpeta de prueba: {base}")
    if fallos:
        print(f"FALLOS ({len(fallos)}): {fallos}")
        return 1
    print("Todas las pruebas bien.")
    shutil.rmtree(base, ignore_errors=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Pruebas de Sacar fotos de iCloud con archivos ficticios.

Uso: python pruebas.py
Crea una carpeta temporal, monta fotos de mentira y comprueba el
paso 1 (ordenar sin convertir) y el paso 2 (convertir sin borrar).
"""
import os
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

    print(f"\nCarpeta de prueba: {base}")
    if fallos:
        print(f"FALLOS ({len(fallos)}): {fallos}")
        return 1
    print("Todas las pruebas bien.")
    shutil.rmtree(base, ignore_errors=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

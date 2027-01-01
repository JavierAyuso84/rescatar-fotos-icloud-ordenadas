# Sacar fotos de iCloud 1.4.1

Programa sencillo para Windows que saca las fotos y los vídeos de tu carpeta de iCloud, los deja ordenados por fecha en otra carpeta (por ejemplo un disco externo) y convierte las fotos HEIC del iPhone a JPG, que se abren en cualquier sitio.

Pensado para quien no controla mucho de informática: instrucciones básicas en pantalla, botones grandes y dos pasos claros.

**Este programa nunca borra fotos ni vídeos de iCloud ni de la carpeta de origen.** Solo lee y copia.

## Qué hace, en dos pasos

### Paso 1: Guardar ordenadas

Eliges la carpeta de iCloud (origen) y la carpeta de destino. Copia fotos **y vídeos** tal cual, sin convertir nada, ordenados por año y mes de captura:

```text
2024/2024-05/
2024/2024-06/
Sin fecha/
```

Lo que no tenga fecha de captura va a `Sin fecha`. Los vídeos quedan ordenados por fecha junto a las fotos.

Antes de copiar, el programa comprueba si hay fotos o vídeos que solo están en iCloud, sin descargar en este ordenador. No los abre para comprobarlo. Si detecta alguno, te avisa en lenguaje claro, te dice cuántos son y te da salidas en un clic: **«Copiar forzando la descarga»** —al leer cada archivo para copiarlo, Windows/iCloud lo baja en ese momento; puede tardar según tu conexión, el archivo que se atasque se salta tras una espera y queda en la lista final, y «Cancelar» responde siempre— o **«Copiar solo las ya descargadas»** y repetir el Paso 1 cuando las demás estén bajadas. La fecha para ordenar se lee del archivo ya copiado en destino, nunca del marcador de iCloud. Ninguna salida espera a iCloud: cancelar, salir y cerrar la ventana responden al instante aunque iCloud no responda. Antes de copiar comprueba que quepa en el disco.

El programa no puede instalar iCloud, iniciar sesión con tu cuenta de Apple ni activar «Fotos de iCloud» por ti, y nunca te pedirá tu contraseña. Eso se hace en la aplicación iCloud de Windows.

### Paso 2: Convertir a JPG

Sobre la carpeta ya ordenada, crea dentro la carpeta `Convertidas JPG` con todo ordenado igual, pero solo las fotos HEIC/HEIF convertidas a JPG. Las demás fotos se copian tal cual y los vídeos también: **los vídeos no se convierten ni se borran**. Nada del Paso 1 se borra, así que las ordenadas del Paso 1 quedan como copia con los originales tal cual.

Al final, tus fotos y vídeos listos para usar están en `Convertidas JPG`.

Si algo falla, el programa lo salta, sigue con el resto y al final dice cuántos archivos procesó y cuáles fallaron. Puedes repetir un paso cuando quieras: lo ya hecho se salta y no se duplica.

## Descargar el programa ya hecho (.exe)

La forma fácil, sin instalar Python:

1. Entra en la pestaña **Releases** de este repositorio, si hay una versión publicada, y descarga `SacarFotosICloud.exe`.
2. Si aún no hay Release, entra en **Actions**, abre la última ejecución correcta de **Compilar exe** y descarga el artefacto `SacarFotosICloud-exe`. Dentro va el `.exe`. Los artefactos de Actions caducan a los pocos días.
3. Haz doble clic en `SacarFotosICloud.exe`.

Windows puede mostrar un aviso de SmartScreen porque el ejecutable no va firmado digitalmente. Es normal en programas pequeños sin firma: pulsa **Más información** y después **Ejecutar de todas formas** solo si lo has descargado de este repositorio y te fías.

## Antes de empezar: preparar iCloud en Windows

Haz esto una sola vez, con calma y con internet:

1. Abre Microsoft Store, busca «iCloud» e instálalo. Es la aplicación oficial de Apple para Windows.
2. Abre iCloud e inicia sesión con la misma cuenta de Apple que usas en el iPhone.
3. Activa «Fotos de iCloud». Si te deja elegir carpeta, deja la que propone o elige una con espacio libre suficiente.
4. Espera a que descargue todas las fotos y vídeos. Puede tardar mucho si tienes muchos: déjalo trabajando, con el ordenador enchufado y sin cerrar iCloud.
5. Conecta el disco externo antes de usar este programa y no lo desconectes mientras copia.

Necesitas espacio en el destino para las fotos ordenadas y otro tanto para las convertidas: en total, más o menos el doble de lo que ocupen tus fotos.

### Comprobar que las fotos están descargadas de verdad

Esto es importante: a veces Windows solo muestra marcadores, como accesos directos a la nube, y la foto de verdad no está en el ordenador. Si copias así, puede tardar muchísimo o fallar.

- Abre el Explorador de archivos y entra en la carpeta de fotos de iCloud. La ruta habitual es `C:\Users\tu-nombre\Pictures\iCloud Photos\Downloads`. En español puede verse como `Imágenes\iCloud Photos\Downloads`.
- Mira los iconitos: una nube vacía o de contorno suele significar «solo está en la nube». Una marca verde o un círculo verde lleno suele significar «ya está descargado en este ordenador». El dibujo exacto puede variar según la versión de Windows.
- No hace falta descargarlos antes a mano: el Paso 1 copia forzando la descarga de lo que falte al leer cada archivo para copiarlo.
- El programa solo se cerciora de tres cosas: iCloud descargado, sincronizado con sesión iniciada y «Fotos de iCloud» activado, y carpeta origen seleccionada.
- Una prueba sencilla: desconecta el wifi un momento y abre unas cuantas fotos y vídeos de la carpeta. Si se abren bien, están descargados. Vuelve a conectar el wifi después.

Si no ves la carpeta de iCloud, revisa que iCloud esté instalado desde Microsoft Store, que hayas iniciado sesión con la misma cuenta del iPhone, que «Fotos de iCloud» esté activado y que haya espacio libre en el disco. La primera vez tarda en crear la carpeta y empezar a descargar.

Mientras este programa copia, no cierres iCloud, no cierres sesión y no desconectes el disco externo. Y ojo: este programa no borra nada de iCloud, pero borrar tú después fotos dentro de la carpeta de iCloud sí podría borrarlas también de la nube, porque esa carpeta se sincroniza. **Haz copia y comprueba que está bien antes de borrar nada a mano.**

## Cómo se usa

Al abrir sale un asistente corto, una cosa por ventana:

1. Primera ventana: te pregunta si ya has descargado iCloud, iniciado sesión con tu cuenta y activado «Fotos de iCloud» (en iCloud, activa «Fotos de iCloud» para que bajen tus fotos a este ordenador). Si no, pulsa «Abrir Microsoft Store», hazlo y vuelve. Cuando esté, «Ya lo he hecho, continuar». «Salir del programa» no toca nada. Nunca te pedirá tu contraseña.
2. Segunda ventana: tu carpeta de iCloud, ya puesta si el programa la detecta o la recuerda; solo elige otra si no es esa. Marca «No volver a mostrar el asistente» si quieres entrar directo la próxima vez; puedes repetirlo con el botón «Asistente» de la ventana principal. Después, «Ya lo he hecho, continuar».
3. Ventana principal: elige la carpeta de destino, por ejemplo en un disco externo, y pulsa «Paso 1: Guardar ordenadas». Te dice cuántas fotos y vídeos hay, cuánto ocupan y dónde van a ir. Si estás de acuerdo, acepta y espera a que termine.
4. Pulsa «Paso 2: Convertir a JPG» y espera a que termine. Crea «Convertidas JPG» con todo ordenado y solo las HEIC convertidas; los vídeos se copian tal cual.

## Ejecutar desde el código

Si prefieres no usar el `.exe`:

- Haz doble clic en `Iniciar.bat`. La primera vez prepara Python y dos piezas llamadas Pillow y pillow-heif. Puede tardar unos minutos y necesita internet solo esa primera vez. Después abre directamente.
- O con Python 3.12 de 64 bits ya instalado:

```bat
pip install -r requirements.txt
python SacarFotos.py
```

Para crear tu propio ejecutable en Windows, haz doble clic en `Crear_EXE.bat`. Deja el resultado en `dist\SacarFotosICloud`; conserva toda esa carpeta y abre `SacarFotosICloud.exe` de dentro.

## Pruebas

```bat
python pruebas.py
```

Crea archivos ficticios en una carpeta temporal y comprueba el Paso 1 (ordenar sin convertir) y el Paso 2 (convertir sin borrar).

## Avisos

- Programa gratuito y sin garantías. Úsalo bajo tu responsabilidad.
- No borra nada de iCloud ni del origen, pero **haz copia y comprueba el resultado antes de borrar nada a mano**, sobre todo dentro de la carpeta sincronizada de iCloud.
- El ejecutable no va firmado, así que Windows SmartScreen puede avisar la primera vez.

## Licencia

Aún sin licencia elegida. Hasta que se añada una, el código se puede ver y descargar para uso personal, pero no se concede permiso expreso para redistribuirlo o reutilizarlo en otros proyectos. Licencia propuesta pendiente de decisión: MIT.

Si el programa no se abre: espera unos segundos la primera vez (Windows lo revisa), y si sale el aviso de Windows pulsa «Más información» y «Ejecutar de todas formas» solo si lo descargaste de la página oficial del programa. Si aun así no abre, busca ultimo_error.txt en la misma carpeta que el programa y pásalo a quien te lo pasó: ahí queda el detalle. No se toca ninguna foto.

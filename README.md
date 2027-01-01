# Sacar fotos de iCloud 1.3.1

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

Antes de copiar, el programa comprueba si hay fotos o vídeos que solo están en iCloud, sin descargar en este ordenador. No los abre para comprobarlo, así no fuerza una descarga masiva. Si detecta alguno, te avisa en lenguaje claro, te dice cuántos son y te da salidas en un clic. La fácil es **«Descargarlas por mí»**: el programa marca él mismo «Mantener siempre en este dispositivo» en la carpeta y en todo lo que hay dentro y espera a que iCloud descargue, diciéndote cuántas quedan. Es **opcional, nunca obligatorio**: si se atasca o no funciona en tu ordenador, puedes pulsar «Seguir con las que ya están» o «Cancelar espera» y el Paso 1 sigue pudiendo hacerse. También puedes abrir la carpeta de iCloud para marcarlo a mano, seguir igualmente sabiendo que Windows/iCloud intentará descargarlos al copiar y puede tardar o fallar en alguno, o cancelar sin tocar nada. Los que fallen se saltan y quedan en la lista final. Antes de descargar, el programa comprueba que quepa en el disco; si no cabe todo, te lo dice y te ofrece descargar solo una parte que quepa, seguir con las ya descargadas o cancelar.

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
- Para descargarlos sin pelearte con el Explorador: entra en el programa y pulsa el botón opcional **«Descargarlas por mí»**. El programa marca «Mantener siempre en este dispositivo» por ti y espera a que iCloud baje las fotos, con progreso y salidas para seguir con las ya descargadas o cancelar la espera si se atasca.
- O a mano: selecciona las fotos y vídeos (puedes pulsar Ctrl+E para seleccionar todo), haz clic derecho y pulsa **«Mantener siempre en este dispositivo»** o **«Descargar ahora»**. El texto exacto puede variar. Espera a que termine antes de usar este programa.
- Una prueba sencilla: desconecta el wifi un momento y abre unas cuantas fotos y vídeos de la carpeta. Si se abren bien, están descargados. Vuelve a conectar el wifi después.

Si no ves la carpeta de iCloud, revisa que iCloud esté instalado desde Microsoft Store, que hayas iniciado sesión con la misma cuenta del iPhone, que «Fotos de iCloud» esté activado y que haya espacio libre en el disco. La primera vez tarda en crear la carpeta y empezar a descargar.

Mientras este programa copia, no cierres iCloud, no cierres sesión y no desconectes el disco externo. Y ojo: este programa no borra nada de iCloud, pero borrar tú después fotos dentro de la carpeta de iCloud sí podría borrarlas también de la nube, porque esa carpeta se sincroniza. **Haz copia y comprueba que está bien antes de borrar nada a mano.**

## Cómo se usa

Al abrir el programa sale una primera pantalla de preparación: te recuerda descargar iCloud desde Microsoft Store, iniciar sesión con la misma cuenta de Apple del iPhone, activar «Fotos de iCloud», esperar a que descargue y conectar el disco externo. Solo pulsa «Ya lo he hecho, aceptar y entrar» cuando lo hayas hecho. Tiene botones para abrir Microsoft Store y la carpeta de iCloud. Si ya lo tienes hecho, marca «Ya lo tengo hecho, no volver a mostrar esta pantalla» y no saldrá más; puedes volver a verla cuando quieras con el botón «Preparación iCloud» de la ventana principal. Si ya tienes tus fotos en una carpeta, pulsa «Entrar igualmente» y elígela a mano como origen: la pantalla solo guía y nunca bloquea el Paso 1. Salir ahora en esa pantalla no toca nada. El programa nunca te pedirá tu contraseña de Apple.

1. Pulsa «1. Elegir carpeta de iCloud (origen)» y elige la carpeta donde están las fotos. Si encuentra tu carpeta habitual de iCloud, ya vendrá puesta; y recuerda las últimas carpetas que elegiste para la próxima vez. Con el botón «Abrir carpeta de iCloud» la abres en el Explorador cuando quieras.
2. Pulsa «2. Elegir carpeta de destino» y elige la carpeta del disco externo donde quieres guardarlas.
3. Si quieres, pulsa antes el botón opcional «Descargarlas por mí» para que el programa marque «Mantener siempre en este dispositivo» y espere a que iCloud descargue las fotos a este ordenador. No es obligatorio: si se atasca, sigue con las que ya están.
4. Pulsa «Paso 1: Guardar ordenadas». Te dice cuántas fotos y vídeos hay, cuánto ocupan y dónde van a ir. Si estás de acuerdo, acepta y espera a que termine.
5. Pulsa «Paso 2: Convertir a JPG» y espera a que termine.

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

# Manual de uso: plugin "Punto a Polígono" para QGIS

A partir de **un punto dentro de cada chacra**, dibuja el **polígono del lote** con la serie temporal de NDVI de Sentinel-2 en Google Earth Engine. Además calcula las hectáreas, las compara con las declaradas (si las hay) y agrega la **lluvia** y la **temperatura** de la temporada. Opcionalmente, **afina el borde a 2,5 m** con SEN2SR (sección 3.3).

---

## 1. Instalación (una vez por PC)

### 1.1 Requisitos de la PC
1. **QGIS 3.28 o posterior** (también QGIS 4). Probado en 3.28 y 3.44.
2. **Python con la librería `earthengine-api`**, aparte del Python de QGIS (paso a paso en 1.2).
3. **Un proyecto de Google Earth Engine** al que tu cuenta de Google tenga acceso (paso a paso en 1.2).
4. **Salida a internet hacia Google** (`*.googleapis.com`): directa o por el proxy de la red.

### 1.2 Paso a paso: Python y Earth Engine
Se hace **una sola vez por PC** y lleva unos 15 minutos. Los comandos se escriben en el **Símbolo del sistema**: tecla Windows, escribir `cmd` y Enter. En cada comando, copiá la línea entera y apretá Enter.

**Paso 1. Instalar Python** (si ya está instalado, saltear)
1. Entrar a **python.org/downloads** y bajar el instalador de Windows (botón *Download Python 3.x*).
2. Abrirlo, tildar **"Add python.exe to PATH"** y tocar **Install Now**. No hace falta ser administrador.
3. Para comprobar, en el Símbolo del sistema:
   - `py --version` tiene que mostrar algo como `Python 3.12.x`.

**Paso 2. Crear el entorno "gee" e instalar earthengine-api**
1. Si la red usa **proxy**, primero avisarle a Python (cambiar por el proxy de tu red; si no hay proxy, saltear):
   - `set HTTPS_PROXY=http://proxy.empresa:8080`
   - `set HTTP_PROXY=http://proxy.empresa:8080`
2. Crear el entorno, que es una carpeta con un Python propio para Earth Engine:
   - `py -m venv %USERPROFILE%\.venvs\gee`
3. Instalar las librerías (tarda 1 o 2 minutos):
   - `%USERPROFILE%\.venvs\gee\Scripts\python -m pip install earthengine-api requests pip-system-certs`
   - `pip-system-certs` hace que Python use los certificados de Windows; hace falta si el proxy inspecciona SSL.
4. Queda instalado en `C:\Users\<tu usuario>\.venvs\gee\Scripts\python.exe`. Esa es la ruta que se pone en *Configurar* (1.4).

**Paso 3. Conseguir el proyecto de Earth Engine**

Earth Engine trabaja dentro de un **proyecto de Google Cloud**. Hay dos caminos:
- **Usar un proyecto que ya existe** (por ejemplo, el de tu equipo): pedirle al dueño que te agregue en **console.cloud.google.com → IAM y administración → IAM → Otorgar acceso**, con tu mail de Google y los roles **"Earth Engine Resource Writer"** y **"Service Usage Consumer"**. Después pedile el **ID del proyecto**.
- **Crear uno propio:**
  1. Entrar a **code.earthengine.google.com/register** con tu cuenta de Google.
  2. Elegir el tipo de uso. El uso no comercial (investigación, educación, gobierno, ONG) es gratis; el comercial requiere una cuenta paga.
  3. Elegir **"Create a new Google Cloud Project"**. Te propone un ID como `ee-tuusuario`; aceptarlo o cambiarlo.
  4. Terminar el registro. Earth Engine queda habilitado en ese proyecto.

**Dónde ver el ID del proyecto:** en **console.cloud.google.com**, en el selector de proyecto de arriba a la izquierda. Usar la columna **ID** (por ejemplo `ee-tuusuario` o `mi-proyecto-123456`), **no el nombre**.

**Paso 4. Autenticarse** (vincular la PC con tu cuenta de Google)
1. En el Símbolo del sistema (si hay proxy, repetir antes los dos `set` del paso 2):
   - `%USERPROFILE%\.venvs\gee\Scripts\earthengine authenticate`
2. Se abre el navegador: elegir la cuenta de Google que tiene acceso al proyecto y aceptar los permisos.
3. Cuando el navegador dice que terminó, cerrar la pestaña. En el Símbolo del sistema aparece *Successfully saved authorization token*.
4. Si el navegador no se abre, copiar el enlace que aparece en el Símbolo del sistema y pegarlo en el navegador.

La autenticación dura mucho tiempo. Si un día Earth Engine dice que las credenciales vencieron, repetir solo el paso 4.

**Paso 5 (opcional). Instalar SEN2SR, para afinar el borde a 2,5 m**

Solo hace falta para usar la opción *Afinar el borde con SEN2SR* (sección 3.3). Sin esto, el resto del plugin funciona igual. Ocupa unos 600 MB y no necesita placa de video (GPU).
1. Si hay proxy, repetir los dos `set` del paso 2.
2. Instalar **PyTorch** en su versión para CPU (tarda unos minutos):
   - `%USERPROFILE%\.venvs\gee\Scripts\python -m pip install torch --index-url https://download.pytorch.org/whl/cpu`
3. Instalar **SEN2SR** y **mlstac**:
   - `%USERPROFILE%\.venvs\gee\Scripts\python -m pip install sen2sr mlstac`
   - El plugin se probó con `sen2sr` 0.8.5. Si una versión más nueva da problemas, instalar esa: `... pip install sen2sr==0.8.5 mlstac`.
4. El modelo (unos 10 MB) **se baja solo** de Hugging Face (`huggingface.co`) la primera vez que se usa, a la carpeta indicada en *Configurar*. Si varias PCs lo usan, conviene ponerlo en una carpeta compartida de la red: se baja una vez y lo usan todas.

### 1.3 Instalar el plugin
1. En QGIS: **Complementos → Administrar e instalar complementos → Todos**, buscar **"Punto a Polígono"** e instalar.
   - Mientras sea experimental: en *Configuración*, tildar **"Mostrar también los complementos experimentales"**.
   - También se puede instalar el `.zip` de la sección **Releases** del repositorio con *Instalar desde ZIP*.
2. Aparece el menú **Complementos → Punto a polígono** y, en la Caja de herramientas de Procesos, el grupo **Punto a polígono**.

### 1.4 Configurar (una vez por PC)
**Complementos → Punto a polígono → Configurar (una vez por PC)…**

| Parámetro | Qué poner |
|---|---|
| Python con earthengine-api | `C:\Users\<tu usuario>\.venvs\gee\Scripts\python.exe` (paso 2 de 1.2) |
| Proyecto de Google Cloud | el **ID** del proyecto de Earth Engine (paso 3 de 1.2) |
| Proxy | el de la red, ej. `http://proxy.empresa:8080`. Vacío si no hay |
| Carpeta de trabajo | dónde se guardan resultados y rásters |
| Carpeta del modelo SEN2SRLite (opcional) | dónde se guarda el modelo de SEN2SR (paso 5 de 1.2). Por defecto, `modelos\SEN2SRLite` dentro de la carpeta de trabajo |

Al ejecutarlo, **prueba la conexión con Earth Engine**. Si en el registro aparece **"Earth Engine OK"**, está todo listo. Si falla, ver la sección 4. También dice si SEN2SR está instalado (**"SEN2SR OK"**); si no lo está, es solo un aviso.

---

## 2. Uso

1. Tener en el mapa una **capa de puntos**, uno dentro de cada chacra, con un **campo identificador único**. Puede venir de un CSV (*Capa → Añadir capa → Añadir capa de texto delimitado*), de un GPS o dibujada a mano. Cualquier sistema de coordenadas.
2. **Complementos → Punto a polígono → Ejecutar el modelo punto → polígono…**
3. Completar:

| Parámetro | Qué poner | Ejemplo |
|---|---|---|
| **Puntos** | la capa de puntos | |
| **Campo identificador** | el campo que identifica cada punto | `id`, `chacra` |
| **Campo de hectáreas declaradas** (opcional) | si lo hay, para comparar | `ha` |
| **Inicio / Fin de la temporada** | tienen que cubrir el ciclo del cultivo | invierno: 1/5 → 31/12 · verano: 1/10 → 31/5 |
| **Afinar el borde con SEN2SR** (opcional) | tildar para correr el borde a 2,5 m (sección 3.3). Requiere el paso 5 de 1.2 | apagado |
| *Avanzados* | umbral (0,15), tolerancia (20 %), radio (3000 m), huecos (5 ha), franja del afinado (20 m) | dejar los valores por defecto |

4. **Ejecutar.** Cada punto tarda de 20 a 40 segundos en Earth Engine; la lluvia y la temperatura, de 10 a 30 segundos más en total; los rásters, de 30 a 90 segundos. El afinado con SEN2SR suma de 10 a 60 segundos por chacra, según su tamaño.

### Qué genera

| Capa | Qué es | Cómo se ve |
|---|---|---|
| **`poligonos`** | **El resultado final:** un polígono por punto, con los huecos chicos rellenados, `area_ha`, la comparación con lo declarado (`ha_declaradas`, `dif_pct`, `control`, `motivo`) y la lluvia y temperatura | contorno verde (OK), rojo (REVISAR) o gris (SIN DATO), con etiqueta |
| **`segmentacion`** | El polígono "crudo" que devuelve Earth Engine, antes de rellenar huecos. Sirve para ver qué partes de la chacra se comportaron distinto del punto | punteado celeste |
| Zonas de búsqueda | El círculo donde buscó Earth Engine (solo control) | apagada |
| Grupo **Sentinel-2 (GEE)** | Falso color R:B08 G:B11 B:B02 (prendido), color real, NDVI por período y distancia de cada punto (apagados) | al fondo |
| Grupo **Lluvia y temperatura (GEE)** | Lluvia acumulada (CHIRPS), temperatura de superficie (Landsat) y de piel (ERA5-Land) de la zona | apagados, al fondo |

**Archivos en la carpeta de trabajo:** `punto_a_poligono.gpkg` (se reemplaza en cada corrida: para conservar una, cambiá el nombre de la salida) y `rasters\rasters_<fecha>.gpkg`. Con el afinado, además, `rasters\sen2sr\<id>_color_2_5m.tif` y `<id>_ndvi_2_5m.tif`: la imagen de 2,5 m de cada chacra, que se puede abrir para mirar el borde.

Con el afinado, `segmentacion` sigue siendo el polígono de 10 m de Earth Engine, y `poligonos` tiene el borde afinado.

---

## 3. Cómo leer el resultado

### 3.1 Control (si se eligió el campo de hectáreas)
- **REVISAR**: la diferencia entre las hectáreas estimadas y las declaradas supera la **tolerancia** (20 %). La columna `motivo` lo dice, por ejemplo `ha -43 %`.
- **OK**: dentro de la tolerancia. **SIN DATO**: no hay hectáreas declaradas.

| Situación | Posible causa | Qué hacer |
|---|---|---|
| Estimado **menor** | parte de la chacra se comporta distinto (daño, encharcamiento, resiembra) | mirar en el falso color y en el NDVI qué zona quedó afuera |
| Estimado **mayor** | el polígono se pasó a una chacra vecina con el mismo cultivo y la misma siembra | volver a correr con umbral 0,12 |
| "No se encontró chacra conectada al punto" | el punto cae en un camino, un monte o un borde | mover el punto adentro del cultivo |

### 3.2 Lluvia y temperatura

| Campo | Qué es | Fuente y resolución |
|---|---|---|
| `precip_acum_mm` | lluvia **acumulada** del período (mm) | CHIRPS v3 diario, ~5,5 km |
| `precip_media_mm_dia` | lluvia **promedio diaria** (mm/día) | CHIRPS v3 |
| `precip_dias`, `precip_hasta` | días con dato y hasta qué fecha (CHIRPS sale con ~3 semanas de atraso) | CHIRPS v3 |
| `lst_media_c`, `lst_max_c`, `lst_min_c` | **temperatura de superficie** (°C) de las escenas sin nubes | Landsat 8/9 C2 L2, ST_B10, **30 m** |
| `lst_escenas` | cantidad de escenas Landsat sin nubes | Landsat 8/9 |
| `era5_piel_media_c`, `era5_piel_max_c` | temperatura de piel (superficie del suelo o del cultivo): media y máxima del período (°C) | ERA5-Land diario, ~11 km |
| `era5_suelo_media_c` | temperatura del suelo de 0 a 7 cm (°C) | ERA5-Land |

- **Landsat** tiene el detalle espacial (30 m) pero solo cuenta las pasadas sin nubes, de día.
- **ERA5-Land** es continua (todos los días) pero con píxel de ~11 km: chacras cercanas dan el mismo valor.
- **CHIRPS** combina satélite y pluviómetros, con píxel de ~5,5 km: no ve una tormenta muy localizada.

### 3.3 Afinado del borde con SEN2SR (2,5 m) y control de NDVI

**Para qué sirve.** El polígono de Earth Engine se arma con píxeles de 10 m, así que el borde queda "en escalera" y puede errar hasta unos 10 m. En una chacra de 50 ha, 5 m de error en todo el borde son varias hectáreas. El afinado corre el borde a la posición real del cambio de cultivo, con una imagen de **2,5 m**.

**Qué es SEN2SR.** Es un modelo de *superresolución* de la ESA (proyecto OpenSR; Aybar et al., 2026): una red neuronal que lleva las 10 bandas de Sentinel-2 de 10 m a 2,5 m. Está entrenada con imágenes de alta resolución y con una restricción: la imagen de 2,5 m, promediada de vuelta a 10 m, tiene que dar la imagen original. Por eso reparte mejor el detalle dentro de cada píxel pero no inventa cosas que contradigan lo que se ve a 10 m. Igual, **el detalle de 2,5 m es una estimación**: sirve para **dibujar** la chacra, no para evaluar el cultivo (daños, rendimiento). Esas evaluaciones se hacen con las imágenes originales de 10 m.

**Cómo trabaja, chacra por chacra:**
1. **Elige la imagen.** Entre las imágenes de la temporada despejadas en todo el recorte (Cloud Score+), elige la de **mayor contraste de NDVI** entre la chacra y lo que la rodea: la fecha en que mejor se ve el borde (por ejemplo, el suelo recién sembrado contra el campo natural).
2. **La lleva a 2,5 m** con SEN2SRLite, en la PC (sin GPU).
3. **Corre el borde.** Toma el NDVI del interior de la chacra y el del entorno, y usa el punto medio como umbral. En una **franja de ±20 m** alrededor del borde de 10 m, cada píxel de 2,5 m queda adentro si se parece más al interior. **El borde nunca se mueve más que la franja**: el afinado no puede cambiar de chacra ni sumar otra.

**Cuándo NO afina** (queda el polígono de 10 m, con `afinado` = NO y el motivo en `afinado_motivo`):
- no hay ninguna imagen despejada en todo el recorte en la temporada;
- el NDVI de adentro y de afuera difieren menos de 0,08 (no hay un borde visible, por ejemplo dos chacras vecinas con el mismo cultivo);
- el **control de NDVI** da REVISAR;
- el área cambiaría más de 30 %;
- la chacra mide más de 5 km de lado.

**Control de NDVI.** Comprueba que SEN2SR no alteró la información de la imagen:

| Campo | Qué es | OK si |
|---|---|---|
| `sr_err_ndvi` | error medio del NDVI al promediar la imagen de 2,5 m de vuelta a 10 m y compararla con la original | ≤ 0,03 |
| `ndvi_10m` | NDVI medio de la chacra en la imagen original de 10 m | |
| `ndvi_2_5m` | NDVI medio de la misma chacra en la imagen de 2,5 m | diferencia con `ndvi_10m` ≤ 0,03 |
| `sr_err_refl_pct` | error medio de las 10 bandas en el mismo control, en % de la reflectancia | informativo (en las pruebas, 2 a 4 %) |
| **`sr_control`** | **OK** si se cumplen las dos condiciones; si no, **REVISAR** y no se afina | |

**Otros campos:** `area_ha_10m` (área del polígono de 10 m, para comparar con `area_ha`), `sr_fecha` (fecha de la imagen usada) y `sr_contraste` (diferencia de NDVI entre la chacra y su entorno en esa fecha).

**Prueba.** Con 4 chacras dibujadas a mano (Uruguay, invierno 2026), el afinado mejoró la coincidencia con el polígono de referencia (IoU) en las 4: de 0,66 a 0,69, de 0,88 a 0,91, de 0,90 a 0,93 y de 0,55 a 0,57. El control de NDVI dio OK en todas (error ≤ 0,003).

### 3.4 Conceptos
- **Cómo se dibuja la chacra:** para cada píxel de 10 m se arma la **historia de NDVI** de la temporada (un valor por mes). El polígono es el conjunto de píxeles **conectados al punto** que tuvieron **la misma historia** que el punto: la misma siembra y el mismo crecimiento.
- **Umbral:** cuánto se le perdona a un píxel que no sea idéntico al punto. Si el polígono queda chico, subilo de a 0,02; si se pasa a la chacra vecina, bajalo. Por encima de 0,20 suele desbordarse.
- **Zona de búsqueda:** círculo alrededor del punto que le dice a Earth Engine **dónde buscar**. No define la chacra: el borde lo decide la historia de NDVI.
- **Falso color R:B08 G:B11 B:B02:** rojo o naranja = cultivo vigoroso; verde o amarillo = suelo, rastrojo o campo natural; negro = agua.

---

## 4. Si algo falla
| Mensaje | Solución |
|---|---|
| "No encuentro el Python de Earth Engine" | correr *Configurar* y poner la ruta correcta |
| `py` o `python` "no se reconoce como un comando" | Python no está instalado o no se tildó *Add python.exe to PATH*: reinstalar (paso 1 de 1.2) |
| Al hacer `pip install`: error de conexión o de certificado | falta el proxy: hacer los dos `set` del paso 2 de 1.2 en la misma ventana y repetir |
| *Configurar* falla con "Not signed up for Earth Engine" o "project … not registered" | el proyecto no tiene Earth Engine habilitado: registrarlo en code.earthengine.google.com/register (paso 3 de 1.2) |
| *Configurar* falla con "Permission denied" o "Caller does not have required permission" | tu cuenta no tiene acceso a ese proyecto: pedir los roles del paso 3 de 1.2, o revisar que pusiste el **ID** y no el nombre |
| *Configurar* falla con "credentials" o "Please authorize access" | falta autenticarse o venció: repetir el paso 4 de 1.2 |
| "Falló la segmentación en Earth Engine" | ver el registro. Causas habituales: sin internet o proxy mal configurado, `earthengine authenticate` vencido, cuenta sin acceso al proyecto |
| "Las zonas de búsqueda no tienen el campo…" | el campo identificador tiene que existir en los puntos |
| "Falló SEN2SR" / "No module named torch" (o `sen2sr`, `mlstac`) | falta el paso 5 de 1.2, o se instaló en otro Python. Instalarlo en el mismo Python que tiene earthengine-api, o destildar *Afinar el borde* |
| SEN2SR no puede bajar el modelo (error de conexión con huggingface.co) | revisar el proxy en *Configurar*. Si la red bloquea huggingface.co, bajar el modelo desde otra red (o copiarlo de otra PC) a la carpeta del modelo |
| `afinado` = NO en muchas chacras | ver `afinado_motivo`. Lo habitual: "sin contraste en el borde" (vecinas con el mismo cultivo) o "ninguna imagen despejada" (temporada muy nublada o muy corta) |

## 5. Fuentes de datos y software

**Datos** (todos se procesan en Google Earth Engine, con la cuenta y el proyecto de cada usuario):
- **NDVI, falso color y afinado:** Sentinel-2 MSI Level-2A armonizado (`COPERNICUS/S2_SR_HARMONIZED`). Contiene datos modificados de Copernicus Sentinel (ESA/Comisión Europea).
- **Máscara de nubes:** Cloud Score+ (`GOOGLE/CLOUD_SCORE_PLUS/V1/S2_HARMONIZED`). Pasquarella, V. J., Brown, C. F., Czerwinski, W. y Rucklidge, W. J. (2023). Comprehensive quality assessment of optical satellite imagery using weakly supervised video learning. *Proceedings of the IEEE/CVF Conference on Computer Vision and Pattern Recognition Workshops (EarthVision)*, 2125–2135.
- **Temperatura de superficie:** Landsat 8 y 9 Collection 2 Level-2, banda ST_B10 (`LANDSAT/LC08/C02/T1_L2`, `LANDSAT/LC09/C02/T1_L2`). Cortesía del U.S. Geological Survey.
- **Lluvia:** CHIRPS v3 diario (`UCSB-CHC/CHIRPS/V3/DAILY_SAT`), Climate Hazards Center, UC Santa Barbara. Funk, C. et al. (2015). The climate hazards infrared precipitation with stations—a new environmental record for monitoring extremes. *Scientific Data* 2, 150066. https://doi.org/10.1038/sdata.2015.66
- **Temperatura de piel y suelo:** ERA5-Land diario (`ECMWF/ERA5_LAND/DAILY_AGGR`), Copernicus Climate Change Service / ECMWF. Muñoz-Sabater, J. et al. (2021). ERA5-Land: a state-of-the-art global reanalysis dataset for land applications. *Earth System Science Data* 13, 4349–4383. https://doi.org/10.5194/essd-13-4349-2021

**Procesamiento y modelos:**
- **Google Earth Engine.** Gorelick, N., Hancher, M., Dixon, M., Ilyushchenko, S., Thau, D. y Moore, R. (2017). Google Earth Engine: Planetary-scale geospatial analysis for everyone. *Remote Sensing of Environment* 202, 18–27. https://doi.org/10.1016/j.rse.2017.06.031
- **SEN2SR** (afinado a 2,5 m; modelo SEN2SRLite). Aybar, C., Contreras, J., Donike, S., Portalés-Julià, E., Mateo-García, G. y Gómez-Chova, L. (2026). A radiometrically and spatially consistent super-resolution framework for Sentinel-2. *Remote Sensing of Environment* 334, 115222. https://doi.org/10.1016/j.rse.2025.115222. Proyecto ESA OpenSR. Código: paquete `sen2sr` versión 0.8.5 (https://github.com/ESAOpenSR/sen2sr, https://pypi.org/project/sen2sr/0.8.5/); modelo: SEN2SRLite (https://huggingface.co/tacofoundation/SEN2SR). Código y pesos con licencia CC0-1.0. Probado con `sen2sr` 0.8.5, `mlstac` 0.4.9 y PyTorch 2.15 (CPU).
- **PyTorch** (licencia BSD) y **mlstac** (carga del modelo), en el Python externo.

## 6. Proponer cambios
Los cambios se proponen con un **pull request** en el repositorio de GitHub (`github.com/gingerheart86/point-to-polygon`); los problemas, en *Issues*. Licencia: GPL-2.0 o posterior.

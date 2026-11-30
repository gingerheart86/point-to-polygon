# Punto a Polígono: delimitar chacras a partir de un punto

> **English summary.** QGIS plugin that draws the boundary of a crop field from a single point inside it, using the Sentinel-2 NDVI time series in Google Earth Engine (connected pixels that share the point's NDVI history). It also computes the area, compares it with a declared area (OK / REVISAR) and adds season rainfall (CHIRPS v3) and temperature (Landsat 8/9 surface temperature, ERA5-Land). Optionally, it refines the boundary at 2.5 m with SEN2SR super-resolution (ESA OpenSR), with an NDVI consistency check. Requires an external Python with `earthengine-api` and a Google Cloud project with Earth Engine enabled. Interface and manual in Spanish; developed and tested in Uruguay. Licensed under GPL-2.0-or-later.

Plugin de QGIS + Google Earth Engine que, a partir de **un punto georreferenciado dentro de una chacra**, genera automáticamente el **polígono de la chacra** con la serie temporal de NDVI de Sentinel-2. Además calcula hectáreas, las compara con las declaradas y agrega **lluvia** (CHIRPS v3) y **temperatura** (Landsat 8/9, ERA5-Land) de la temporada.

Sirve en cualquier caso en que se conozca solo la ubicación aproximada de un cultivo y haga falta su contorno. Desarrollado y probado en Uruguay.

- 📦 **Instalar:** en QGIS, *Complementos → Administrar e instalar complementos*, buscar **"Punto a Polígono"** (por ahora es experimental: tildar *Mostrar también los complementos experimentales*). O bajar el `.zip` de [Releases](../../releases) e *Instalar desde ZIP*.
- 📖 **Manual:** [`punto_a_poligono/MANUAL.md`](punto_a_poligono/MANUAL.md) ([PDF](punto_a_poligono/MANUAL.pdf)).
- 🧭 **¿Primera vez?** [Cómo funciona, explicado para principiantes](docs/como_funciona.md).
- 🐞 **Problemas y sugerencias:** [Issues](../../issues). **Cambios:** por pull request.

## Método

```
Puntos (uno dentro de cada chacra)
        │
        ▼
Círculo alrededor del punto (radio ajustable, 3 km)      ← zona de búsqueda
        │
        ▼
Segmentación Sentinel-2 en GEE desde el punto            ← borde de la chacra sembrado
        │
        ▼
(opcional) Afinado del borde a 2,5 m con SEN2SR          ← borde ±20 m, con control de NDVI
        │
        ▼
Polígono de la chacra + hectáreas + lluvia y temperatura (GeoPackage)
```

- **La zona de búsqueda solo limita dónde mira Earth Engine.** El borde de la chacra lo define la serie temporal de NDVI: se juntan los píxeles conectados al punto que tuvieron la misma historia de NDVI. Ver [BITACORA.md](BITACORA.md).
- **Validación:** se comparó el polígono automático con polígonos dibujados a mano (IoU de 0,54 a 0,91 en la primera prueba).
- **Afinado opcional con SEN2SR:** se elige la imagen despejada de la temporada con mayor contraste de NDVI entre la chacra y su entorno, se lleva de 10 m a 2,5 m con SEN2SRLite (en la CPU) y el borde se corre, como mucho ±20 m, a la posición del cambio de NDVI. Un control comprueba que la imagen de 2,5 m conserva el NDVI de la original. Sirve para **dibujar** la chacra, no para evaluar el cultivo. En las mismas 4 chacras de prueba, el IoU mejoró en todas (por ejemplo, de 0,88 a 0,91). Ver el manual, sección 3.3.

## Estructura

```
point-to-polygon/
├── punto_a_poligono/    ← el plugin (esta carpeta es la que va dentro del .zip)
│   ├── metadata.txt      versión y datos del plugin
│   ├── plugin.py, provider.py, modelo.py, config.py
│   ├── algoritmos/       configurar, segmentar_s2_gee, afinar_sen2sr, comparar_ha, clima_gee, rasters_s2_gee
│   ├── gee/              scripts de Earth Engine (corren en el Python con earthengine-api)
│   ├── estilos/          estilos QML
│   └── MANUAL.md, MANUAL.pdf, LICENSE
├── empaquetar.ps1        arma dist/punto_a_poligono-<versión>.zip (y regenera MANUAL.pdf)
├── generar_manual.py     lo usa empaquetar.ps1
├── BITACORA.md           registro del desarrollo, fecha por fecha
├── docs/                 documentación adicional
├── scripts/, modelos/    versiones anteriores al plugin (historia del desarrollo)
└── LICENSE
```

## Requisitos

- QGIS 3.28 o posterior (también QGIS 4).
- Python con `earthengine-api` y un proyecto de Google Cloud con Earth Engine habilitado (ver el manual).
- Opcional, para el afinado a 2,5 m: `torch` (versión CPU), `sen2sr` y `mlstac` en el mismo Python. El modelo SEN2SRLite se baja de Hugging Face la primera vez.

## Fuentes de datos y software

Sentinel-2 L2A armonizado + Cloud Score+ (Copernicus/ESA), Landsat 8/9 Collection 2 Level 2 (USGS/NASA), CHIRPS v3 diario (Climate Hazards Center, UCSB), ERA5-Land diario (Copernicus/ECMWF), procesados en Google Earth Engine. Las citas completas están en el manual (sección 5).

**SEN2SR** (afinado opcional): Aybar, C., Contreras, J., Donike, S., Portalés-Julià, E., Mateo-García, G. y Gómez-Chova, L. (2026). A radiometrically and spatially consistent super-resolution framework for Sentinel-2. *Remote Sensing of Environment* 334, 115222. https://doi.org/10.1016/j.rse.2025.115222. Código: paquete `sen2sr` 0.8.5 ([ESAOpenSR/sen2sr](https://github.com/ESAOpenSR/sen2sr), [PyPI](https://pypi.org/project/sen2sr/0.8.5/)); modelo SEN2SRLite; código y pesos ([tacofoundation/SEN2SR](https://huggingface.co/tacofoundation/SEN2SR)) con licencia CC0-1.0. El plugin no incluye el modelo: lo baja cada usuario.

## Licencia

Copyright (C) 2026 Carolina Menchaca. Este programa es software libre: se puede redistribuir y modificar bajo los términos de la **GNU General Public License, versión 2 o (a tu elección) cualquier versión posterior**, publicada por la Free Software Foundation. Ver [LICENSE](LICENSE).

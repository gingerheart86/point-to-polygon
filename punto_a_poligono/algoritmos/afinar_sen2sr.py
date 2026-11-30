"""Algoritmo "Afinar el borde con SEN2SR (2,5 m)".

La segmentación de Earth Engine (paso 2) encuentra la chacra con la serie temporal de NDVI a 10 m, así que
su borde puede errar hasta ~10 m. Este paso lo corre a la posición real del cambio de cultivo, usando una
imagen Sentinel-2 llevada a 2,5 m con SEN2SR (ESA OpenSR; Aybar et al., 2026). SEN2SR mejora el DIBUJO del
borde: no agrega información para evaluar el cultivo.

Pasos, para cada chacra:
  1. gee/04f_sen2sr_chacras.py (Python externo): elige la imagen despejada de la temporada con mayor contraste
     de NDVI entre la chacra y su entorno, la baja a 10 m y la pasa a 2,5 m (SEN2SRLite, en la CPU).
  2. Acá: se rasteriza el polígono de 10 m a 2,5 m y se toman
       núcleo  = el polígono achicado FRANJA m (seguro dentro de la chacra);
       entorno = un anillo de 20 m afuera de la franja (seguro fuera).
     El umbral es el punto medio entre el NDVI mediano del núcleo y el del entorno. Dentro de la franja de
     ±FRANJA m alrededor del borde, cada píxel de 2,5 m queda en la chacra si su NDVI está del lado del núcleo.
     Solo se conservan los píxeles conectados al núcleo. El borde nunca se mueve más de FRANJA m.
  3. Se vectoriza y se simplifica 1 m (quita la escalera de los píxeles).

Se deja el polígono de 10 m (afinado = NO) cuando: no hay imagen despejada; el contraste entre la chacra y
su entorno es menor a MIN_CONTRASTE (no hay borde visible); el control de NDVI da REVISAR; o el área cambia
más de MAX_CAMBIO_PCT.

Control de NDVI (sr_control):
  sr_err_ndvi    error medio absoluto de NDVI al promediar la imagen de 2,5 m de vuelta a 10 m y compararla
                 con la original (todo el recorte). Mide si SEN2SR conservó la radiometría.
  ndvi_10m       NDVI medio de la chacra (polígono de 10 m) en la imagen original de 10 m.
  ndvi_2_5m      NDVI medio de la misma chacra en la imagen de 2,5 m.
  OK si sr_err_ndvi <= MAX_ERR_NDVI y |ndvi_2_5m - ndvi_10m| <= MAX_DIF_NDVI; si no, REVISAR.
"""
import json
import os
import subprocess  # nosec B404
import tempfile

import numpy as np
from osgeo import gdal, ogr, osr
from qgis.core import (
    QgsCoordinateReferenceSystem,
    QgsCoordinateTransform,
    QgsFeature,
    QgsFeatureSink,
    QgsField,
    QgsGeometry,
    QgsProcessing,
    QgsProcessingAlgorithm,
    QgsProcessingException,
    QgsProcessingParameterBoolean,
    QgsProcessingParameterFeatureSink,
    QgsProcessingParameterFeatureSource,
    QgsProcessingParameterField,
    QgsProcessingParameterFolderDestination,
    QgsProcessingParameterNumber,
    QgsProcessingParameterString,
    QgsProject,
)
from qgis.PyQt.QtCore import QVariant

from .. import config

WGS84 = QgsCoordinateReferenceSystem("EPSG:4326")
PX = 2.5
MIN_CONTRASTE = 0.08    # NDVI: diferencia mínima entre la chacra y su entorno para mover el borde
MAX_ERR_NDVI = 0.03     # NDVI: error máximo de consistencia de SEN2SR
MAX_DIF_NDVI = 0.03     # NDVI: diferencia máxima entre el NDVI medio de la chacra a 2,5 m y a 10 m
MAX_CAMBIO_PCT = 30     # % de cambio de área a partir del cual no se confía en el afinado
ANILLO_PX = 8           # ancho del anillo de entorno (8 x 2,5 m = 20 m)

CAMPOS = (("area_ha_10m", QVariant.Double), ("afinado", QVariant.String), ("afinado_motivo", QVariant.String),
          ("sr_fecha", QVariant.String), ("sr_contraste", QVariant.Double), ("sr_err_refl_pct", QVariant.Double),
          ("sr_err_ndvi", QVariant.Double), ("ndvi_10m", QVariant.Double), ("ndvi_2_5m", QVariant.Double),
          ("sr_control", QVariant.String))


def _mover(m, dy, dx):
    out = np.zeros_like(m)
    h, w = m.shape
    out[max(dy, 0):h + min(dy, 0), max(dx, 0):w + min(dx, 0)] = m[max(-dy, 0):h + min(-dy, 0), max(-dx, 0):w + min(-dx, 0)]
    return out


def dilatar(m, k):
    for _ in range(k):
        m = m | _mover(m, 1, 0) | _mover(m, -1, 0) | _mover(m, 0, 1) | _mover(m, 0, -1)
    return m


def erosionar(m, k):
    return ~dilatar(~m, k)


def conectado(semilla, permitido):
    """Píxeles de 'permitido' conectados (4 vecinos) a 'semilla'."""
    comp = semilla & permitido
    for _ in range(1000):
        nuevo = dilatar(comp, 1) & permitido
        if (nuevo == comp).all():
            break
        comp = nuevo
    return comp


def rasterizar(geom_wkb, epsg, x0, y0, n):
    srs = osr.SpatialReference()
    srs.ImportFromEPSG(epsg)
    ds = gdal.GetDriverByName("MEM").Create("", n, n, 1, gdal.GDT_Byte)
    ds.SetGeoTransform((x0, PX, 0, y0, 0, -PX))
    ds.SetProjection(srs.ExportToWkt())
    vds = ogr.GetDriverByName("Memory").CreateDataSource("")
    lyr = vds.CreateLayer("p", srs, ogr.wkbMultiPolygon)
    f = ogr.Feature(lyr.GetLayerDefn())
    f.SetGeometry(ogr.CreateGeometryFromWkb(bytes(geom_wkb)))
    lyr.CreateFeature(f)
    gdal.RasterizeLayer(ds, [1], lyr, burn_values=[1])
    return ds.ReadAsArray().astype(bool)


def vectorizar(mascara, epsg, x0, y0):
    n = mascara.shape[0]
    srs = osr.SpatialReference()
    srs.ImportFromEPSG(epsg)
    ds = gdal.GetDriverByName("MEM").Create("", n, n, 1, gdal.GDT_Byte)
    ds.SetGeoTransform((x0, PX, 0, y0, 0, -PX))
    ds.SetProjection(srs.ExportToWkt())
    ds.GetRasterBand(1).WriteArray(mascara.astype("uint8"))
    vds = ogr.GetDriverByName("Memory").CreateDataSource("")
    lyr = vds.CreateLayer("v", srs, ogr.wkbPolygon)
    lyr.CreateField(ogr.FieldDefn("v", ogr.OFTInteger))
    gdal.Polygonize(ds.GetRasterBand(1), ds.GetRasterBand(1), lyr, 0)
    partes = [QgsGeometry.fromWkt(f.GetGeometryRef().ExportToWkt()) for f in lyr if f.GetField("v") == 1]
    return QgsGeometry.unaryUnion(partes) if partes else None


def guardar_tif(ruta, arr, epsg, x0, y0, px):
    srs = osr.SpatialReference()
    srs.ImportFromEPSG(epsg)
    arr = arr if arr.ndim == 3 else arr[None]
    ds = gdal.GetDriverByName("GTiff").Create(ruta, arr.shape[2], arr.shape[1], arr.shape[0], gdal.GDT_Float32,
                                              ["COMPRESS=DEFLATE"])
    ds.SetGeoTransform((x0, px, 0, y0, 0, -px))
    ds.SetProjection(srs.ExportToWkt())
    for i in range(arr.shape[0]):
        ds.GetRasterBand(i + 1).WriteArray(arr[i].astype("float32"))
    ds = None


class AfinarSEN2SR(QgsProcessingAlgorithm):
    CHACRAS, CAMPO_ID, INICIO, FIN, ACTIVAR, FRANJA, RASTERS, OUTPUT = (
        "CHACRAS", "CAMPO_ID", "INICIO", "FIN", "ACTIVAR", "FRANJA", "RASTERS", "OUTPUT")

    def name(self):
        return "afinar_sen2sr"

    def displayName(self):
        return "Afinar el borde con SEN2SR (2,5 m)"

    def group(self):
        return "Piezas del modelo"

    def groupId(self):
        return "piezas"

    def shortHelpString(self):
        return ("Corre el borde de cada polígono a la posición real del cambio de cultivo, con una imagen "
                "Sentinel-2 llevada de 10 m a 2,5 m con SEN2SR (ESA OpenSR, Aybar et al. 2026). El borde se mueve "
                "como mucho la franja indicada (20 m por defecto). Sirve para mejorar el DIBUJO de la chacra; no "
                "agrega información para evaluar el cultivo.\n\n"
                "Se queda con el polígono de 10 m (afinado = NO, con el motivo) si no hay imagen despejada, si no "
                "hay contraste de NDVI entre la chacra y su entorno, si el control de NDVI da REVISAR o si el área "
                "cambia más de 30 %.\n\n"
                "Control de NDVI: sr_err_ndvi compara la imagen de 2,5 m promediada a 10 m con la original; "
                "ndvi_10m y ndvi_2_5m son el NDVI medio de la chacra en cada imagen. sr_control = OK si el error "
                "es ≤ 0,03 y la diferencia ≤ 0,03.\n\n"
                "Requiere torch, sen2sr y mlstac en el Python de Earth Engine (ver el manual). Si 'Afinar' está "
                "apagado, los polígonos pasan sin cambios.")

    def createInstance(self):
        return AfinarSEN2SR()

    def initAlgorithm(self, config_=None):
        self.addParameter(QgsProcessingParameterFeatureSource(
            self.CHACRAS, "Polígonos de las chacras (de la segmentación)", [QgsProcessing.SourceType.TypeVectorPolygon]))
        self.addParameter(QgsProcessingParameterField(
            self.CAMPO_ID, "Campo identificador", parentLayerParameterName=self.CHACRAS))
        self.addParameter(QgsProcessingParameterString(self.INICIO, "Inicio de la temporada (AAAA-MM-DD)", "2026-05-01"))
        self.addParameter(QgsProcessingParameterString(self.FIN, "Fin de la temporada (AAAA-MM-DD)", "2026-12-31"))
        self.addParameter(QgsProcessingParameterBoolean(self.ACTIVAR, "Afinar el borde con SEN2SR (2,5 m)", True))
        self.addParameter(QgsProcessingParameterNumber(
            self.FRANJA, "Franja: cuánto puede moverse el borde (m)", QgsProcessingParameterNumber.Type.Double, 20,
            minValue=5, maxValue=60))
        self.addParameter(QgsProcessingParameterFolderDestination(
            self.RASTERS, "Carpeta para las imágenes de 2,5 m (color real y NDVI)", optional=True))
        self.addParameter(QgsProcessingParameterFeatureSink(
            self.OUTPUT, "Chacras (borde afinado)", QgsProcessing.SourceType.TypeVectorPolygon))

    def processAlgorithm(self, parameters, context, feedback):
        fuente = self.parameterAsSource(parameters, self.CHACRAS, context)
        campo = self.parameterAsString(parameters, self.CAMPO_ID, context)
        activar = self.parameterAsBool(parameters, self.ACTIVAR, context)
        campos = fuente.fields()
        if activar:
            for nombre, tipo in CAMPOS:
                if campos.indexOf(nombre) < 0:
                    campos.append(QgsField(nombre, tipo))
        sink, dest = self.parameterAsSink(parameters, self.OUTPUT, context, campos, fuente.wkbType(),
                                          fuente.sourceCrs())
        feats = list(fuente.getFeatures())
        if not activar:
            feedback.pushInfo("Afinado con SEN2SR apagado: los polígonos pasan sin cambios.")
            for f in feats:
                sink.addFeature(f, QgsFeatureSink.Flag.FastInsert)
            return {self.OUTPUT: dest}

        python, proyecto = config.python_gee(), config.valor("proyecto_gee")
        if not os.path.exists(python):
            raise QgsProcessingException(f"No encuentro el Python de Earth Engine: {python}. "
                                         "Corré 'Configurar Punto a polígono'.")
        franja_px = max(1, int(round(self.parameterAsDouble(parameters, self.FRANJA, context) / PX)))
        carpeta_rasters = self.parameterAsString(parameters, self.RASTERS, context)
        if carpeta_rasters:
            os.makedirs(carpeta_rasters, exist_ok=True)

        # 1. imágenes de 2,5 m (Python externo)
        tmp = tempfile.mkdtemp(prefix="pap_sen2sr_")
        a_wgs = QgsCoordinateTransform(fuente.sourceCrs(), WGS84, QgsProject.instance())
        geo = []
        for f in feats:
            g = QgsGeometry(f.geometry())
            g.transform(a_wgs)
            geo.append({"type": "Feature", "properties": {"id": str(f[campo])}, "geometry": json.loads(g.asJson(7))})
        with open(os.path.join(tmp, "chacras.geojson"), "w", encoding="utf-8") as fh:
            json.dump({"type": "FeatureCollection", "features": geo}, fh)
        salida = os.path.join(tmp, "sr")
        feedback.pushInfo(f"{len(feats)} chacras. Imágenes Sentinel-2 a 2,5 m con SEN2SR (unos segundos por chacra)...")
        cmd = [python, "-I", "-u", config.SCRIPT_04F, os.path.join(tmp, "chacras.geojson"), salida,
               self.parameterAsString(parameters, self.INICIO, context),
               self.parameterAsString(parameters, self.FIN, context), config.modelo_sen2sr()] + (
            [proyecto] if proyecto else [])
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=config.entorno_gee(),  # nosec B603
                                text=True, encoding="utf-8", errors="replace",
                                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        for linea in proc.stdout:
            feedback.pushInfo(linea.rstrip())
            if feedback.isCanceled():
                proc.kill()
                return {}
        resumen_ruta = os.path.join(salida, "resumen.json")
        if proc.wait() != 0 or not os.path.exists(resumen_ruta):
            raise QgsProcessingException(
                "Falló SEN2SR (ver el registro). ¿Están instalados torch, sen2sr y mlstac en el Python de Earth "
                "Engine? Ver el manual, o apagar 'Afinar el borde'.")
        with open(resumen_ruta, encoding="utf-8") as fh:
            resumen = json.load(fh)

        # 2. afinar cada chacra
        cuenta = {"SI": 0, "NO": 0}
        for f in feats:
            cid = str(f[campo])
            r = resumen.get(cid, {"error": "sin resultado de SEN2SR"})
            o = QgsFeature(campos)
            attrs = dict(zip(f.fields().names(), f.attributes()))
            g10 = QgsGeometry(f.geometry())
            datos = {"afinado": "NO"}
            g_final = g10
            if "error" in r:
                datos["afinado_motivo"] = r["error"]
            else:
                try:
                    g_final, datos = self._afinar(g10, fuente.sourceCrs(), r, np.load(os.path.join(salida, r["archivo"])),
                                                  franja_px, carpeta_rasters, cid, context)
                except Exception as e:  # una chacra que falla no corta las demás
                    datos = {"afinado": "NO", "afinado_motivo": f"error al afinar: {e}"}
            cuenta[datos["afinado"]] += 1
            if datos["afinado"] == "NO":
                feedback.pushInfo(f"{cid}: se mantiene el polígono de 10 m ({datos.get('afinado_motivo')})")
            attrs.update(datos)
            o.setGeometry(g_final)
            o.setAttributes([attrs.get(n) for n in campos.names()])
            sink.addFeature(o, QgsFeatureSink.Flag.FastInsert)
        feedback.pushInfo(f"Borde afinado en {cuenta['SI']} chacras; {cuenta['NO']} quedan con el polígono de 10 m.")
        return {self.OUTPUT: dest}

    @staticmethod
    def _afinar(g10, crs_capa, r, npz, franja_px, carpeta_rasters, cid, context):
        epsg, x0, y0, px = r["epsg"], r["x0"], r["y0"], r["px"]
        crs_utm = QgsCoordinateReferenceSystem(f"EPSG:{epsg}")
        a_utm = QgsCoordinateTransform(crs_capa, crs_utm, context.transformContext())
        de_utm = QgsCoordinateTransform(crs_utm, crs_capa, context.transformContext())
        gu = QgsGeometry(g10)
        gu.transform(a_utm)
        area_10 = gu.area() / 10000
        nd10, nd25 = npz["ndvi_10m"], npz["ndvi_2_5m"]
        n = px * 4
        datos = {"area_ha_10m": round(area_10, 2), "sr_fecha": r["fecha"], "sr_contraste": r["contraste"],
                 "sr_err_refl_pct": r["err_refl_pct"], "sr_err_ndvi": r["err_ndvi"]}
        if carpeta_rasters:
            base = os.path.join(carpeta_rasters, "".join(c if c.isalnum() or c in "-_" else "_" for c in cid))
            guardar_tif(base + "_color_2_5m.tif", npz["rgb_2_5m"].astype("float32"), epsg, x0, y0, PX)
            guardar_tif(base + "_ndvi_2_5m.tif", nd25, epsg, x0, y0, PX)

        m0 = rasterizar(gu.asWkb(), epsg, x0, y0, n)
        m0_10 = m0.reshape(px, 4, px, 4).mean(axis=(1, 3)) >= 0.5
        datos["ndvi_10m"] = round(float(nd10[m0_10].mean()), 3) if m0_10.any() else None
        datos["ndvi_2_5m"] = round(float(nd25[m0].mean()), 3) if m0.any() else None
        ok = (r["err_ndvi"] <= MAX_ERR_NDVI and datos["ndvi_10m"] is not None and datos["ndvi_2_5m"] is not None
              and abs(datos["ndvi_2_5m"] - datos["ndvi_10m"]) <= MAX_DIF_NDVI)
        datos["sr_control"] = "OK" if ok else "REVISAR"
        if not ok:
            datos.update(afinado="NO", afinado_motivo="control de NDVI: REVISAR")
            return g10, datos

        nucleo = erosionar(m0, franja_px)
        ext = dilatar(m0, franja_px)
        entorno = dilatar(m0, franja_px + ANILLO_PX) & ~ext
        if nucleo.sum() < 16 or entorno.sum() < 16:
            datos.update(afinado="NO", afinado_motivo="chacra demasiado chica para la franja")
            return g10, datos
        v_in, v_out = float(np.median(nd25[nucleo])), float(np.median(nd25[entorno]))
        if abs(v_in - v_out) < MIN_CONTRASTE:
            datos.update(afinado="NO", afinado_motivo=f"sin contraste en el borde (NDVI {v_in:.2f} adentro, "
                                                      f"{v_out:.2f} afuera)")
            return g10, datos
        umbral = (v_in + v_out) / 2
        como_adentro = (nd25 - umbral) * np.sign(v_in - v_out) > 0
        candidata = nucleo | (ext & ~nucleo & como_adentro)
        candidata = dilatar(erosionar(candidata, 1), 1) | nucleo   # apertura: quita píxeles sueltos
        mascara = conectado(nucleo, candidata)
        g = vectorizar(mascara, epsg, x0, y0)
        if g is None or g.isEmpty():
            datos.update(afinado="NO", afinado_motivo="el afinado no dio polígono")
            return g10, datos
        g = g.simplify(1.0).makeValid()
        cambio = (g.area() / 10000 - area_10) / area_10 * 100 if area_10 else 0
        if abs(cambio) > MAX_CAMBIO_PCT:
            datos.update(afinado="NO", afinado_motivo=f"el área cambiaría {cambio:+.0f} %")
            return g10, datos
        g.transform(de_utm)
        datos.update(afinado="SI", afinado_motivo=f"área {cambio:+.1f} % (NDVI {v_in:.2f} adentro, {v_out:.2f} afuera)")
        if g10.isMultipart() and not g.isMultipart():
            g.convertToMultiType()
        return g, datos

"""Imagen Sentinel-2 de cada chacra llevada de 10 m a 2,5 m con SEN2SR, para afinar el borde del polígono.

Para cada chacra (polígono de la segmentación):
  1. Recorte cuadrado alrededor de la chacra, alineado a 10 m, en la zona UTM de la chacra
     (mínimo 128 x 128 píxeles = 1,28 km; máximo MAX_PX).
  2. Entre las imágenes Sentinel-2 L2A armonizadas de la temporada que están despejadas en todo el
     recorte (Cloud Score+ cs_cdf >= UMBRAL_CS en al menos MIN_DESPEJADO del recorte), elige la de MAYOR
     CONTRASTE de NDVI entre el interior de la chacra y un anillo de 20–60 m afuera del borde: es la fecha
     en la que mejor se ve el borde.
  3. Baja las 10 bandas que usa SEN2SR (B2 B3 B4 B5 B6 B7 B8 B8A B11 B12) a 10 m, en reflectancia
     (valor / 10000). Las bandas de 20 m se remuestrean a 10 m en forma bilineal.
  4. Las pasa a 2,5 m con SEN2SRLite (ESA OpenSR), en la CPU. Recortes de más de 128 px se procesan
     por bloques de 128 con solape de 32 (sen2sr.predict_large).
  5. Control de consistencia radiométrica: se promedia la imagen de 2,5 m de vuelta a 10 m (bloques de
     4 x 4) y se compara con la original:
       err_refl_pct  error medio absoluto de las 10 bandas, en % de la reflectancia media
       err_ndvi      error medio absoluto del NDVI, en unidades de NDVI
     SEN2SR está diseñado para que ese error sea chico: si no lo es, el detalle de 2,5 m no es confiable.

Entrada: chacras.geojson (EPSG:4326, campo "id").
Salida (carpeta): por chacra <n>.npz con ndvi_10m, ndvi_2_5m y rgb_2_5m (B4 B3 B2), y resumen.json con
{id: {archivo, epsg, x0, y0, px, fecha, contraste, err_refl_pct, err_ndvi} o {error}}.

SEN2SR: Aybar, C., Contreras, J., Donike, S., Portalés-Julià, E., Mateo-García, G. y Gómez-Chova, L.
(2026). A radiometrically and spatially consistent super-resolution framework for Sentinel-2. Remote
Sensing of Environment 334, 115222. https://doi.org/10.1016/j.rse.2025.115222 (código y pesos CC0-1.0:
https://github.com/ESAOpenSR/sen2sr).

Requiere, además de earthengine-api: torch (CPU), sen2sr y mlstac. El modelo se baja de Hugging Face la
primera vez a <carpeta_modelo>.

Uso: python 04f_sen2sr_chacras.py <chacras.geojson> <carpeta_salida> <inicio> <fin> <carpeta_modelo> [proyecto_gee]
"""
import json
import math
import os
import sys
import time

os.environ.setdefault("TQDM_DISABLE", "1")  # sin barras de progreso en el registro de QGIS

import ee  # noqa: E402
import numpy as np  # noqa: E402

BANDAS = ["B2", "B3", "B4", "B5", "B6", "B7", "B8", "B8A", "B11", "B12"]
I_B4, I_B8 = 2, 6
MODELO_URL = "https://huggingface.co/tacofoundation/sen2sr/resolve/main/SEN2SRLite/main/mlm.json"
UMBRAL_CS = 0.6        # Cloud Score+: 1 = despejado
MIN_DESPEJADO = 0.98   # fracción del recorte que tiene que estar despejada
MARGEN_M = 150         # margen alrededor de la chacra en el recorte
MIN_PX, MAX_PX = 128, 512   # lado del recorte en píxeles de 10 m (512 = 5,12 km)


def epsg_utm(lon, lat):
    zona = int((lon + 180) // 6) + 1
    return (32700 if lat < 0 else 32600) + zona


def recorte(geom_ee, epsg):
    """Origen (x0, y0) y lado (px) del recorte cuadrado, alineado a 10 m, en EPSG:epsg."""
    caja = geom_ee.transform(f"EPSG:{epsg}", 1).bounds(1, f"EPSG:{epsg}").coordinates().getInfo()[0]
    xs, ys = [c[0] for c in caja], [c[1] for c in caja]
    cx, cy = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
    lado_m = max(max(xs) - min(xs), max(ys) - min(ys)) + 2 * MARGEN_M
    px = max(MIN_PX, int(math.ceil(lado_m / 10)))
    if px > MAX_PX:
        return None
    x0 = round(cx / 10) * 10 - px * 5
    y0 = round(cy / 10) * 10 + px * 5
    return x0, y0, px


def mejor_imagen(geom, caja, inicio, fin):
    """Imagen despejada en todo el recorte con mayor contraste de NDVI entre la chacra y su entorno."""
    cs = ee.ImageCollection("GOOGLE/CLOUD_SCORE_PLUS/V1/S2_HARMONIZED").filterBounds(caja).filterDate(inicio, fin)
    col = (ee.ImageCollection("COPERNICUS/S2_SR_HARMONIZED").filterBounds(caja).filterDate(inicio, fin)
           .linkCollection(cs, ["cs_cdf"]))
    adentro = geom.buffer(-20, 1)
    anillo = geom.buffer(60, 1).difference(geom.buffer(20, 1), 1)

    def evaluar(img):
        despejado = img.select("cs_cdf").gte(UMBRAL_CS).reduceRegion(
            ee.Reducer.mean(), caja, 20, maxPixels=1e8).get("cs_cdf")
        ndvi = img.normalizedDifference(["B8", "B4"])
        v_in = ndvi.reduceRegion(ee.Reducer.median(), adentro, 10, maxPixels=1e8).get("nd")
        v_out = ndvi.reduceRegion(ee.Reducer.median(), anillo, 10, maxPixels=1e8).get("nd")
        contraste = ee.Algorithms.If(ee.Algorithms.IsEqual(v_in, None), 0,
                                     ee.Algorithms.If(ee.Algorithms.IsEqual(v_out, None), 0,
                                                      ee.Number(v_in).subtract(v_out).abs()))
        return img.set({"despejado": despejado, "contraste": contraste})

    col = col.map(evaluar).filter(ee.Filter.gte("despejado", MIN_DESPEJADO)).sort("contraste", False)
    info = col.limit(1).getInfo()["features"]
    if not info:
        return None, None, None
    p = info[0]["properties"]
    fecha = time.strftime("%Y-%m-%d", time.gmtime(p["system:time_start"] / 1000))
    return ee.Image(info[0]["id"]), fecha, p["contraste"]


def bajar(img, epsg, x0, y0, px):
    req = {"expression": img.select(BANDAS).resample("bilinear"), "fileFormat": "NUMPY_NDARRAY",
           "grid": {"dimensions": {"width": px, "height": px},
                    "affineTransform": {"scaleX": 10, "shearX": 0, "translateX": x0,
                                        "shearY": 0, "scaleY": -10, "translateY": y0},
                    "crsCode": f"EPSG:{epsg}"}}
    arr = ee.data.computePixels(req)
    return np.stack([arr[b].astype("float32") for b in BANDAS]) / 10000


def ndvi(x):
    with np.errstate(divide="ignore", invalid="ignore"):
        v = (x[I_B8] - x[I_B4]) / (x[I_B8] + x[I_B4])
    return np.nan_to_num(v).astype("float32")


def cargar_modelo(carpeta):
    import mlstac
    if not os.path.exists(os.path.join(carpeta, "mlm.json")):
        print(f"Bajando el modelo SEN2SRLite a {carpeta} (una sola vez)...", flush=True)
        mlstac.download(file=MODELO_URL, output_dir=carpeta)
    return mlstac.load(carpeta).compiled_model(device="cpu")


def superresolver(modelo, x10):
    import sen2sr
    import torch
    X = torch.from_numpy(np.nan_to_num(x10))
    with torch.no_grad():
        if X.shape[1] == 128:
            sr = modelo(X[None]).squeeze(0)
        else:
            sr = sen2sr.predict_large(X, modelo, overlap=32)
    return sr.numpy().astype("float32")


def main(entrada, salida, inicio, fin, carpeta_modelo, proyecto=None):
    os.makedirs(salida, exist_ok=True)
    ee.Initialize(project=proyecto)
    with open(entrada, encoding="utf-8") as fh:
        chacras = json.load(fh)["features"]
    t = time.time()
    modelo = cargar_modelo(carpeta_modelo)
    print(f"Modelo SEN2SRLite listo ({time.time() - t:.0f} s). {len(chacras)} chacras.", flush=True)
    resumen = {}
    for n, f in enumerate(chacras, 1):
        cid = str(f["properties"]["id"])
        t = time.time()
        try:
            geom = ee.Geometry(f["geometry"])
            lon, lat = geom.centroid(1).coordinates().getInfo()
            epsg = epsg_utm(lon, lat)
            r = recorte(geom, epsg)
            if r is None:
                raise ValueError(f"chacra de más de {MAX_PX * 10 / 1000:g} km de lado: no se afina")
            x0, y0, px = r
            caja = ee.Geometry.Rectangle([x0, y0 - px * 10, x0 + px * 10, y0], f"EPSG:{epsg}", False)
            img, fecha, contraste = mejor_imagen(geom, caja, inicio, fin)
            if img is None:
                raise ValueError("ninguna imagen despejada en todo el recorte en la temporada")
            x10 = bajar(img, epsg, x0, y0, px)
            sr = superresolver(modelo, x10)
            vuelta = sr.reshape(len(BANDAS), px, 4, px, 4).mean(axis=(2, 4))
            err_refl = float(np.abs(vuelta - x10).mean() / max(float(np.abs(x10).mean()), 1e-6) * 100)
            err_ndvi = float(np.abs(ndvi(vuelta) - ndvi(x10)).mean())
            archivo = f"{n}.npz"
            np.savez_compressed(os.path.join(salida, archivo), ndvi_10m=ndvi(x10), ndvi_2_5m=ndvi(sr),
                                rgb_2_5m=sr[[2, 1, 0]].astype("float16"))
            resumen[cid] = {"archivo": archivo, "epsg": epsg, "x0": x0, "y0": y0, "px": px, "fecha": fecha,
                            "contraste": round(contraste, 3), "err_refl_pct": round(err_refl, 2),
                            "err_ndvi": round(err_ndvi, 4)}
            print(f"[{n}/{len(chacras)}] {cid}: imagen {fecha} (contraste {contraste:.2f}), recorte {px}x{px} -> "
                  f"{px * 4}x{px * 4}; error {err_refl:.1f}% / NDVI {err_ndvi:.3f} ({time.time() - t:.0f} s)",
                  flush=True)
        except Exception as e:  # una chacra que falla no corta las demás
            resumen[cid] = {"error": str(e)}
            print(f"[{n}/{len(chacras)}] {cid}: {e}", flush=True)
    with open(os.path.join(salida, "resumen.json"), "w", encoding="utf-8") as fh:
        json.dump(resumen, fh, ensure_ascii=False)


if __name__ == "__main__":
    if len(sys.argv) < 6:
        sys.exit(__doc__)
    main(*sys.argv[1:7])

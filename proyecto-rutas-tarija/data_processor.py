"""
Convertidor de datos para la app web.
Coloca este archivo en la raíz del repo y ejecútalo con:
    python data_processor.py
Genera artefactos en data/processed/ si los insumos existen.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Dict, List

import osmnx as ox
import pandas as pd

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
PROCESSED_DIR = DATA_DIR / "processed"
FRONTEND_STATIC_DIR = BASE_DIR / "frontend" / "static"

# Zona ampliada del centro de Tarija (~10 km alrededor)
CENTRAL_BBOX = {
    "north": -21.5000,
    "south": -21.5700,
    "east": -64.7000,
    "west": -64.8000,
}


def convert_graph_to_geojson(graph_path: Path):
    print("📍 Convirtiendo grafo a GeoJSON...")
    if not graph_path.exists() or graph_path.stat().st_size == 0:
        print("⚠️  No se encontró el grafo o el archivo está vacío:", graph_path)
        print("➡️  Genera primero data/tarija_centro.graphml con OSMnx (ver README).")
        return
    try:
        G = ox.load_graphml(graph_path)
    except Exception as e:
        print(f"⚠️  No se pudo leer el grafo ({graph_path}): {e}")
        print("➡️  Genera de nuevo el archivo con OSMnx; quizá está corrupto o incompleto.")
        return

    nodes_in_bbox = [
        n
        for n, data in G.nodes(data=True)
        if CENTRAL_BBOX["south"] <= data["y"] <= CENTRAL_BBOX["north"]
        and CENTRAL_BBOX["west"] <= data["x"] <= CENTRAL_BBOX["east"]
    ]
    H = G.subgraph(nodes_in_bbox).copy()

    nodes_data = [{"id": n, "lat": data["y"], "lon": data["x"]} for n, data in H.nodes(data=True)]

    features = []
    for u, v, k, data in H.edges(keys=True, data=True):
        name = data.get("name", "Sin nombre")
        length = data.get("length", 0)
        if "geometry" in data:
            coords = [[lon, lat] for lon, lat in list(data["geometry"].coords)]
        else:
            coords = [[H.nodes[u]["x"], H.nodes[u]["y"]], [H.nodes[v]["x"], H.nodes[v]["y"]]]
        feature = {
            "type": "Feature",
            "properties": {"id": f"{u}_{v}_{k}", "name": name, "length": length},
            "geometry": {"type": "LineString", "coordinates": coords},
        }
        features.append(feature)

    geojson = {"type": "FeatureCollection", "features": features}

    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    (PROCESSED_DIR / "tarija_map.geojson").write_text(json.dumps(geojson, ensure_ascii=False, indent=2), encoding="utf-8")
    (PROCESSED_DIR / "tarija_nodes.json").write_text(json.dumps(nodes_data, ensure_ascii=False, indent=2), encoding="utf-8")
    FRONTEND_STATIC_DIR.mkdir(parents=True, exist_ok=True)
    (FRONTEND_STATIC_DIR / "tarija_map.geojson").write_text(json.dumps(geojson, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"✅ GeoJSON listo ({len(features)} calles) y nodos ({len(nodes_data)}) en data/processed/ y frontend/static/")


def process_trafico(csv_path: Path):
    print("🚗 Procesando datos de tráfico...")
    if not csv_path.exists():
        print("⚠️  No se encontró CSV de tráfico:", csv_path)
        return
    df = pd.read_csv(csv_path)

    # Detecta si hay columnas por horario (trafico_* / tiempo_*)
    horarios = [c.replace("trafico_", "") for c in df.columns if c.startswith("trafico_")]
    out: Dict[str, Dict[str, Dict[str, float]]] = {}

    if horarios:
        for h in horarios:
            out[h] = {}
            for _, row in df.iterrows():
                edge_id = f"{row.get('u', row.get('edge_u'))}_{row.get('v', row.get('edge_v'))}_{row.get('key', 0)}"
                out[h][edge_id] = {
                    "trafico": float(row.get(f"trafico_{h}", 0)),
                    "tiempo": float(row.get(f"tiempo_{h}", 0)),
                    "length": float(row.get("length", 0)),
                }
    else:
        # Fallback: guarda velocidades promedio simples
        for _, row in df.iterrows():
            edge_id = f"{row.get('u', row.get('edge_u'))}_{row.get('v', row.get('edge_v'))}_{row.get('key', 0)}"
            entry = {
                "avg_speed_kmh": float(row.get("avg_speed_kmh", row.get("speed", 0))),
                "length": float(row.get("length", 0)),
            }
            ts = row.get("timestamp") or row.get("hora") or row.get("hora_pico")
            if ts and ts == ts:
                entry["timestamp"] = str(ts)
            congestion = row.get("congestion_level") or row.get("trafico") or row.get("nivel_congestion")
            if congestion or congestion == 0:
                try:
                    entry["congestion_level"] = float(congestion)
                except Exception:
                    pass
            out.setdefault("promedio", {})[edge_id] = entry

    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    (PROCESSED_DIR / "trafico_data.json").write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"✅ Tráfico procesado ({len(out)} bloques)")


def process_encuestas(csv_path: Path):
    print("📝 Procesando encuestas...")
    if not csv_path.exists():
        print("⚠️  No se encontró CSV de encuestas:", csv_path)
        return
    df = pd.read_csv(csv_path)
    encuestas: List[Dict] = []

    if "pregunta_abierta" in df.columns:
        for _, row in df.iterrows():
            encuestas.append(
                {
                    "id": int(row.get("id", 0)),
                    "fecha": row.get("fecha"),
                    "respuesta": row.get("pregunta_abierta"),
                    "calles": str(row.get("calles_mencionadas", "")).split(", "),
                    "sentimiento": row.get("sentimiento"),
                    "calificaciones": row.get("calificaciones"),
                    "horario": row.get("hora_habitual"),
                }
            )
    elif "texto" in df.columns:
        for idx, row in df.iterrows():
            encuestas.append({"id": int(row.get("id", idx + 1)), "respuesta": row.get("texto")})
    else:
        print("⚠️  No se reconoció el esquema de encuestas; se omite.")
        return

    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    (PROCESSED_DIR / "encuestas_procesadas.json").write_text(json.dumps(encuestas, ensure_ascii=False, indent=2), encoding="utf-8")

    # Stats básicas
    stats = {"total": len(encuestas)}
    if "sentimiento" in df.columns:
        stats.update(
            {
                "sentimiento_positivo": int((df["sentimiento"] == "positivo").sum()),
                "sentimiento_negativo": int((df["sentimiento"] == "negativo").sum()),
            }
        )
    (PROCESSED_DIR / "encuestas_stats.json").write_text(json.dumps(stats, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"✅ Encuestas procesadas: {len(encuestas)}")


def process_pois(csv_path: Path):
    print("📍 Procesando puntos de interés...")
    if not csv_path.exists():
        print("⚠️  No se encontró CSV de POIs:", csv_path)
        return
    df = pd.read_csv(csv_path)
    poi_json = df.to_dict("records")
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    (PROCESSED_DIR / "puntos_interes.json").write_text(json.dumps(poi_json, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"✅ POIs procesados: {len(poi_json)}")


def convert_colab_data_to_web():
    """Ejecuta todas las conversiones disponibles."""
    convert_graph_to_geojson(DATA_DIR / "tarija_centro.graphml")
    process_trafico(DATA_DIR / "tarija_trafico.csv")
    process_encuestas(DATA_DIR / "tarija_encuestas.csv")
    process_pois(DATA_DIR / "tarija_puntos_interes.csv")


if __name__ == "__main__":
    convert_colab_data_to_web()

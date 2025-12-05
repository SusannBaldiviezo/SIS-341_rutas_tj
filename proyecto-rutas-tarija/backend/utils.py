from __future__ import annotations

import json
from pathlib import Path
from typing import Optional, Tuple

import osmnx as ox
import pandas as pd

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
PROCESSED_DIR = DATA_DIR / "processed"


def parse_time_to_minutes(time_str: Optional[str]) -> Optional[int]:
    """
    Convierte "HH:MM" a minutos desde medianoche.
    """
    if not time_str or not isinstance(time_str, str):
        return None
    try:
        parts = time_str.strip().split(":")
        if len(parts) != 2:
            return None
        hours = int(parts[0])
        minutes = int(parts[1])
        if hours < 0 or hours > 23 or minutes < 0 or minutes > 59:
            return None
        return hours * 60 + minutes
    except Exception:
        return None


def load_graph_safe(graph_path: Path):
    if not graph_path.exists():
        return None
    try:
        G = ox.load_graphml(graph_path)
        # Asegura atributo de distancia
        for _, _, data in G.edges(data=True):
            if "weight_distance" not in data:
                data["weight_distance"] = float(data.get("length", 0.0))
        return G
    except Exception:
        return None


def load_traffic_data(csv_path: Path) -> Optional[pd.DataFrame]:
    """
    Devuelve DataFrame con columnas edge_u, edge_v, avg_speed_kmh.
    Soporta:
    - CSV plano (edge_u, edge_v, avg_speed_kmh)
    - JSON generado por data_processor.py (trafico_data.json)
    """
    if not csv_path.exists():
        return None
    if csv_path.suffix == ".json":
        try:
            data = json.loads(csv_path.read_text(encoding="utf-8"))
            rows = []
            for horario, edges in data.items():
                for edge_id, vals in edges.items():
                    u, v, *_ = edge_id.split("_")
                    speed = vals.get("avg_speed_kmh")
                    if speed is None and vals.get("tiempo") and vals.get("length"):
                        # tiempo en minutos, length en metros -> km/h
                        horas = (vals["tiempo"] / 60) if vals["tiempo"] else None
                        speed = (vals["length"] / 1000) / horas if horas else None
                    ts = vals.get("timestamp") if isinstance(vals, dict) else None
                    congestion = None
                    if isinstance(vals, dict):
                        congestion = vals.get("congestion_level") or vals.get("trafico")
                    if speed:
                        rows.append(
                            {
                                "edge_u": int(u),
                                "edge_v": int(v),
                                "avg_speed_kmh": float(speed),
                                "timestamp": ts,
                                "congestion_level": congestion,
                            }
                        )
            return pd.DataFrame(rows)
        except Exception:
            return None
    try:
        df = pd.read_csv(csv_path)
        df = df.rename(
            columns={
                "u": "edge_u",
                "v": "edge_v",
                "speed": "avg_speed_kmh",
                "avg_speed": "avg_speed_kmh",
                "hora": "timestamp",
                "hora_pico": "timestamp",
                "horario": "timestamp",
            }
        )
        # Asegura columnas esperadas
        if "timestamp" in df.columns:
            df["timestamp"] = df["timestamp"].astype(str).str.strip()
        return df
    except Exception:
        return None


def load_pois(poi_path: Path) -> Optional[list]:
    if not poi_path.exists():
        return None
    try:
        return pd.read_csv(poi_path).to_dict("records")
    except Exception:
        return None


def load_geojson_map(path: Path) -> Optional[dict]:
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None


def download_tarija_centro_graphml(out_path: Path, bounding_box: dict):
    """
    Descarga el grafo de OSM para el centro de Tarija usando un bbox.
    bounding_box: {"north": , "south": , "east": , "west": }
    """
    G = ox.graph_from_bbox(
        north=bounding_box["north"],
        south=bounding_box["south"],
        east=bounding_box["east"],
        west=bounding_box["west"],
        network_type="drive",
    )
    ox.save_graphml(G, out_path)
    return out_path

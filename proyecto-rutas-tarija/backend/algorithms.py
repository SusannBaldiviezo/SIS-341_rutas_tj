from __future__ import annotations

from typing import List, Optional, Tuple

import networkx as nx
import osmnx as ox
import pandas as pd
from utils import parse_time_to_minutes

DEFAULT_SPEED_KMH = 25  # velocidad urbana por defecto
MIN_CONGESTED_SPEED_KMH = 8  # velocidad mínima cuando hay congestión fuerte


def prepare_graph_with_traffic(
    graph: nx.MultiDiGraph,
    traffic_df: Optional[pd.DataFrame],
    target_time: Optional[str] = None,
) -> nx.MultiDiGraph:
    """
    Copia el grafo y agrega pesos de tiempo usando un dataframe de tráfico.
    El dataframe debe tener columnas: edge_u, edge_v, avg_speed_kmh (opcional timestamp o nivel de congestión).
    """
    G = graph.copy()
    if traffic_df is None or traffic_df.empty:
        return G

    df = traffic_df.copy()
    target_minutes = parse_time_to_minutes(target_time) if target_time else None

    # Si hay timestamp, filtra la fila más cercana a la hora solicitada por arista
    if target_minutes is not None and "timestamp" in df.columns:
        df["_t_min"] = df["timestamp"].apply(parse_time_to_minutes)
        df = df[df["_t_min"].notnull()]
        df["_diff"] = (df["_t_min"] - target_minutes).abs()
        df = df.sort_values(["edge_u", "edge_v", "_diff"])
        df = df.groupby(["edge_u", "edge_v"], as_index=False).first()
    elif target_minutes is not None and {"hora_inicio", "hora_fin"}.issubset(df.columns):
        df["_ini"] = df["hora_inicio"].apply(parse_time_to_minutes)
        df["_fin"] = df["hora_fin"].apply(parse_time_to_minutes)
        df = df[
            df["_ini"].notnull()
            & df["_fin"].notnull()
            & (target_minutes >= df["_ini"])
            & (target_minutes <= df["_fin"])
        ]

    speed_lookup = {}
    for _, row in df.iterrows():
        try:
            u, v = int(row.edge_u), int(row.edge_v)
        except (KeyError, ValueError, TypeError):
            continue

        speed = _resolve_speed(row)
        speed_lookup[(u, v)] = speed

    for u, v, k, data in G.edges(keys=True, data=True):
        length_m = float(data.get("length", 1.0))
        speed = speed_lookup.get((u, v)) or speed_lookup.get((v, u)) or DEFAULT_SPEED_KMH
        severity_factor = _severity_penalty(speed)
        hours = (length_m / 1000) / max(speed, 1e-3)
        minutes = hours * 60
        penalized_minutes = minutes * severity_factor
        data["travel_time_min"] = penalized_minutes
        data["weight_time"] = penalized_minutes
        data["weight_distance"] = length_m
        data["traffic_severity"] = severity_factor
        data["base_speed_kmh"] = speed

    return G


def compute_shortest_path(
    graph: nx.MultiDiGraph,
    origin: Tuple[float, float],
    destination: Tuple[float, float],
    mode: str = "dijkstra",
    prefer_time: bool = False,
) -> Optional[Tuple[List[int], float, Optional[float]]]:
    """
    Calcula la ruta más corta.
    mode: "dijkstra" o "astar".
    Retorna (lista_nodos, distancia_m, minutos_estimados)
    """
    if graph is None:
        return None

    # OSMnx usa lon, lat para nearest_nodes
    orig_node = ox.distance.nearest_nodes(graph, origin[1], origin[0])
    dest_node = ox.distance.nearest_nodes(graph, destination[1], destination[0])

    if prefer_time and has_edge_weight(graph, "weight_time"):
        weight_attr = "weight_time"
    elif has_edge_weight(graph, "weight_distance"):
        weight_attr = "weight_distance"
    else:
        weight_attr = "length"

    try:
        if mode == "astar":
            try:
                path = nx.astar_path(
                    graph,
                    orig_node,
                    dest_node,
                    heuristic=lambda u, v: euclidean_heuristic(graph, u, v),
                    weight=weight_attr,
                )
            except Exception:
                # fallback a dijkstra con el mismo peso si A* falla
                path = nx.shortest_path(graph, orig_node, dest_node, weight=weight_attr)
        else:
            path = nx.shortest_path(graph, orig_node, dest_node, weight=weight_attr)
    except (nx.NetworkXNoPath, nx.NodeNotFound):
        return None
    except Exception:
        return None

    total_dist, total_time = compute_path_stats(graph, path)
    return path, total_dist, total_time


def has_edge_weight(graph: nx.MultiDiGraph, key: str) -> bool:
    for _, _, data in graph.edges(data=True):
        if key in data:
            return True
    return False


def compute_path_stats(
    graph: nx.MultiDiGraph, path: List[int]
) -> Tuple[float, Optional[float]]:
    total_dist = 0.0
    total_time = 0.0
    for u, v in zip(path[:-1], path[1:]):
        # Usa la primera arista entre u y v
        edge_data = graph.get_edge_data(u, v)
        if not edge_data:
            continue
        edge_attrs = edge_data[list(edge_data.keys())[0]]
        total_dist += float(edge_attrs.get("length", 0.0))
        total_time += float(edge_attrs.get("travel_time_min", 0.0))
    return total_dist, total_time if total_time > 0 else None


def euclidean_heuristic(graph: nx.MultiDiGraph, u: int, v: int) -> float:
    ux, uy = graph.nodes[u]["x"], graph.nodes[u]["y"]
    vx, vy = graph.nodes[v]["x"], graph.nodes[v]["y"]
    return ((ux - vx) ** 2 + (uy - vy) ** 2) ** 0.5


def _resolve_speed(row) -> float:
    """
    Traduce la fila de tráfico en una velocidad estimada.
    Prioriza avg_speed_kmh; si no hay, usa nivel de congestión 1-5 como penalización.
    """
    try:
        speed = float(row.get("avg_speed_kmh"))
    except Exception:
        speed = None

    if speed is None or pd.isna(speed):
        congestion = row.get("congestion_level") or row.get("trafico") or row.get("nivel_congestion")
        try:
            congestion = float(congestion)
        except Exception:
            congestion = None
        if congestion is not None and not pd.isna(congestion):
            # penaliza 15% por nivel, mínimo 35% de la velocidad base
            speed = max(DEFAULT_SPEED_KMH * (1 - 0.15 * congestion), MIN_CONGESTED_SPEED_KMH)
        else:
            speed = DEFAULT_SPEED_KMH
    return speed


def _severity_penalty(speed_kmh: float) -> float:
    """
    Penalización para usar en A* (tiempo_trafico): cuanto más baja la velocidad, más caro el tramo.
    """
    if speed_kmh <= 12:
        return 3.0  # muy congestionado
    if speed_kmh <= 18:
        return 2.0  # alto
    if speed_kmh <= 25:
        return 1.4  # medio
    return 1.0

from typing import List, Optional
import unicodedata

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
import pandas as pd

from algorithms import compute_shortest_path, prepare_graph_with_traffic
from nlp_analysis import load_survey_responses, summarize_survey_texts
from utils import (
    DATA_DIR,
    PROCESSED_DIR,
    parse_time_to_minutes,
    load_geojson_map,
    load_graph_safe,
    load_pois,
    load_traffic_data,
)


class Coordinate(BaseModel):
    lat: float
    lon: float


class RouteRequest(BaseModel):
    origin: Coordinate
    destination: Coordinate
    mode: str = Field(
        "dijkstra",
        description="dijkstra | astar",
    )
    cost: str = Field(
        "distancia",
        description="distancia | tiempo_trafico",
    )
    slot: Optional[str] = Field(
        None, description="(ignorado) turno del día"
    )
    hour: Optional[str] = Field(None, description="(ignorado)")


class RouteStep(BaseModel):
    lat: float
    lon: float


class RouteResponse(BaseModel):
    mode: str
    distance_m: float
    estimated_minutes: Optional[float]
    steps: List[RouteStep]


class NLPInsightsResponse(BaseModel):
    sentiment_score: float
    top_keywords: List[str]
    bigrams: List[str]


class CommentsResponse(BaseModel):
    comments: List[str]
    count: int


app = FastAPI(title="Rutas Tarija", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # abierto para entorno local
    allow_origin_regex=".*",
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Paths (adjust if you move files)
GRAPH_PATH = DATA_DIR / "tarija_centro.graphml"
TRAFFIC_PATH = DATA_DIR / "tarija_trafico.csv"
TRAFFIC_JSON_PATH = PROCESSED_DIR / "trafico_data.json"
SURVEY_PATH = DATA_DIR / "tarija_encuestas.csv"
POIS_PATH = DATA_DIR / "tarija_puntos_interes.csv"
POIS_PROCESSED_PATH = PROCESSED_DIR / "puntos_interes.json"
MAP_GEOJSON_PATH = PROCESSED_DIR / "tarija_map.geojson"

# Bounding box soportado (centro de Tarija)
SUPPORTED_BBOX = {
    "north": -21.5200,
    "south": -21.5450,
    "east": -64.7150,
    "west": -64.7450,
}


# Load resources lazily to avoid blocking startup if files are missing
graph_cache = None
traffic_cache = None
pois_cache = None
survey_cache = None


@app.on_event("startup")
async def startup_event():
    global graph_cache, traffic_cache, pois_cache, survey_cache
    graph_cache = load_graph_safe(GRAPH_PATH)
    pois_cache = _filter_pois_in_bbox(load_pois(POIS_PATH) or [])
    survey_cache = load_survey_responses(SURVEY_PATH)

    csv_traffic = load_traffic_data(TRAFFIC_PATH)
    json_traffic = load_traffic_data(TRAFFIC_JSON_PATH)

    survey_traffic = None
    if graph_cache is not None and survey_cache is not None and not survey_cache.empty:
        survey_traffic = build_survey_traffic(graph_cache, survey_cache)

    if csv_traffic is not None and not csv_traffic.empty:
        traffic_cache = _merge_traffic_with_survey(csv_traffic, survey_traffic)
    elif json_traffic is not None and not json_traffic.empty:
        traffic_cache = _merge_traffic_with_survey(json_traffic, survey_traffic)
    elif survey_traffic is not None:
        traffic_cache = survey_traffic
    elif graph_cache is not None:
        traffic_cache = build_synthetic_traffic_from_pois(graph_cache, pois_cache)
    else:
        traffic_cache = None

    # Si los IDs no matchean nada del grafo, usa sintético basado en POIs
    if graph_cache is not None and (
        traffic_cache is None
        or traffic_cache.empty
        or _count_matching_edges(graph_cache, traffic_cache) == 0
    ):
        traffic_cache = build_synthetic_traffic_from_pois(graph_cache, pois_cache)


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/route", response_model=RouteResponse)
def route(req: RouteRequest):
    if graph_cache is None:
        raise HTTPException(
            status_code=503,
            detail="El grafo no está listo. Genera o coloca tarija_centro.graphml en data/",
        )

    if not _point_in_bbox(req.origin) or not _point_in_bbox(req.destination):
        raise HTTPException(
            status_code=400,
            detail="Los puntos deben estar dentro del bbox soportado (centro de Tarija).",
        )

    use_time = req.cost.lower() == "tiempo_trafico"
    target_hour = None  # sin horarios: congestion uniforme

    graph = prepare_graph_with_traffic(graph_cache, traffic_cache, target_time=target_hour)

    mode = req.mode.lower()
    if mode not in {"dijkstra", "astar"}:
        raise HTTPException(status_code=400, detail="Modo no soportado. Usa dijkstra o astar.")

    result = None
    mode_used = mode

    def safe_compute(m, prefer_time_flag):
        try:
            return compute_shortest_path(
                graph=graph,
                origin=(req.origin.lat, req.origin.lon),
                destination=(req.destination.lat, req.destination.lon),
                mode=m,
                prefer_time=prefer_time_flag,
            )
        except Exception:
            return None

    # intento principal
    result = safe_compute(mode, use_time)

    # Fallbacks: A* con distancia, luego dijkstra
    if result is None and mode == "astar":
        result = safe_compute("astar", False)
        if result is not None:
            mode_used = "astar_fallback"
    if result is None and mode == "astar":
        result = safe_compute("dijkstra", False)
        if result is not None:
            mode_used = "dijkstra_fallback"

    # último recurso: dijkstra distancia siempre
    if result is None:
        result = safe_compute("dijkstra", False)
        if result is not None:
            mode_used = "dijkstra_last"

    if result is None:
        # responde 200 con ruta vacía para no romper CORS
        return RouteResponse(mode="sin_ruta", distance_m=0.0, estimated_minutes=None, steps=[])

    path_nodes, total_dist, est_minutes = result
    steps = [
        RouteStep(lat=graph.nodes[n]["y"], lon=graph.nodes[n]["x"])
        for n in path_nodes
    ]
    return RouteResponse(
        mode=mode_used,
        distance_m=total_dist,
        estimated_minutes=est_minutes,
        steps=steps,
    )


@app.get("/nlp-insights", response_model=NLPInsightsResponse)
def nlp_insights(top_k: int = 10):
    df = load_survey_responses(SURVEY_PATH)
    if df is None or df.empty:
        raise HTTPException(
            status_code=404,
            detail="No hay encuestas en data/tarija_encuestas.csv",
        )

    summary = summarize_survey_texts(df, top_k=top_k)
    return NLPInsightsResponse(**summary)


@app.get("/pois")
def pois():
    # Usa solo el CSV fuente para evitar desfaces
    data = pois_cache or _filter_pois_in_bbox(load_pois(POIS_PATH) or [])
    if not data:
        raise HTTPException(status_code=404, detail="No hay puntos de interés disponibles")
    return data


@app.get("/survey-comments", response_model=CommentsResponse)
def survey_comments(limit: Optional[int] = None):
    df = load_survey_responses(SURVEY_PATH)
    if df is None or df.empty:
        raise HTTPException(status_code=404, detail="No hay encuestas en data/tarija_encuestas.csv")

    if "texto" not in df.columns:
        text_col = df.columns[0]
        df = df.rename(columns={text_col: "texto"})

    comments = (
        df["texto"]
        .dropna()
        .astype(str)
        .str.strip()
    )
    comments = comments[comments.str.len() > 0].tolist()

    if limit is not None:
        try:
            max_items = max(int(limit), 0)
            comments = comments[:max_items]
        except Exception:
            pass

    if not comments:
        raise HTTPException(status_code=404, detail="No hay comentarios disponibles")

    return CommentsResponse(comments=comments, count=len(comments))


@app.get("/map-geojson")
def map_geojson():
    data = load_geojson_map(MAP_GEOJSON_PATH)
    if not data:
        raise HTTPException(
            status_code=404,
            detail="No hay GeoJSON. Genera data/processed/tarija_map.geojson con data_processor.py",
        )
    return data


@app.get("/traffic-zones")
def traffic_zones(hour: Optional[str] = None, slot: Optional[str] = None):
    """
    Devuelve segmentos con velocidad estimada y severidad (para pintar congestión).
    """
    if graph_cache is None:
        raise HTTPException(status_code=503, detail="El grafo no está listo.")
    if traffic_cache is None or traffic_cache.empty:
        synthetic = build_synthetic_traffic_from_pois(graph_cache, pois_cache)
        if synthetic is None or synthetic.empty:
            raise HTTPException(status_code=404, detail="No hay datos de tráfico.")
        # Usa sintético ad-hoc sin alterar cache global
        local_df = synthetic
    else:
        local_df = traffic_cache

    speed_lookup = _build_speed_lookup(local_df, None, None)
    if not speed_lookup:
        # Segundo intento: usar sintético si el primer set no dio velocidades
        synthetic = build_synthetic_traffic_from_pois(graph_cache, pois_cache)
        speed_lookup = _build_speed_lookup(synthetic, resolved_hour, slot) if synthetic is not None else {}
    if not speed_lookup:
        raise HTTPException(status_code=404, detail="No hay segmentos con velocidad para el turno dado.")
    segments = []
    for u, v, k, data in graph_cache.edges(keys=True, data=True):
        length_m = float(data.get("length", 1.0))
        speed = speed_lookup.get((u, v)) or speed_lookup.get((v, u)) or None
        if speed is None:
            continue
        severity = "baja"
        if speed < 15:
            severity = "alta"
        elif speed < 22:
            severity = "media"

        if "geometry" in data:
            coords = [[lat, lon] for lon, lat in list(data["geometry"].coords)]
        else:
            coords = [[graph_cache.nodes[u]["y"], graph_cache.nodes[u]["x"]], [graph_cache.nodes[v]["y"], graph_cache.nodes[v]["x"]]]

        segments.append(
            {
                "u": u,
                "v": v,
                "key": k,
                "speed_kmh": speed,
                "length_m": length_m,
                "severity": severity,
                "coords": coords,
            }
        )
    if not segments:
        raise HTTPException(status_code=404, detail="No hay segmentos con velocidad para la hora dada.")
    return {"segments": segments}


def _point_in_bbox(coord: Coordinate) -> bool:
    return (
        SUPPORTED_BBOX["south"] <= coord.lat <= SUPPORTED_BBOX["north"]
        and SUPPORTED_BBOX["west"] <= coord.lon <= SUPPORTED_BBOX["east"]
    )


def _build_speed_lookup(df, target_time: Optional[str], slot: Optional[str] = None):
    """
    Construye un dict {(u,v): speed_kmh} aplicando filtro por hora si existe timestamp.
    """
    if df is None or df.empty:
        return {}

    tmp = df.copy()

    lookup = {}
    factor = 1.0  # congestión uniforme
    for _, row in tmp.iterrows():
        try:
            u, v = int(row.edge_u), int(row.edge_v)
        except Exception:
            continue
        try:
            speed = float(row.avg_speed_kmh)
        except Exception:
            speed = None
        if speed is None and "congestion_level" in row:
            try:
                congestion = float(row.congestion_level)
                speed = max(25 * (1 - 0.15 * congestion), 8)
            except Exception:
                speed = None
        if speed is not None:
            speed = max(5.0, speed * factor)
            lookup[(u, v)] = speed
    return lookup


def build_synthetic_traffic_from_pois(graph, pois):
    """
    Genera un DataFrame de tráfico usando cercanía a POIs.
    Penaliza velocidad cerca de hospitales/colegios/plazas en horas pico (12-14, 19-20).
    """
    if graph is None:
        return None
    if not pois:
        return None
    # Ventanas exclusivas (picos mañana/mediodía/noche)
    windows = [
        ("00:00", "08:00", "off"),
        ("08:00", "10:00", "peak"),
        ("10:00", "12:00", "off"),
        ("12:00", "14:00", "peak"),
        ("14:00", "19:00", "off"),
        ("19:00", "20:00", "peak"),
        ("20:00", "23:59", "off"),
    ]
    radius_deg = 0.0022  # ~250 m
    base_speed = 35.0
    rows = []
    for u, v, k, data in graph.edges(keys=True, data=True):
        ux, uy = graph.nodes[u]["x"], graph.nodes[u]["y"]
        vx, vy = graph.nodes[v]["x"], graph.nodes[v]["y"]
        cx, cy = (ux + vx) / 2, (uy + vy) / 2
        speed_peak = base_speed
        speed_off = base_speed

        for p in pois:
            try:
                plat = float(p.get("lat") or p.get("latitude") or p.get("latitud"))
                plon = float(p.get("lon") or p.get("lng") or p.get("longitude") or p.get("longitud"))
            except Exception:
                continue
            dx = cx - plon
            dy = cy - plat
            if dx * dx + dy * dy > (radius_deg ** 2):
                continue
            cat = f"{p.get('categoria','')}".lower()
            name = f"{p.get('nombre','')}".lower()
            is_hospital = "hospital" in cat or "hospital" in name
            is_school = "colegio" in cat or "escuela" in cat or "colegio" in name or "escuela" in name
            is_plaza = "plaza" in cat or "parque" in cat or "plaza" in name or "parque" in name

            if is_hospital:
                speed_peak = min(speed_peak, 8.0)
                speed_off = min(speed_off, 26.0)
            if is_school:
                speed_peak = min(speed_peak, 6.0)
                speed_off = min(speed_off, 24.0)
            if is_plaza:
                speed_peak = min(speed_peak, 12.0)
                speed_off = min(speed_off, 28.0)

        # Genera filas exclusivas por ventana
        for ini, fin, wtype in windows:
            rows.append(
                {
                    "edge_u": u,
                    "edge_v": v,
                    "avg_speed_kmh": speed_peak if wtype == "peak" else speed_off,
                    "hora_inicio": ini,
                    "hora_fin": fin,
                }
            )

    return pd.DataFrame(rows)


def _count_matching_edges(graph, traffic_df):
    """
    Cuenta cuántas filas del tráfico coinciden con aristas del grafo.
    """
    if traffic_df is None or traffic_df.empty:
        return 0
    count = 0
    edges = set((int(u), int(v)) for u, v in zip(traffic_df.edge_u, traffic_df.edge_v))
    for u, v in graph.edges():
        if (u, v) in edges or (v, u) in edges:
            count += 1
    return count


def _filter_pois_in_bbox(pois: list) -> list:
    if not pois:
        return []
    filtered = []
    for p in pois:
        lat = _safe_float(p.get("lat") or p.get("latitude") or p.get("latitud"))
        lon = _safe_float(p.get("lon") or p.get("lng") or p.get("longitude") or p.get("longitud"))
        if lat is None or lon is None:
            continue
        if not _coord_in_supported_bbox(lat, lon):
            continue
        name = p.get("nombre") or p.get("name") or f"{lat},{lon}"
        item = {**p, "lat": lat, "lon": lon, "name": name}
        filtered.append(item)
    return filtered


def _coord_in_supported_bbox(lat: float, lon: float) -> bool:
    return (
        SUPPORTED_BBOX["south"] <= lat <= SUPPORTED_BBOX["north"]
        and SUPPORTED_BBOX["west"] <= lon <= SUPPORTED_BBOX["east"]
    )


def _safe_float(val):
    try:
        return float(val)
    except Exception:
        return None


def build_survey_traffic(graph, survey_df):
    """
    Genera velocidades usando menciones de calles en las encuestas.
    Si un comentario menciona el nombre exacto de una calle, penaliza su velocidad.
    También aplica penalización si se mencionan keywords generales (ej. "colegio"/"escuela")
    y existen aristas cercanas a POIs con esa semántica.
    """
    if graph is None or survey_df is None or survey_df.empty:
        return None

    df = survey_df.copy()
    if "texto" not in df.columns:
        text_col = df.columns[0]
        df = df.rename(columns={text_col: "texto"})
    df["slot"] = "uniforme"
    df["texto"] = df["texto"].astype(str)

    rows = []
    slot_comments = (
        df["texto"]
        .dropna()
        .astype(str)
        .apply(_normalize)
        .tolist()
    )
    if not slot_comments:
        return None

    unique_names = set()
    for _, _, data in graph.edges(data=True):
        name = data.get("name")
        if not name:
            continue
        unique_names.add(_normalize(str(name)))

    mention_counts = {}
    for name in unique_names:
        for txt in slot_comments:
            if name in txt:
                mention_counts[name] = mention_counts.get(name, 0) + 1

    keyword_hits = any("colegio" in txt or "escuela" in txt for txt in slot_comments)

    base_speed = 35.0
    for u, v, data in graph.edges(data=True):
        name = _normalize(str(data.get("name") or ""))
        if not name:
            continue
        hits = mention_counts.get(name)
        speed = base_speed
        if hits:
            speed = max(8.0, base_speed * (0.7 ** hits))
        if keyword_hits and _edge_near_school_like(graph, u, v):
            speed = min(speed, 10.0)
        if speed < base_speed:
            rows.append({"edge_u": int(u), "edge_v": int(v), "avg_speed_kmh": speed})
    return pd.DataFrame(rows)


def _merge_traffic_with_survey(base_df, survey_df):
    """
    Combina tráfico base con penalizaciones por encuestas.
    Si ambos coinciden en edge_u/edge_v, se usa la velocidad mínima (más lenta).
    """
    if survey_df is None or survey_df.empty:
        return base_df
    if base_df is None or base_df.empty:
        return survey_df

    base = base_df.copy()
    survey = survey_df.copy()
    for df in (base, survey):
        if "edge_u" in df.columns and "edge_v" in df.columns:
            df["edge_u"] = df["edge_u"].astype(int)
            df["edge_v"] = df["edge_v"].astype(int)

    merged = base.merge(survey, on=["edge_u", "edge_v"], how="outer", suffixes=("_base", "_survey"))

    def pick_speed(row):
        speeds = []
        if pd.notnull(row.get("avg_speed_kmh_base")):
            speeds.append(float(row["avg_speed_kmh_base"]))
        if pd.notnull(row.get("avg_speed_kmh_survey")):
            speeds.append(float(row["avg_speed_kmh_survey"]))
        return min(speeds) if speeds else None

    merged["avg_speed_kmh"] = merged.apply(pick_speed, axis=1)
    merged["timestamp"] = merged.get("timestamp_base", pd.NA)
    if "timestamp_survey" in merged.columns:
        merged["timestamp"] = merged["timestamp"].fillna(merged["timestamp_survey"])
    merged["slot"] = pd.NA
    merged = merged[["edge_u", "edge_v", "avg_speed_kmh", "timestamp", "slot"]]
    merged = merged.dropna(subset=["avg_speed_kmh"])
    return merged


def _normalize(text: str) -> str:
    text = text.lower()
    return "".join(c for c in unicodedata.normalize("NFD", text) if unicodedata.category(c) != "Mn")


def _edge_near_school_like(graph, u, v, radius_deg=0.0018):
    """
    Si el nombre de los nodos/aristas sugiere colegio/escuela o hay POIs cacheados con ese nombre cerca.
    """
    nodes = [graph.nodes[u], graph.nodes[v]]
    names = [str(graph.edges[u, v, 0].get("name") or "").lower()] if graph.has_edge(u, v, 0) else []
    for n in nodes:
        if "name" in n:
            names.append(str(n.get("name") or "").lower())
    if any("colegio" in n or "escuela" in n for n in names):
        return True
    if pois_cache:
        ux, uy = nodes[0]["x"], nodes[0]["y"]
        vx, vy = nodes[1]["x"], nodes[1]["y"]
        cx, cy = (ux + vx) / 2, (uy + vy) / 2
        for p in pois_cache:
            pname = f"{p.get('name','')}{p.get('nombre','')}".lower()
            if "colegio" not in pname and "escuela" not in pname:
                continue
            plat = _safe_float(p.get("lat"))
            plon = _safe_float(p.get("lon"))
            if plat is None or plon is None:
                continue
            dx = cx - plon
            dy = cy - plat
            if dx * dx + dy * dy <= radius_deg * radius_deg:
                return True
    return False


def _slot_to_hour(slot: Optional[str]) -> Optional[str]:
    return None  # horarios deshabilitados


def _slot_factor(slot: Optional[str]) -> float:
    return 1.0


def _slot_key_from_text(text: str) -> str:
    txt = _normalize(text or "")
    if "manana" in txt or "mañana" in txt:
        return "manana"
    if "tarde" in txt:
        return "tarde"
    if "noche" in txt:
        return "noche"
    return "tarde"

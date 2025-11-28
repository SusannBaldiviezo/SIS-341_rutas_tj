from __future__ import annotations

from typing import Dict, List, Optional

import pandas as pd
from sklearn.feature_extraction.text import CountVectorizer

SPANISH_STOPWORDS = {
    "de",
    "la",
    "que",
    "el",
    "en",
    "y",
    "a",
    "los",
    "del",
    "se",
    "las",
    "por",
    "un",
    "para",
    "con",
    "no",
    "una",
    "su",
    "al",
    "lo",
    "es",
    "más",
    "pero",
    "sus",
    "le",
    "ya",
    "o",
    "como",
    "si",
    "sí",
}

POSITIVE_WORDS = {"rápido", "fluido", "seguro", "bien", "cómodo", "libre"}
NEGATIVE_WORDS = {"lento", "embotellado", "peligroso", "mal", "tráfico", "accidente"}


def load_survey_responses(csv_path) -> Optional[pd.DataFrame]:
    try:
        return pd.read_csv(csv_path)
    except Exception:
        return None


def summarize_survey_texts(df: pd.DataFrame, top_k: int = 10) -> Dict:
    if "texto" not in df.columns:
        # Esperamos una columna llamada texto
        text_col = df.columns[0]
        df = df.rename(columns={text_col: "texto"})

    texts = df["texto"].dropna().astype(str).tolist()
    if not texts:
        return {"sentiment_score": 0.0, "top_keywords": [], "bigrams": []}

    sentiment_score = quick_sentiment_score(texts)
    top_keywords = extract_ngrams(texts, ngram_range=(1, 1), top_k=top_k)
    bigrams = extract_ngrams(texts, ngram_range=(2, 2), top_k=top_k)

    return {
        "sentiment_score": sentiment_score,
        "top_keywords": top_keywords,
        "bigrams": bigrams,
    }


def quick_sentiment_score(texts: List[str]) -> float:
    """
    Puntaje simple: (#pos - #neg) / total_palabras
    """
    total_words = 0
    score = 0
    for text in texts:
        tokens = tokenize(text)
        total_words += len(tokens)
        for tok in tokens:
            if tok in POSITIVE_WORDS:
                score += 1
            if tok in NEGATIVE_WORDS:
                score -= 1
    if total_words == 0:
        return 0.0
    return round(score / total_words, 4)


def extract_ngrams(texts: List[str], ngram_range=(1, 1), top_k: int = 10) -> List[str]:
    vectorizer = CountVectorizer(
        stop_words=SPANISH_STOPWORDS, ngram_range=ngram_range, max_features=1000
    )
    counts = vectorizer.fit_transform(texts)
    sums = counts.sum(axis=0).A1
    tokens = vectorizer.get_feature_names_out()
    freq = list(zip(tokens, sums))
    freq.sort(key=lambda x: x[1], reverse=True)
    return [w for w, _ in freq[:top_k]]


def tokenize(text: str) -> List[str]:
    return [
        tok.strip(".,;:!¿?()[]\"'").lower()
        for tok in text.split()
        if tok.strip()
    ]

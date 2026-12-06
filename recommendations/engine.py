"""
DI (AI) component: ranks courts with scikit-learn.

This module knows nothing about Django, views or templates (NFR-19),
so the ranking algorithm can be replaced without touching the rest of the app.
"""

from sklearn.feature_extraction import DictVectorizer
from sklearn.neighbors import NearestNeighbors


def rank_courts(courts, target, limit=5):
    """
    courts: list of {"id": int, "features": {name: number}}
    target: {name: number} - the "ideal court" for this user
    Returns [(court_id, distance), ...] ordered from best to worst match.
    """
    if not courts:
        return []

    vectorizer = DictVectorizer(sparse=False)
    X = vectorizer.fit_transform([court["features"] for court in courts])
    target_vector = vectorizer.transform([target])

    model = NearestNeighbors(n_neighbors=min(limit, len(courts)))
    model.fit(X)
    distances, indexes = model.kneighbors(target_vector)

    return [
        (courts[i]["id"], float(distance))
        for distance, i in zip(distances[0], indexes[0])
    ]

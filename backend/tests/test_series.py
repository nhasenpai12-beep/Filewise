"""Lists shouldn't fill up with sequels."""

from app.data import load_dataset
from app.recommenders.hybrid import PER_SERIES, Recommender
from scripts.build_series import find_series


def film(number, **facts):
    return {"movieId": str(number), "imdbId": f"tt{number}", **facts}


def test_films_are_joined_by_sequels_and_series_names():
    series = find_series([
        film(1, before=["tt2"], series=["list of Pixar films"]),
        film(2, series=["Toys"]),
        film(3, series=["Toys"]),
        film(4, series=["list of Pixar films"]),
        film(6, title="Toys"),
        film(5, after=["tt999"]),  # follows a film we don't have
    ])
    assert series == {"1": "1", "2": "1", "3": "1", "6": "1"}


def test_a_list_holds_two_of_a_series_at_most(tmp_path):
    films = range(1, 8)
    (tmp_path / "movies.csv").write_text(
        "movieId,title,genres\n" + "".join(f"{f},Film {f} (2000),Drama\n" for f in films)
    )
    (tmp_path / "ratings.csv").write_text(
        "userId,movieId,rating,timestamp\n"
        + "".join(f"{user},{f},5,0\n" for f in films for user in range(40 - f))
    )
    data = load_dataset(tmp_path)
    assert len(Recommender(data).rank(0, [], "hybrid", 4).rows) == 4
    (tmp_path / "series.csv").write_text("movieId,seriesId\n1,1\n2,1\n3,1\n4,1\n5,1\n")
    data = load_dataset(tmp_path)
    for method in ("hybrid", "collaborative", "content_based"):
        rows = Recommender(data).rank(0, [], method, 4).rows
        assert len(rows) == 4 and {5, 6} <= set(rows)
        assert sum(1 for row in rows if data.movies[row].id in data.series) == PER_SERIES

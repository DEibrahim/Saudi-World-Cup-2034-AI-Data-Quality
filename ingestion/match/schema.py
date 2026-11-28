"""Column contract for the match domain.

Bronze stores every source column as a string to preserve raw values; Silver
applies the typed contract defined in docs/data-dictionary/DATA_DICTIONARY.md.
"""

EXPECTED_COLUMNS = (
    "match_id",
    "home_team_id",
    "away_team_id",
    "match_date",
    "match_time",
    "stadium_id",
    "home_team_score",
    "away_team_score",
    "match_status",
    "match_duration_min",
)
PRIMARY_KEY = "match_id"
CLASSIFICATION = "SYNTHETIC"

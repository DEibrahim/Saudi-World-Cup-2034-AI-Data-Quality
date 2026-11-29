"""Raw column contract for the Kaggle FIFA World Cup 1990-2022 dataset."""

EXPECTED_COLUMNS = (
    "match_id",
    "year",
    "stage",
    "home_team",
    "away_team",
    "home_goals",
    "away_goals",
    "total_goals",
    "result",
    "venue",
)
PRIMARY_KEY = "match_id"
CLASSIFICATION = "PUBLIC_HISTORICAL"

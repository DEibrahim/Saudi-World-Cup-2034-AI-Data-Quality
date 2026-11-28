"""Column contract for the transportation domain."""

EXPECTED_COLUMNS = (
    "trip_id",
    "vehicle_id",
    "route_id",
    "origin",
    "destination",
    "departure_ts",
    "arrival_ts",
    "passenger_count",
    "match_id",
    "transport_status",
)
PRIMARY_KEY = "trip_id"
CLASSIFICATION = "SYNTHETIC"

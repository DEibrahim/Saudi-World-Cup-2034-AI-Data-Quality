"""Column contract for the stadium attendance / ticket domain."""

EXPECTED_COLUMNS = (
    "ticket_id",
    "match_id",
    "stadium_id",
    "ticket_status",
    "entry_timestamp",
    "reported_attendance_count",
)
PRIMARY_KEY = "ticket_id"
CLASSIFICATION = "SYNTHETIC"

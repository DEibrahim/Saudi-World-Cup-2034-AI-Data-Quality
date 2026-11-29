# Data Sources and Attribution

| Dataset | Classification | Source | License | Attribution |
|---|---|---|---|---|
| `match`, `stadium`, `attendance_ticket`, `transportation_trip` | SYNTHETIC | Local generators (`data_generation/`) | N/A | Generated for this educational project; no real operational data. |
| `match_history` | PUBLIC_HISTORICAL | Kaggle: `sarveshchhetri/fifa-world-cup-dataset-19902022` | **CC BY-SA 4.0** | Sarvesh Chhetri, *FIFA World Cup Dataset (1990–2022)*. Source: https://www.kaggle.com/datasets/sarveshchhetri/fifa-world-cup-dataset-19902022 |

## Historical data details

- 335 matches, tournament years 1990–2022 (includes 2014, 2018, 2022).
- Fields used: `match_id`, `year`, `stage`, `home_team`, `away_team`, `home_goals`, `away_goals`, `total_goals`, `result`, `venue`.
- Exact dates, kickoff times, and durations are **not** in the source and are not fabricated.
- Downloaded with `python -m scripts.download_history` using a local `~/.kaggle/kaggle.json`; no credentials are committed.
- The raw CSV is git-ignored; a 20-row sample is kept in `data/sample/match_history_sample.csv` for reproducible tests.

## Independence notice

This project is an independent educational simulation. It is not affiliated with FIFA or any official World Cup 2034 organization. Historical data is used only to demonstrate ingestion of a real public dataset; all 2034 operational records remain synthetic.

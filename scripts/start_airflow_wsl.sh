#!/usr/bin/env bash
# Start the SWC2034 Airflow standalone server detached from the calling shell.
# Run inside WSL Ubuntu from the repository root:
#   bash scripts/start_airflow_wsl.sh
set -euo pipefail

# WSL launched from PowerShell can inherit a Windows-style HOME; pin it.
export HOME=/home/tetsu

cd /mnt/d/OpenCode/DataEngineerAi
source "$HOME/.local/bin/env"
source .venv-airflow312/bin/activate

export AIRFLOW_HOME=/tmp/airflow_swc2034
export AIRFLOW__CORE__DAGS_FOLDER=/mnt/d/OpenCode/DataEngineerAi/orchestration/dags
export SPARK_LOCAL_IP=127.0.0.1

nohup airflow standalone > /tmp/airflow_standalone.log 2>&1 < /dev/null &
echo "Airflow starting -> http://localhost:8080 (log: /tmp/airflow_standalone.log)"

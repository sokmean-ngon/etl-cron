#!/bin/bash

# =========================
# Config (from ENV)
# =========================
CRON_TIME=${CRON_TIME:-"02:00"}
WEBHOOK_URL=${WEBHOOK_URL:-""}

echo "Starting ETL scheduler..."
echo "Run time: $CRON_TIME"
echo "Webhook: ${WEBHOOK_URL:-disabled}"

# =========================
# Webhook Sender (SAFE JSON)
# =========================
send_webhook() {
    local status="$1"
    local message="$2"
    local duration="$3"
    local output="$4"

    if [ -z "$WEBHOOK_URL" ]; then
        return
    fi

    # Escape output (quotes + newline)
    SAFE_OUTPUT=$(echo "$output" | tail -n 20 | sed ':a;N;$!ba;s/\n/\\n/g' | sed 's/"/\\"/g')

    JSON=$(cat <<EOF
{
  "status": "$status",
  "message": "$message",
  "database": "$MYSQL_DB",
  "duration_seconds": $duration,
  "output": "$SAFE_OUTPUT",
  "timestamp": "$(date '+%Y-%m-%d %H:%M:%S')"
}
EOF
)

    echo "Sending webhook:"
    echo "$JSON"

    curl -s -X POST "$WEBHOOK_URL" \
        -H "Content-Type: application/json" \
        -d "$JSON" \
        --retry 3 --retry-delay 5
}

# =========================
# Main Loop (Scheduler)
# =========================
while true; do
    NOW=$(date +%H:%M)

    if [ "$NOW" = "$CRON_TIME" ]; then
        START_TIME=$(date +%s)

        echo "[$(date)] ETL START"

        # 🔔 Notify start
        send_webhook "STARTED" "ETL job started" 0 ""

        # Run ETL
        OUTPUT=$(python /app/etl.py 2>&1)
        EXIT_CODE=$?

        END_TIME=$(date +%s)
        DURATION=$((END_TIME - START_TIME))

        echo "$OUTPUT"

        if [ $EXIT_CODE -eq 0 ]; then
            STATUS="SUCCESS"
            MESSAGE="ETL completed in ${DURATION}s"
        else
            STATUS="FAILED"
            MESSAGE="ETL failed in ${DURATION}s"
        fi

        echo "[$(date)] ETL $STATUS"

        # 🔔 Notify finish
        send_webhook "$STATUS" "$MESSAGE" "$DURATION" "$OUTPUT"

        # Prevent duplicate run within same minute
        sleep 60
    fi

    sleep 30
done
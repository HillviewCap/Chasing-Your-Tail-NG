#!/bin/bash

# Chasing Your Tail - Backup Log Rotation Script
# Manages backup logs with intelligent retention policies
# Compresses old logs and maintains a clean log directory

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
LOG_DIR="$SCRIPT_DIR/backup_logs"
ARCHIVE_DIR="$LOG_DIR/archive"
CONFIG_FILE="$SCRIPT_DIR/config.json"

# Default retention settings
HOURLY_KEEP=24    # Keep hourly logs for 24 hours
DAILY_KEEP=7      # Keep daily logs for 7 days
WEEKLY_KEEP=4     # Keep weekly logs for 4 weeks
MAX_LOGS=50       # Maximum total logs to keep
MAX_AGE_DAYS=30   # Delete logs older than this

# Create archive directory if it doesn't exist
mkdir -p "$ARCHIVE_DIR"

# Read configuration if available
if [[ -f "$CONFIG_FILE" ]]; then
    CONFIG=$(python3 -c "
import json
import sys
try:
    with open('$CONFIG_FILE', 'r') as f:
        config = json.load(f)
    retention = config.get('backup_log_retention', {})
    print(f\"{retention.get('hourly_keep', $HOURLY_KEEP)}|{retention.get('daily_keep', $DAILY_KEEP)}|{retention.get('weekly_keep', $WEEKLY_KEEP)}|{retention.get('max_logs', $MAX_LOGS)}\")
except Exception:
    print(f'$HOURLY_KEEP|$DAILY_KEEP|$WEEKLY_KEEP|$MAX_LOGS')
" 2>/dev/null) || CONFIG="$HOURLY_KEEP|$DAILY_KEEP|$WEEKLY_KEEP|$MAX_LOGS"
    
    IFS='|' read -r HOURLY_KEEP DAILY_KEEP WEEKLY_KEEP MAX_LOGS <<< "$CONFIG"
fi

echo "[$(date '+%Y-%m-%d %H:%M:%S')] Starting backup log rotation..."

# Function to get file timestamp in seconds
get_file_timestamp() {
    local file="$1"
    stat -c %Y "$file" 2>/dev/null || echo 0
}

# Step 1: Delete logs older than MAX_AGE_DAYS
find "$LOG_DIR" -maxdepth 1 -name "backup_*.log" -mtime +$MAX_AGE_DAYS -delete 2>/dev/null || true
find "$ARCHIVE_DIR" -name "backup_*.log.gz" -mtime +$MAX_AGE_DAYS -delete 2>/dev/null || true

# Step 2: Compress logs older than 1 day
find "$LOG_DIR" -maxdepth 1 -name "backup_*.log" -mtime +1 -exec gzip -9 {} \; -exec mv {}.gz "$ARCHIVE_DIR/" \; 2>/dev/null || true

# Step 3: Smart retention for recent logs
CURRENT_TIME=$(date +%s)
HOUR_AGO=$((CURRENT_TIME - 3600))
DAY_AGO=$((CURRENT_TIME - 86400))
WEEK_AGO=$((CURRENT_TIME - 604800))

# Arrays to track which logs to keep
declare -A KEEP_LOGS
declare -A HOURLY_KEPT
declare -A DAILY_KEPT
declare -A WEEKLY_KEPT

# Process all log files
for logfile in "$LOG_DIR"/backup_*.log; do
    [[ -f "$logfile" ]] || continue
    
    FILE_TIME=$(get_file_timestamp "$logfile")
    FILE_AGE=$((CURRENT_TIME - FILE_TIME))
    
    # Extract date components from filename
    BASENAME=$(basename "$logfile")
    if [[ $BASENAME =~ backup_([0-9]{4})([0-9]{2})([0-9]{2})_([0-9]{2})([0-9]{2}) ]]; then
        YEAR="${BASH_REMATCH[1]}"
        MONTH="${BASH_REMATCH[2]}"
        DAY="${BASH_REMATCH[3]}"
        HOUR="${BASH_REMATCH[4]}"
        
        # Keep all logs from last hour
        if [[ $FILE_AGE -lt 3600 ]]; then
            KEEP_LOGS["$logfile"]=1
        
        # Keep one per hour for last 24 hours
        elif [[ $FILE_AGE -lt 86400 ]]; then
            HOUR_KEY="${YEAR}${MONTH}${DAY}_${HOUR}"
            if [[ -z "${HOURLY_KEPT[$HOUR_KEY]:-}" ]]; then
                KEEP_LOGS["$logfile"]=1
                HOURLY_KEPT["$HOUR_KEY"]=1
            fi
        
        # Keep one per day for last 7 days
        elif [[ $FILE_AGE -lt 604800 ]]; then
            DAY_KEY="${YEAR}${MONTH}${DAY}"
            if [[ -z "${DAILY_KEPT[$DAY_KEY]:-}" ]]; then
                KEEP_LOGS["$logfile"]=1
                DAILY_KEPT["$DAY_KEY"]=1
            fi
        
        # Keep one per week for last 30 days
        elif [[ $FILE_AGE -lt 2592000 ]]; then
            WEEK_NUM=$(date -d "@$FILE_TIME" +%Y%U)
            if [[ -z "${WEEKLY_KEPT[$WEEK_NUM]:-}" ]]; then
                KEEP_LOGS["$logfile"]=1
                WEEKLY_KEPT["$WEEK_NUM"]=1
            fi
        fi
    fi
done

# Delete logs not marked for keeping
for logfile in "$LOG_DIR"/backup_*.log; do
    [[ -f "$logfile" ]] || continue
    if [[ -z "${KEEP_LOGS[$logfile]:-}" ]]; then
        rm -f "$logfile"
    fi
done

# Step 4: Enforce maximum log count
LOG_COUNT=$(ls -1 "$LOG_DIR"/backup_*.log 2>/dev/null | wc -l)
if [[ $LOG_COUNT -gt $MAX_LOGS ]]; then
    ls -1t "$LOG_DIR"/backup_*.log | tail -n +$((MAX_LOGS + 1)) | xargs -r rm -f
fi

# Step 5: Clean up empty archive directory
rmdir "$ARCHIVE_DIR" 2>/dev/null || true

# Report statistics
CURRENT_LOGS=$(ls -1 "$LOG_DIR"/backup_*.log 2>/dev/null | wc -l)
ARCHIVED_LOGS=$(ls -1 "$ARCHIVE_DIR"/backup_*.log.gz 2>/dev/null | wc -l)
TOTAL_SIZE=$(du -sh "$LOG_DIR" 2>/dev/null | cut -f1)

echo "[$(date '+%Y-%m-%d %H:%M:%S')] Rotation complete:"
echo "  Current logs: $CURRENT_LOGS"
echo "  Archived logs: $ARCHIVED_LOGS"
echo "  Total size: $TOTAL_SIZE"
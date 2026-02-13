#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"

SHOW_HELP=0
INCLUDE_DATA=0
MSG=""

while [[ $# -gt 0 ]]; do
  case "$1" in
    -h|--help)
      SHOW_HELP=1
      shift
      ;;
    --with-data)
      INCLUDE_DATA=1
      shift
      ;;
    -m|--message)
      if [[ $# -lt 2 ]]; then
        echo "Error: --message requires text"
        exit 1
      fi
      MSG="$2"
      shift 2
      ;;
    *)
      if [[ -z "$MSG" ]]; then
        MSG="$1"
      else
        MSG="$MSG $1"
      fi
      shift
      ;;
  esac
done

if [[ "$SHOW_HELP" -eq 1 ]]; then
  cat <<'EOF'
Usage:
  backup [message]
  backup --message "text"
  backup --with-data [message]

Options:
  --with-data   Also backup .data/records.json and .data/tags.json
                into tracked folder backup_data/.
  -h, --help    Show this help.
EOF
  exit 0
fi

if [[ "$INCLUDE_DATA" -eq 1 ]]; then
  mkdir -p backup_data
  if [[ -f .data/records.json ]]; then
    cp .data/records.json backup_data/records.json
  fi
  if [[ -f .data/tags.json ]]; then
    cp .data/tags.json backup_data/tags.json
  fi
fi

git add -A
if git diff --cached --quiet; then
  echo "No changes to backup."
  echo "Hint: app runtime data in .data/ is ignored."
  echo "Use: backup --with-data"
  exit 0
fi

if [[ -z "$MSG" ]]; then
  MSG="backup $(date '+%Y-%m-%d %H:%M:%S')"
fi

git commit -m "$MSG"
git push
echo "Backup pushed."

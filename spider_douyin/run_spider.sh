#!/usr/bin/env bash
set -euo pipefail

# Cookie 配置（直接在这里粘贴你登录后的 Cookie，然后直接 ./run_spider.sh 启动）
# 注意：Cookie 里通常包含空格/分号，请务必用单引号包住，例如：
# DY_COOKIES_DEFAULT='odin_tt=...; passport_csrf_token=...; ...'
# DY_LIVE_COOKIES_DEFAULT='...'
DY_COOKIES_DEFAULT=''
DY_LIVE_COOKIES_DEFAULT=''

# 如需在脚本内固定 OCR 用的 Key，也可填这里（不建议提交到仓库）
OPENAI_API_KEY_DEFAULT=''

# 允许通过环境变量覆盖默认值
DY_COOKIES="${DY_COOKIES:-$DY_COOKIES_DEFAULT}"
DY_LIVE_COOKIES="${DY_LIVE_COOKIES:-$DY_LIVE_COOKIES_DEFAULT}"
OPENAI_API_KEY="${OPENAI_API_KEY:-$OPENAI_API_KEY_DEFAULT}"
COOKIE_FILE=""
LIVE_COOKIE_FILE=""


QUERY="视觉UI风格"
COUNT=20
SKIP_STYLE=0
# 默认不启用图片文字提取（需要额外配置 OPENAI_API_KEY）
EXTRACT_IMAGES=0
NOTE_IDS=""
SAVE_MODE="json"
OUTPUT_NAME=""
WORKERS=32
DEFAULT_OPENAI_BASE_URL="http://14.103.60.158:3001/"
DEFAULT_MODEL="gemini-2.5-flash"
# 如需启用 --extract-images，请通过环境变量或 .env 提供 OPENAI_API_KEY
OPENAI_API_KEY=""


print_usage() {
  cat <<'EOF'
Usage: ./run_spider.sh [options]

Options:
  -q, --query QUERY         specify the search keyword (default: 视觉UI风格)
  -n, --count COUNT         number of works to crawl (default: 20)
  --cookie COOKIE           set DY_COOKIES for crawler (overrides .env)
  --cookie-file PATH        read crawler cookie from file (overrides .env)
  --live-cookie COOKIE      set DY_LIVE_COOKIES for live features (overrides .env)
  --live-cookie-file PATH   read live cookie from file (overrides .env)
  --no-style-analysis       skip the LLM-based enrichment step (kept for compatibility)
  --extract-images          after crawling, run analyze_images.py to extract text from images/covers
  --no-extract-images       skip analyze_images.py image text extraction
  --note-ids ID1,ID2        pass these comma-separated work IDs to analyze_images (requires --extract-images)
  --save-mode MODE          choose output mode for main.py (json, excel, all, media, etc.; default: json)
  --output-name NAME        override output file name prefix (default: auto timestamp)
  --workers N               number of concurrent image analyzers (default: 32)
  -h, --help                show this message
EOF
}


while [[ $# -gt 0 ]]; do
  case "$1" in
    -q|--query)
      QUERY="$2"
      shift 2
      ;;
    -n|--count)
      COUNT="$2"
      shift 2
      ;;
    --cookie)
      DY_COOKIES="$2"
      shift 2
      ;;
    --cookie-file)
      COOKIE_FILE="$2"
      shift 2
      ;;
    --live-cookie)
      DY_LIVE_COOKIES="$2"
      shift 2
      ;;
    --live-cookie-file)
      LIVE_COOKIE_FILE="$2"
      shift 2
      ;;
    --no-style-analysis)
      SKIP_STYLE=1
      shift
      ;;
    --extract-images)
      EXTRACT_IMAGES=1
      shift
      ;;
    --no-extract-images)
      EXTRACT_IMAGES=0
      shift
      ;;
    --note-ids)
      NOTE_IDS="$2"
      shift 2
      ;;
    --save-mode)
      SAVE_MODE="$2"
      shift 2
      ;;
    --output-name)
      OUTPUT_NAME="$2"
      shift 2
      ;;
    --workers)
      WORKERS="$2"
      shift 2
      ;;
    -h|--help)
      print_usage
      exit 0
      ;;
    *)
      echo "Unknown option: $1" >&2
      print_usage
      exit 1
      ;;
  esac
done


if [[ "$SKIP_STYLE" -eq 1 ]]; then
  export SKIP_STYLE_ANALYSIS=1
fi


echo "Launching DouYin_Spider with query='$QUERY', count=$COUNT, skip-style=$SKIP_STYLE"

if [[ -n "$COOKIE_FILE" ]]; then
  if [[ ! -f "$COOKIE_FILE" ]]; then
    echo "Error: --cookie-file not found: $COOKIE_FILE" >&2
    exit 1
  fi
  DY_COOKIES="$(tr -d '\n' < "$COOKIE_FILE")"
fi
if [[ -n "$LIVE_COOKIE_FILE" ]]; then
  if [[ ! -f "$LIVE_COOKIE_FILE" ]]; then
    echo "Error: --live-cookie-file not found: $LIVE_COOKIE_FILE" >&2
    exit 1
  fi
  DY_LIVE_COOKIES="$(tr -d '\n' < "$LIVE_COOKIE_FILE")"
fi

if [[ -z "${DY_COOKIES:-}" ]]; then
  echo "Error: DY_COOKIES is empty. Please set it in .env (recommended) or pass --cookie/--cookie-file." >&2
  exit 1
fi

if [[ -n "${DY_COOKIES:-}" ]]; then
  export DY_COOKIES="$DY_COOKIES"
fi
if [[ -n "${DY_LIVE_COOKIES:-}" ]]; then
  export DY_LIVE_COOKIES="$DY_LIVE_COOKIES"
fi


OPENAI_BASE_URL="${OPENAI_BASE_URL:-$DEFAULT_OPENAI_BASE_URL}"
MODEL="${MODEL:-$DEFAULT_MODEL}"
if [[ "$EXTRACT_IMAGES" -eq 1 ]]; then
  if [[ -z "${OPENAI_API_KEY:-}" ]]; then
    echo "Error: OPENAI_API_KEY is empty. Set env OPENAI_API_KEY or fill OPENAI_API_KEY_DEFAULT in run_spider.sh (or use --no-extract-images)." >&2
    exit 1
  fi
fi


if [[ -z "$OUTPUT_NAME" ]]; then
  timestamp=$(date +%Y%m%d%H%M%S)
  safe_query="${QUERY// /_}"
  safe_query="${safe_query//\//_}"
  OUTPUT_NAME="${safe_query}_${timestamp}"
fi


python main.py --query "$QUERY" --count "$COUNT" --save "$SAVE_MODE" --workers "$WORKERS" --output-name "$OUTPUT_NAME"


JSON_DIR="datas/json_datas"
OUTPUT_FILE="$JSON_DIR/$OUTPUT_NAME.json"
NO_IMG_FILE="$JSON_DIR/${OUTPUT_NAME}_no_images.json"
if [[ -f "$OUTPUT_FILE" ]]; then
  python - <<PY
import json, os
source = os.path.abspath(os.path.join("$OUTPUT_FILE"))
target = os.path.abspath(os.path.join("$NO_IMG_FILE"))
with open(source, "r", encoding="utf-8") as f:
    data = json.load(f)
def strip_base64(obj):
    if isinstance(obj, dict):
        return {k: strip_base64(v) for k, v in obj.items() if not (isinstance(k, str) and k.endswith("_base64"))}
    if isinstance(obj, list):
        return [strip_base64(x) for x in obj]
    return obj
sanitized = strip_base64(data)
with open(target, "w", encoding="utf-8") as f:
    json.dump(sanitized, f, ensure_ascii=False, indent=2)
print(f"Saved image-free JSON to {target}")
PY
else
  echo "Warning: expected JSON output $OUTPUT_FILE not found; skipping sanitized copy."
fi


if [[ "$EXTRACT_IMAGES" -eq 1 ]]; then
  if [[ ! -f "$OUTPUT_FILE" ]]; then
    echo "Error: expected JSON output $OUTPUT_FILE not found; cannot run analyze_images.py" >&2
    exit 2
  fi
  echo "Running analyze_images.py to extract image text..."
  note_args=()
  if [[ -n "$NOTE_IDS" ]]; then
    IFS=',' read -r -a parsed_ids <<< "$NOTE_IDS"
    note_args+=(--note-ids "${parsed_ids[@]}")
  fi
  EXTRACT_OUTPUT_NAME="${OUTPUT_NAME}_extract_texts"
  EXTRACT_OUTPUT_FILE="$JSON_DIR/${EXTRACT_OUTPUT_NAME}.json"
  note_args+=(--output-dir "$JSON_DIR" --output-name "$EXTRACT_OUTPUT_NAME" --input-file "$OUTPUT_FILE")
  OPENAI_BASE_URL="$OPENAI_BASE_URL" \
  OPENAI_API_KEY="$OPENAI_API_KEY" \
  MODEL="$MODEL" \
  WORKERS="$WORKERS" \
  python analyze_images.py "${note_args[@]}"

  # Merge extracted texts back into the original works JSON for easier downstream use.
  if [[ -f "$EXTRACT_OUTPUT_FILE" ]]; then
    python - <<PY
import json
from pathlib import Path

works_path = Path("$OUTPUT_FILE")
extract_path = Path("$EXTRACT_OUTPUT_FILE")
no_img_path = Path("$NO_IMG_FILE")

with works_path.open(encoding="utf-8") as f:
    works = json.load(f)
with extract_path.open(encoding="utf-8") as f:
    extracted = json.load(f)

by_id = {}
for r in extracted:
    if isinstance(r, dict) and r.get("work_id"):
        by_id[str(r["work_id"])] = r

for w in works:
    if not isinstance(w, dict):
        continue
    work_id = str(w.get("work_id") or "")
    if not work_id:
        continue
    r = by_id.get(work_id)
    if not r:
        continue
    w["ocr_text"] = r.get("extracted_text") or ""
    w["ocr_images"] = r.get("images_analyzed") or []

tmp = works_path.with_suffix(".tmp")
with tmp.open("w", encoding="utf-8") as f:
    json.dump(works, f, ensure_ascii=False, indent=2)
tmp.replace(works_path)
print(f"Wrote OCR results into {works_path} (keys: ocr_text, ocr_images)")

if no_img_path.exists():
    def strip_base64(obj):
        if isinstance(obj, dict):
            return {k: strip_base64(v) for k, v in obj.items() if not (isinstance(k, str) and k.endswith("_base64"))}
        if isinstance(obj, list):
            return [strip_base64(x) for x in obj]
        return obj
    sanitized = strip_base64(works)
    tmp2 = no_img_path.with_suffix(".tmp")
    with tmp2.open("w", encoding="utf-8") as f:
        json.dump(sanitized, f, ensure_ascii=False, indent=2)
    tmp2.replace(no_img_path)
    print(f"Updated {no_img_path} (kept OCR results, removed *_base64)")
PY
  else
    echo "Warning: expected OCR output $EXTRACT_OUTPUT_FILE not found; skipping merge."
  fi
fi

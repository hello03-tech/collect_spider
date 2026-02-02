#!/usr/bin/env bash
set -euo pipefail

# 一键启动爬虫（对齐 README.md / config.ini 的配置方式）
#
# 说明：
# - 爬虫运行依赖 config.ini；本脚本可通过命令行参数快速覆盖常用配置
# - 抖音爬虫需要 cookies（douyin_cookies.txt）；脚本会在文件缺失/为空时写入默认值
# - TikTok 默认走“远程搜索/解析服务”；本地接口兜底时可能需要 tiktok_cookies.json（可自动尝试刷新）
# - 如需长期使用，请替换脚本内的默认 cookies，并避免提交到公共仓库

ROOT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT_DIR"

# Load .env if present (optional)
if [[ -f ".env" ]]; then
  set -a
  # shellcheck disable=SC1091
  source ".env"
  set +a
fi

# Python 解释器选择（启用 venv 后会自动切到 venv 的 python）
PYTHON_BIN="python3"

# 快捷配置（可直接在脚本里改；留空则使用 config.ini）
# - KEY/QUERY: 爬取关键字（支持逗号分隔多个关键字；脚本里写 KEY 或 DEFAULT_QUERY 都行）
# - COUNT: 每个关键字每个平台最多抓取条数（映射到 Crawlers.Max_items）
DEFAULT_KEY=""
DEFAULT_QUERY=""
DEFAULT_COUNT=""
if [[ -z "${DEFAULT_QUERY}" && -n "${DEFAULT_KEY}" ]]; then
  DEFAULT_QUERY="${DEFAULT_KEY}"
fi
QUERY="${QUERY:-$DEFAULT_QUERY}"
COUNT="${COUNT:-$DEFAULT_COUNT}"

MODE="test"                    # test | server
KEYWORDS_EN=""                 # 覆盖 config.ini 的 Keywords_english
KEYWORDS_ZH=""                 # 覆盖 config.ini 的 Keywords_chinese
ENABLE_TIKTOK=""               # True/False（空表示不改）
ENABLE_YOUTUBE=""              # True/False（空表示不改）
ENABLE_DOUYIN=""               # True/False（空表示不改）
MAX_THREAD=""                  # 覆盖 Max_thread
MAX_PAGE=""                    # 覆盖 Max_page
MAX_ITEMS=""                   # 覆盖 Max_items
TIKTOK_REMOTE_URL=""           # 覆盖 Tiktok_search_remote_url
TIKTOK_REMOTE_COOKIE=""        # 覆盖 Tiktok_search_remote_cookie

USE_VENV=1
SKIP_INSTALL=0
OVERWRITE_COOKIES=0

# Cookie 配置（优先级：环境变量 > 已存在文件）
#
# 你也可以把 cookie 直接写在脚本里（避免单独维护文件）：
#   read -r -d '' DOUYIN_COOKIES <<'EOF'
#   ttwid=...; msToken=...;
#   EOF
#
DOUYIN_COOKIES="${DOUYIN_COOKIES:-}"
TIKTOK_COOKIES_JSON="${TIKTOK_COOKIES_JSON:-}"

print_usage() {
  cat <<'EOF'
Usage: ./run_spider.sh [options]

Options:
  -m, --mode MODE                  run mode for storage (test|server) (default: test)
  -q, --query QUERY                override keyword(s) (comma-separated); sets both keywords-en/keywords-zh
  -n, --count COUNT                override Crawlers.Max_items (max items per keyword per platform)
  --keywords-en "a,b,c"            override Crawlers.Keywords_english
  --keywords-zh "词1,词2"           override Crawlers.Keywords_chinese
  --tiktok / --no-tiktok           enable/disable Crawlers.Tiktok_crawler
  --youtube / --no-youtube         enable/disable Crawlers.Youtube_crawler
  --douyin / --no-douyin           enable/disable Crawlers.Douyin_crawler
  --max-thread N                   override Crawlers.Max_thread
  --max-page N                     override Crawlers.Max_page
  --max-items N                    override Crawlers.Max_items
  --tiktok-remote-url URL          override Crawlers.Tiktok_search_remote_url
  --tiktok-remote-cookie COOKIE    override Crawlers.Tiktok_search_remote_cookie
  --overwrite-cookies              always rewrite douyin_cookies.txt / tiktok_cookies.json from defaults in this script
  --no-venv                        do not create/use .venv
  --skip-install                   skip pip install -r requirements.txt
  -h, --help                       show this message

Examples:
  ./run_spider.sh --mode test --youtube --query "UI,UX" --max-page 3 --count 50
  ./run_spider.sh --mode test --douyin --query "视觉UI" --max-page 1 --count 30
  ./run_spider.sh --mode test --youtube --keywords-en "UI,UX" --max-page 3 --max-items 50
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    -m|--mode)
      MODE="${2:-}"
      shift 2
      ;;
    -q|--query|--key)
      QUERY="${2:-}"
      shift 2
      ;;
    -n|--count)
      COUNT="${2:-}"
      shift 2
      ;;
    --keywords-en)
      KEYWORDS_EN="${2:-}"
      shift 2
      ;;
    --keywords-zh)
      KEYWORDS_ZH="${2:-}"
      shift 2
      ;;
    --tiktok)
      ENABLE_TIKTOK="True"
      shift
      ;;
    --no-tiktok)
      ENABLE_TIKTOK="False"
      shift
      ;;
    --youtube)
      ENABLE_YOUTUBE="True"
      shift
      ;;
    --no-youtube)
      ENABLE_YOUTUBE="False"
      shift
      ;;
    --douyin)
      ENABLE_DOUYIN="True"
      shift
      ;;
    --no-douyin)
      ENABLE_DOUYIN="False"
      shift
      ;;
    --max-thread)
      MAX_THREAD="${2:-}"
      shift 2
      ;;
    --max-page)
      MAX_PAGE="${2:-}"
      shift 2
      ;;
    --max-items)
      MAX_ITEMS="${2:-}"
      shift 2
      ;;
    --tiktok-remote-url)
      TIKTOK_REMOTE_URL="${2:-}"
      shift 2
      ;;
    --tiktok-remote-cookie)
      TIKTOK_REMOTE_COOKIE="${2:-}"
      shift 2
      ;;
    --overwrite-cookies)
      OVERWRITE_COOKIES=1
      shift
      ;;
    --no-venv)
      USE_VENV=0
      shift
      ;;
    --skip-install)
      SKIP_INSTALL=1
      shift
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

if [[ "$MODE" != "test" && "$MODE" != "server" ]]; then
  echo "Invalid --mode: $MODE (expected: test|server)" >&2
  exit 2
fi

if [[ -n "${COUNT}" ]]; then
  if [[ ! "${COUNT}" =~ ^[0-9]+$ ]]; then
    echo "Invalid --count: ${COUNT} (expected non-negative integer)" >&2
    exit 2
  fi
  if [[ -z "${MAX_ITEMS}" ]]; then
    MAX_ITEMS="${COUNT}"
  fi
fi

# If QUERY is provided and keywords-en/zh are not explicitly set, apply it to all platforms
# by setting both Keywords_english and Keywords_chinese.
if [[ -n "${QUERY}" && -z "${KEYWORDS_EN}${KEYWORDS_ZH}" ]]; then
  if [[ "${QUERY}" =~ [[:cntrl:]] ]]; then
    echo "Invalid --query: contains control characters" >&2
    exit 2
  fi
  KEYWORDS_EN="${QUERY}"
  KEYWORDS_ZH="${QUERY}"
fi

if [[ ! -f "config.ini" ]]; then
  echo "config.ini not found in $ROOT_DIR" >&2
  exit 2
fi

ensure_cookie_files() {
  local douyin_file="douyin_cookies.txt"
  local tiktok_file="tiktok_cookies.json"

  if [[ "$OVERWRITE_COOKIES" -eq 1 || ! -s "$douyin_file" ]]; then
    if [[ -n "${DOUYIN_COOKIES}" ]]; then
      printf '%s\n' "$DOUYIN_COOKIES" > "$douyin_file"
    elif [[ -s "$douyin_file" && "$OVERWRITE_COOKIES" -ne 1 ]]; then
      :
    else
      echo "Warning: $douyin_file is missing/empty; Douyin crawler may fail. Set env DOUYIN_COOKIES or edit $douyin_file." >&2
    fi
  fi

  if [[ "$OVERWRITE_COOKIES" -eq 1 || ! -s "$tiktok_file" ]]; then
    if [[ -n "${TIKTOK_COOKIES_JSON}" ]]; then
      printf '%s\n' "$TIKTOK_COOKIES_JSON" > "$tiktok_file"
    elif [[ -s "$tiktok_file" && "$OVERWRITE_COOKIES" -ne 1 ]]; then
      :
    else
      printf '%s\n' "{}" > "$tiktok_file"
    fi
  fi
}

apply_config_overrides() {
  if [[ -z "$KEYWORDS_EN$KEYWORDS_ZH$ENABLE_TIKTOK$ENABLE_YOUTUBE$ENABLE_DOUYIN$MAX_THREAD$MAX_PAGE$MAX_ITEMS$TIKTOK_REMOTE_URL$TIKTOK_REMOTE_COOKIE" ]]; then
    return 0
  fi

  "$PYTHON_BIN" - <<PY
import os
import re
from pathlib import Path

path = Path("config.ini")
text = path.read_text(encoding="utf-8")

updates = [
    ("Crawlers", "Keywords_english", os.environ.get("KEYWORDS_EN", "")),
    ("Crawlers", "Keywords_chinese", os.environ.get("KEYWORDS_ZH", "")),
    ("Crawlers", "Tiktok_crawler", os.environ.get("ENABLE_TIKTOK", "")),
    ("Crawlers", "Youtube_crawler", os.environ.get("ENABLE_YOUTUBE", "")),
    ("Crawlers", "Douyin_crawler", os.environ.get("ENABLE_DOUYIN", "")),
    ("Crawlers", "Max_thread", os.environ.get("MAX_THREAD", "")),
    ("Crawlers", "Max_page", os.environ.get("MAX_PAGE", "")),
    ("Crawlers", "Max_items", os.environ.get("MAX_ITEMS", "")),
    ("Crawlers", "Tiktok_search_remote_url", os.environ.get("TIKTOK_REMOTE_URL", "")),
    ("Crawlers", "Tiktok_search_remote_cookie", os.environ.get("TIKTOK_REMOTE_COOKIE", "")),
]

def set_ini_value(content: str, section: str, key: str, value: str) -> str:
    if value == "":
        return content

    lines = content.splitlines(True)
    out = []
    in_section = False
    section_seen = False
    key_set = False
    section_header = re.compile(r"^\\s*\\[\\s*([^\\]]+)\\s*\\]\\s*$")
    key_line = re.compile(rf"^(\\s*){re.escape(key)}(\\s*=).*?$", re.IGNORECASE)

    for i, line in enumerate(lines):
        m = section_header.match(line)
        if m:
            current = m.group(1).strip()
            if in_section and (not key_set):
                # insert before leaving section
                out.append(f"{key} = {value}\\n")
                key_set = True
            in_section = (current.lower() == section.lower())
            section_seen = section_seen or in_section
            out.append(line)
            continue

        if in_section:
            km = key_line.match(line)
            if km:
                indent = km.group(1) or ""
                sep = km.group(2) or " ="
                out.append(f"{indent}{key}{sep} {value}\\n")
                key_set = True
                continue

        out.append(line)

    if not section_seen:
        # append new section
        if not content.endswith("\n"):
            out.append("\n")
        out.append(f"[{section}]\\n")
        out.append(f"{key} = {value}\\n")
        return "".join(out)

    if section_seen and (not key_set):
        # section exists but key not found and we never left it (e.g. at EOF)
        out.append(f"{key} = {value}\\n")

    return "".join(out)

new_text = text
for sec, k, v in updates:
    new_text = set_ini_value(new_text, sec, k, v)

if new_text != text:
    path.write_text(new_text, encoding="utf-8")
PY
}

if [[ "$USE_VENV" -eq 1 ]]; then
  if [[ ! -d ".venv" ]]; then
    python3 -m venv .venv
  fi
  # shellcheck disable=SC1091
  source ".venv/bin/activate"
  PYTHON_BIN="python"
  "$PYTHON_BIN" -m pip install -U pip setuptools wheel >/dev/null
fi

if [[ "$SKIP_INSTALL" -ne 1 ]]; then
  "$PYTHON_BIN" -m pip install -r requirements.txt
fi

ensure_cookie_files

KEYWORDS_EN="$KEYWORDS_EN" \
KEYWORDS_ZH="$KEYWORDS_ZH" \
ENABLE_TIKTOK="$ENABLE_TIKTOK" \
ENABLE_YOUTUBE="$ENABLE_YOUTUBE" \
ENABLE_DOUYIN="$ENABLE_DOUYIN" \
MAX_THREAD="$MAX_THREAD" \
MAX_PAGE="$MAX_PAGE" \
MAX_ITEMS="$MAX_ITEMS" \
TIKTOK_REMOTE_URL="$TIKTOK_REMOTE_URL" \
TIKTOK_REMOTE_COOKIE="$TIKTOK_REMOTE_COOKIE" \
apply_config_overrides

mkdir -p data/exports static/videos static/errors chrome_logs data || true

echo "Starting crawler: mode=$MODE"
"$PYTHON_BIN" -u timing_crawl.py "$MODE"

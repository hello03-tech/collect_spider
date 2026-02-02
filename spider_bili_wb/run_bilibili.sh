#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

# =========================
# Bilibili (B站) 启动脚本
# 说明：
# - 配置项请优先参考 README.md / docs/index.md 与 config/*.py 的注释
# - Cookie 登录支持三种方式（优先级从高到低）：
#   1) 运行时传参：--cookies 'a=b; c=d' 或 --cookie-file ./cookie.txt
#   2) 环境变量：BILI_COOKIES='a=b; c=d'
#   3) 直接在本脚本里填写：BILI_COOKIES_IN_SCRIPT="a=b; c=d"
#
# detail/creator 模式需要在配置文件中维护 ID 列表：
# - config/bilibili_config.py: BILI_SPECIFIED_ID_LIST / BILI_CREATOR_ID_LIST
# =========================

BILI_COOKIES_IN_SCRIPT=""

LOGIN_TYPE=""
CRAWLER_TYPE=""
KEYWORDS=""
START_PAGE=""
SAVE_DATA_OPTION=""
GET_COMMENT=""
GET_SUB_COMMENT=""
INIT_DB=""

COOKIES_ARG=""
COOKIE_FILE=""
EXTRA_ARGS=()

print_usage() {
  cat <<'EOF'
Usage: ./run_bilibili.sh [options] [-- extra-args...]

Options (保持与文档/CLI一致):
  --lt LT                    登录方式: qrcode | phone | cookie
  --type TYPE                爬取类型: search | detail | creator
  --keywords "k1,k2"         关键词(英文逗号分隔)，不传则使用 config/base_config.py 的 KEYWORDS
  --start N                  起始页码，不传则使用 config/base_config.py 的 START_PAGE
  --save_data_option MODE    保存方式: json | csv | sqlite | db | excel | mongodb
  --get_comment yes|no        是否爬取一级评论
  --get_sub_comment yes|no    是否爬取二级评论
  --init_db sqlite|mysql      初始化数据库(只做初始化时使用)

Cookie:
  --cookies "a=b; c=d"        直接传 cookie 字符串（建议加引号）
  --cookie-file ./cookie.txt  从文件读取 cookie（文件内容可含换行，将自动拼接）

Examples:
  ./run_bilibili.sh --type search --lt qrcode
  ./run_bilibili.sh --type search --keywords "AI,前端" --save_data_option excel
  ./run_bilibili.sh --type detail --lt cookie --cookie-file ./bili_cookie.txt
  BILI_COOKIES="a=b; c=d" ./run_bilibili.sh --lt cookie --type creator

Notes:
  - detail/creator 模式请先编辑 config/bilibili_config.py 的 ID 列表。
  - 其他开关(评论/并发/数量/CDP等)请在 config/base_config.py 中配置。
EOF
}

trim_whitespace() {
  local s="$1"
  s="$(printf '%s' "$s" | sed -e 's/^[[:space:]]\\+//' -e 's/[[:space:]]\\+$//')"
  printf '%s' "$s"
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --lt)
      LOGIN_TYPE="${2:?missing value for --lt}"
      shift 2
      ;;
    --type)
      CRAWLER_TYPE="${2:?missing value for --type}"
      shift 2
      ;;
    --keywords)
      KEYWORDS="${2:?missing value for --keywords}"
      shift 2
      ;;
    --start)
      START_PAGE="${2:?missing value for --start}"
      shift 2
      ;;
    --save_data_option|--save-data-option|--save)
      SAVE_DATA_OPTION="${2:?missing value for --save_data_option}"
      shift 2
      ;;
    --get_comment|--get-comment)
      GET_COMMENT="${2:?missing value for --get_comment}"
      shift 2
      ;;
    --get_sub_comment|--get-sub-comment)
      GET_SUB_COMMENT="${2:?missing value for --get_sub_comment}"
      shift 2
      ;;
    --init_db|--init-db)
      INIT_DB="${2:?missing value for --init_db}"
      shift 2
      ;;
    --cookies)
      COOKIES_ARG="${2:?missing value for --cookies}"
      shift 2
      ;;
    --cookie-file)
      COOKIE_FILE="${2:?missing value for --cookie-file}"
      shift 2
      ;;
    -h|--help)
      print_usage
      exit 0
      ;;
    --)
      shift
      EXTRA_ARGS+=("$@")
      break
      ;;
    *)
      EXTRA_ARGS+=("$1")
      shift
      ;;
  esac
done

COOKIES=""
if [[ -n "$COOKIES_ARG" ]]; then
  COOKIES="$COOKIES_ARG"
elif [[ -n "$COOKIE_FILE" ]]; then
  if [[ ! -f "$COOKIE_FILE" ]]; then
    echo "Cookie file not found: $COOKIE_FILE" >&2
    exit 1
  fi
  COOKIES="$(cat "$COOKIE_FILE")"
  COOKIES="${COOKIES//$'\r'/}"
  COOKIES="${COOKIES//$'\n'/}"
elif [[ -n "${BILI_COOKIES:-}" ]]; then
  COOKIES="$BILI_COOKIES"
elif [[ -n "$BILI_COOKIES_IN_SCRIPT" ]]; then
  COOKIES="$BILI_COOKIES_IN_SCRIPT"
fi
COOKIES="$(trim_whitespace "$COOKIES")"

if [[ -n "$COOKIES" ]]; then
  export BILI_COOKIES="$COOKIES"
  if [[ -z "$LOGIN_TYPE" ]]; then
    LOGIN_TYPE="cookie"
  fi
fi

if [[ "${LOGIN_TYPE:-}" == "cookie" && -z "$COOKIES" ]]; then
  echo "Login type is cookie, but no cookie provided." >&2
  echo "Set one of: --cookies / --cookie-file / BILI_COOKIES / BILI_COOKIES_IN_SCRIPT" >&2
  exit 1
fi

RUNNER=()
if command -v uv >/dev/null 2>&1; then
  RUNNER=(uv run)
else
  RUNNER=(python)
fi

CMD=("${RUNNER[@]}" main.py --platform bili)
[[ -n "$LOGIN_TYPE" ]] && CMD+=(--lt "$LOGIN_TYPE")
[[ -n "$CRAWLER_TYPE" ]] && CMD+=(--type "$CRAWLER_TYPE")
[[ -n "$KEYWORDS" ]] && CMD+=(--keywords "$KEYWORDS")
[[ -n "$START_PAGE" ]] && CMD+=(--start "$START_PAGE")
[[ -n "$SAVE_DATA_OPTION" ]] && CMD+=(--save_data_option "$SAVE_DATA_OPTION")
[[ -n "$GET_COMMENT" ]] && CMD+=(--get_comment "$GET_COMMENT")
[[ -n "$GET_SUB_COMMENT" ]] && CMD+=(--get_sub_comment "$GET_SUB_COMMENT")
[[ -n "$INIT_DB" ]] && CMD+=(--init_db "$INIT_DB")
CMD+=("${EXTRA_ARGS[@]}")

echo "[run_bilibili] ${CMD[*]}"
exec "${CMD[@]}"

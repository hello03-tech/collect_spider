#!/usr/bin/env python3
# coding=utf-8
import argparse
import base64
import json
import os
import re
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import requests


def _env(name: str, default: Optional[str] = None) -> Optional[str]:
    value = os.getenv(name)
    if value is None or value == "":
        return default
    return value


def _parse_note_ids(values: List[str]) -> List[str]:
    out: List[str] = []
    for v in values:
        for part in (v or "").split(","):
            part = part.strip()
            if part:
                out.append(part)
    return out


def _safe_json_extract(text: str) -> Optional[Dict[str, Any]]:
    if not text:
        return None
    text = text.strip()
    try:
        return json.loads(text)
    except Exception:
        pass
    m = re.search(r"\{.*\}", text, flags=re.S)
    if not m:
        return None
    try:
        return json.loads(m.group(0))
    except Exception:
        return None


def _image_to_data_url(image_path: Path) -> str:
    data = image_path.read_bytes()
    b64 = base64.b64encode(data).decode("utf-8")
    suffix = image_path.suffix.lower()
    mime = "image/jpeg"
    if suffix == ".png":
        mime = "image/png"
    elif suffix == ".webp":
        mime = "image/webp"
    return "data:%s;base64,%s" % (mime, b64)


def _openai_chat_ocr(
    *,
    base_url: str,
    api_key: str,
    model: str,
    image_path: Path,
    timeout_s: int,
) -> Dict[str, Any]:
    base_url = base_url.rstrip("/")
    url = base_url + "/v1/chat/completions"
    headers = {
        "Authorization": "Bearer %s" % api_key,
        "Content-Type": "application/json",
    }
    payload = {
        "model": model,
        "temperature": 0,
        "messages": [
            {
                "role": "system",
                "content": (
                    "You extract text from images (OCR). "
                    "Return STRICT JSON with keys: text (string), language (string), has_text (boolean)."
                ),
            },
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": "Extract all visible text from this image."},
                    {"type": "image_url", "image_url": {"url": _image_to_data_url(image_path)}},
                ],
            },
        ],
    }
    resp = requests.post(url, headers=headers, json=payload, timeout=timeout_s)
    resp.raise_for_status()
    data = resp.json()
    content = (((data.get("choices") or [{}])[0]).get("message") or {}).get("content") or ""
    parsed = _safe_json_extract(content)
    return {
        "raw": content,
        "parsed": parsed,
    }


def _extract_image_urls(work: Dict[str, Any]) -> List[str]:
    urls: List[str] = []
    if work.get("video_cover"):
        urls.append(str(work["video_cover"]))
    images = work.get("images")
    if isinstance(images, list):
        for img in images:
            if isinstance(img, str):
                urls.append(img)
            elif isinstance(img, dict):
                # Common Douyin shapes: {"url_list":[...]} or {"url_list":[...], ...}
                url_list = img.get("url_list") if isinstance(img.get("url_list"), list) else None
                if url_list:
                    urls.append(str(url_list[0]))
    # de-dup, keep order
    seen = set()
    out: List[str] = []
    for u in urls:
        u = u.strip()
        if not u or u in seen:
            continue
        seen.add(u)
        out.append(u)
    return out


def _find_local_images(media_dir: Path, work_id: str) -> List[Path]:
    hits = []
    try:
        for d in media_dir.rglob("*_%s" % work_id):
            if d.is_dir():
                hits.append(d)
    except Exception:
        hits = []
    if not hits:
        return []
    # pick the first matching directory
    work_dir = hits[0]
    candidates = []
    for p in sorted(work_dir.glob("cover.*")):
        if p.is_file():
            candidates.append(p)
    for p in sorted(work_dir.glob("image_*.*")):
        if p.is_file():
            candidates.append(p)
    return candidates


def _download_to_cache(url: str, cache_path: Path, timeout_s: int) -> Path:
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    if cache_path.exists() and cache_path.stat().st_size > 0:
        return cache_path
    r = requests.get(url, timeout=timeout_s)
    r.raise_for_status()
    cache_path.write_bytes(r.content)
    return cache_path


def _work_key(work: Dict[str, Any]) -> str:
    return str(work.get("work_id") or "")


def main() -> int:
    parser = argparse.ArgumentParser(description="Extract image text for DouYin_Spider outputs")
    parser.add_argument("--input-file", required=True, help="input json file produced by main.py")
    parser.add_argument("--output-dir", required=True, help="directory to write outputs")
    parser.add_argument("--output-name", required=True, help="output json file name (without extension)")
    parser.add_argument("--media-dir", default="datas/media_datas", help="where downloaded media lives")
    parser.add_argument("--cache-dir", default="", help="where to cache downloaded images (default: <output-dir>/_image_cache)")
    parser.add_argument("--max-images-per-work", type=int, default=4, help="limit images analyzed per work")
    parser.add_argument("--timeout", type=int, default=60, help="http timeout seconds")
    parser.add_argument("--workers", type=int, default=int(_env("WORKERS", "8") or "8"))
    parser.add_argument("--model", default=_env("MODEL", "gpt-4o-mini"))
    parser.add_argument("--openai-base-url", default=_env("OPENAI_BASE_URL", "https://api.openai.com"))
    parser.add_argument("--openai-api-key", default=_env("OPENAI_API_KEY", ""))
    parser.add_argument(
        "--note-ids",
        nargs="+",
        default=[],
        help="work IDs to analyze (space or comma separated; alias for compatibility)",
    )
    parser.add_argument("--work-ids", nargs="+", default=[], help="work IDs to analyze (space or comma separated)")

    args = parser.parse_args()

    if not args.openai_api_key:
        raise SystemExit("Missing OPENAI_API_KEY (set env var or pass --openai-api-key)")

    input_file = Path(args.input_file)
    works: List[Dict[str, Any]] = json.loads(input_file.read_text(encoding="utf-8"))

    selected_ids = set(_parse_note_ids(args.note_ids) + _parse_note_ids(args.work_ids))
    if selected_ids:
        works = [w for w in works if _work_key(w) in selected_ids]

    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    cache_dir = Path(args.cache_dir) if args.cache_dir else (output_dir / "_image_cache")
    media_dir = Path(args.media_dir)

    tasks: List[Tuple[str, str, Path]] = []
    per_work_sources: Dict[str, List[Dict[str, Any]]] = {}

    for w in works:
        work_id = _work_key(w)
        if not work_id:
            continue

        images: List[Path] = _find_local_images(media_dir, work_id)
        sources: List[Dict[str, Any]] = []
        if images:
            images = images[: args.max_images_per_work]
            for p in images:
                sources.append({"source": "local", "path": str(p)})
        else:
            urls = _extract_image_urls(w)[: args.max_images_per_work]
            for idx, url in enumerate(urls):
                # default extension jpg; best-effort
                ext = ".jpg"
                if ".png" in url.lower():
                    ext = ".png"
                cache_path = cache_dir / work_id / ("img_%d%s" % (idx, ext))
                sources.append({"source": "url", "url": url, "cache_path": str(cache_path)})
                tasks.append((work_id, url, cache_path))

        per_work_sources[work_id] = sources

    # Download missing images first (for URL sources)
    if tasks:
        for work_id, url, cache_path in tasks:
            try:
                _download_to_cache(url, cache_path, args.timeout)
            except Exception:
                # keep going; OCR step will record error
                continue

    def ocr_one(work_id: str, img_path: Path) -> Dict[str, Any]:
        try:
            result = _openai_chat_ocr(
                base_url=args.openai_base_url,
                api_key=args.openai_api_key,
                model=args.model,
                image_path=img_path,
                timeout_s=args.timeout,
            )
            parsed = result.get("parsed") or {}
            text = parsed.get("text") if isinstance(parsed, dict) else ""
            language = parsed.get("language") if isinstance(parsed, dict) else ""
            has_text = parsed.get("has_text") if isinstance(parsed, dict) else None
            return {
                "work_id": work_id,
                "path": str(img_path),
                "text": text if isinstance(text, str) else "",
                "language": language if isinstance(language, str) else "",
                "has_text": bool(has_text) if has_text is not None else None,
                "raw": result.get("raw") or "",
            }
        except Exception as e:
            return {
                "work_id": work_id,
                "path": str(img_path),
                "error": repr(e),
            }

    futures = []
    with ThreadPoolExecutor(max_workers=max(1, int(args.workers))) as ex:
        for w in works:
            work_id = _work_key(w)
            if not work_id:
                continue
            sources = per_work_sources.get(work_id) or []
            for s in sources:
                p = s.get("path") or s.get("cache_path")
                if not p:
                    continue
                img_path = Path(p)
                if not img_path.exists():
                    continue
                futures.append(ex.submit(ocr_one, work_id, img_path))

        results_by_work: Dict[str, List[Dict[str, Any]]] = {}
        for fut in as_completed(futures):
            r = fut.result()
            results_by_work.setdefault(r.get("work_id") or "", []).append(r)

    output: List[Dict[str, Any]] = []
    for w in works:
        work_id = _work_key(w)
        if not work_id:
            continue
        items = results_by_work.get(work_id, [])
        extracted_texts = [i.get("text") for i in items if isinstance(i.get("text"), str) and i.get("text")]
        output.append(
            {
                "work_id": work_id,
                "work_url": w.get("work_url", ""),
                "work_type": w.get("work_type", ""),
                "title": w.get("title", ""),
                "images_analyzed": items,
                "extracted_text": "\n".join(extracted_texts).strip(),
            }
        )

    out_file = output_dir / ("%s.json" % args.output_name)
    out_file.write_text(json.dumps(output, ensure_ascii=False, indent=2), encoding="utf-8")
    print("Saved image text extraction to %s" % str(out_file.resolve()))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

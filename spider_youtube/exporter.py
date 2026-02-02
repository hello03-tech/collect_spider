import datetime
import json
import os
import re
from typing import Any, Dict, List, Optional


def _as_bool(value: Optional[str], default: bool = False) -> bool:
    if value is None:
        return default
    v = str(value).strip().lower()
    if v in {"1", "true", "yes", "y", "on"}:
        return True
    if v in {"0", "false", "no", "n", "off"}:
        return False
    return default


def _sanitize_filename_component(text: str, max_len: int = 60) -> str:
    text = (text or "").strip()
    if not text:
        return "keyword"
    # Avoid characters invalid on Windows and path separators.
    text = re.sub(r'[\x00-\x1f\\/:*?"<>|]+', "_", text)
    text = re.sub(r"\s+", "_", text).strip("_")
    return text[:max_len] or "keyword"


class JsonExporter:
    """
    Export crawled items to JSON.

    NOTE: The rest of the project internally uses the existing `video_*` schema.
    The optional `schema` here only affects the exported JSON file so we can
    align with other projects' field conventions without breaking UI/API code.
    """

    def __init__(
        self,
        enabled: bool = False,
        output_dir: str = "data/exports",
        pretty: bool = True,
        schema: str = "xhs_like",
    ):
        self.enabled = bool(enabled)
        self.output_dir = output_dir or "data/exports"
        self.pretty = bool(pretty)
        self.schema = (schema or "original").strip().lower()

    @classmethod
    def from_config(cls, config) -> "JsonExporter":
        enabled = False
        output_dir = "data/exports"
        pretty = True
        schema = "xhs_like"
        if config is not None and config.has_section("Export"):
            section = config["Export"]
            enabled = _as_bool(section.get("Enable", None), default=enabled)
            output_dir = section.get("Output_dir", output_dir)
            pretty = _as_bool(section.get("Pretty", None), default=pretty)
            schema = section.get("Schema", schema)
        return cls(enabled=enabled, output_dir=output_dir, pretty=pretty, schema=schema)

    def _schema_xhs_like(self, platform: str, keyword: str, video: Dict[str, Any]) -> Dict[str, Any]:
        """
        Map internal `video_*` schema to a Xiaohongshu-like note schema.
        Unknown/unavailable fields are kept as None/empty string/list.
        """

        def _split_tags(value: Any) -> List[str]:
            if value is None:
                return []
            if isinstance(value, list):
                return [str(x) for x in value if str(x).strip()]
            s = str(value).strip()
            if not s:
                return []
            # Support keywords like "a,b,c" while keeping plain strings as single tag.
            if "," in s:
                return [p.strip() for p in s.split(",") if p.strip()]
            return [s]

        # Prefer an actual playable url when present; fall back to the watch page.
        video_url = video.get("video_url") or video.get("video_h5_url")
        cover = video.get("video_pic")

        upload_time = None
        ts = video.get("video_update_time")
        if isinstance(ts, (int, float)) and ts:
            try:
                upload_time = datetime.datetime.fromtimestamp(float(ts)).strftime("%Y-%m-%d %H:%M:%S")
            except Exception:
                upload_time = None

        title = video.get("video_title")
        note_id = video.get("video_id")

        # Keep field set consistent with `/root/rednote/another/Spider_XHS/...` outputs.
        return {
            "note_id": note_id,
            "note_type": "video",
            "note_url": video.get("video_h5_url") or video_url,
            "title": title,
            "desc": video.get("desc") or title or "",
            "upload_time": upload_time,
            "tags": _split_tags(video.get("keywords") or keyword),
            "liked_count": "",
            "comment_count": "",
            "collected_count": "",
            "share_count": "",
            "comments": [],
            "nickname": None,
            "avatar": None,
            "user_id": None,
            "home_url": None,
            "ip_location": None,
            "images": [],
            "image_list": [],
            "image_base64": [],
            "video_addr": video_url,
            "video_cover": cover,
            "style_analysis": "",
            "style_updated_at": upload_time,
        }

    def export(self, platform: str, keyword: str, videos: List[Dict[str, Any]]) -> Optional[str]:
        if not self.enabled or not videos:
            return None
        os.makedirs(self.output_dir, exist_ok=True)
        ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        safe_platform = _sanitize_filename_component(platform or "platform", max_len=30)
        safe_keyword = _sanitize_filename_component(keyword, max_len=60)
        filename = f"{safe_platform}_{safe_keyword}_{ts}.json"
        path = os.path.join(self.output_dir, filename)

        payload: Any = videos
        if self.schema in {"xhs", "xhs_like", "xhs-like"}:
            payload = [self._schema_xhs_like(platform=platform, keyword=keyword, video=v) for v in videos]
        elif self.schema in {"both", "original+raw", "raw"}:
            payload = [
                {
                    **dict(v),
                    "xhs_like": self._schema_xhs_like(platform=platform, keyword=keyword, video=v),
                }
                for v in videos
            ]

        with open(path, "w", encoding="utf-8") as f:
            if self.pretty:
                json.dump(payload, f, ensure_ascii=False, indent=2)
            else:
                json.dump(payload, f, ensure_ascii=False, separators=(",", ":"))
        return path

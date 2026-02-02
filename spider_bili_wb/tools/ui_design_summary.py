# -*- coding: utf-8 -*-
# Copyright (c) 2025 relakkes@gmail.com
#
# This file is part of MediaCrawler project.
# Repository: https://github.com/NanmiCoder/MediaCrawler/blob/main/tools/ui_design_summary.py
# GitHub: https://github.com/NanmiCoder
# Licensed under NON-COMMERCIAL LEARNING LICENSE 1.1
#
# 该模块帮助从笔记中提取视觉风格线索，并按照预定义主题进行归类。

from collections import defaultdict
from typing import Dict, Iterable, List, Optional

from tools.utils import logger


class UiDesignStyleSummary:
    def __init__(
        self,
        enabled: bool,
        style_patterns: Optional[Dict[str, Iterable[str]]] = None,
    ) -> None:
        self.enabled = enabled
        self.style_patterns = style_patterns or {}
        self._notes_by_style: Dict[str, List[str]] = defaultdict(list)
        self._unknown_notes: List[str] = []

    def record(self, note_detail: Dict) -> None:
        if not self.enabled:
            return
        if not isinstance(note_detail, dict):
            return

        note_id = note_detail.get("note_id") or note_detail.get("note_id")
        if not note_id:
            return

        text = self._merge_note_text(note_detail)
        style = self._match_style(text)
        note_url = note_detail.get("note_url") or f"https://www.xiaohongshu.com/explore/{note_id}"

        if style:
            self._notes_by_style[style].append(note_url)
        else:
            self._unknown_notes.append(note_url)

    def report_summary(self, context: str, reset: bool = False) -> None:
        if not self.enabled:
            return
        if not self._notes_by_style and not self._unknown_notes:
            logger.info(f"[UiDesignStyleSummary] {context} 未检测到任何视觉风格条目")
            return

        logger.info(f"[UiDesignStyleSummary] {context} 视觉风格汇总：")
        for style, urls in self._notes_by_style.items():
            max_links = ", ".join(urls[:3])
            logger.info(f"  · {style} ({len(urls)} 篇)：{max_links}")

        if self._unknown_notes:
            max_links = ", ".join(self._unknown_notes[:3])
            logger.info(f"  · 其他风格 ({len(self._unknown_notes)} 篇)：{max_links}")

        if reset:
            self._notes_by_style.clear()
            self._unknown_notes.clear()

    def _match_style(self, text: str) -> Optional[str]:
        text_lower = text.lower()
        for style, keywords in self.style_patterns.items():
            for keyword in keywords:
                if keyword.lower() in text_lower:
                    return style
        return None

    @staticmethod
    def _merge_note_text(note_detail: Dict) -> str:
        parts = [
            note_detail.get("title") or "",
            note_detail.get("desc") or "",
        ]
        tag_list = note_detail.get("tag_list", [])
        for tag in tag_list:
            if isinstance(tag, dict):
                parts.append(tag.get("name", ""))
            elif isinstance(tag, str):
                parts.append(tag)
        return " ".join(parts)

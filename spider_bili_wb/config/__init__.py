# -*- coding: utf-8 -*-
# Copyright (c) 2025 relakkes@gmail.com
#
# This file is part of MediaCrawler project.
# Repository: https://github.com/NanmiCoder/MediaCrawler/blob/main/config/__init__.py
# GitHub: https://github.com/NanmiCoder
# Licensed under NON-COMMERCIAL LEARNING LICENSE 1.1
#

# 声明：本代码仅供学习和研究目的使用。使用者应遵守以下原则：
# 1. 不得用于任何商业用途。
# 2. 使用时应遵守目标平台的使用条款和robots.txt规则。
# 3. 不得进行大规模爬取或对平台造成运营干扰。
# 4. 应合理控制请求频率，避免给目标平台带来不必要的负担。
# 5. 不得用于任何非法或不当的用途。
#
# 详细许可条款请参阅项目根目录下的LICENSE文件。
# 使用本代码即表示您同意遵守上述原则和LICENSE中的所有条款。


try:
    from dotenv import load_dotenv

    load_dotenv()
except Exception:
    # `.env` loading is optional; ignore missing dependency or invalid env files.
    pass

from .base_config import *
from .db_config import *


def _running_without_display() -> bool:
    """Detect common Linux headless environments (no X11/Wayland display)."""

    import os
    import sys

    if not sys.platform.startswith("linux"):
        return False

    return not (
        os.environ.get("DISPLAY")
        or os.environ.get("WAYLAND_DISPLAY")
        or os.environ.get("MIR_SOCKET")
    )


# In headless Linux environments (e.g. servers/containers), launching a headed
# browser will crash with "Missing X server or $DISPLAY". Auto-force headless
# to make CLI usage work out-of-the-box.
if _running_without_display():
    if "HEADLESS" in globals() and not HEADLESS:
        HEADLESS = True
    if "CDP_HEADLESS" in globals() and not CDP_HEADLESS:
        CDP_HEADLESS = True

# coding=utf-8
from __future__ import annotations

from typing import Any, Dict

from google.protobuf.json_format import MessageToDict
from google.protobuf.message import Message


def protobuf_to_dict(message: Message, **kwargs: Any) -> Dict[str, Any]:
    """
    Local, py3-compatible replacement for the legacy `protobuf-to-dict` package.
    """
    return MessageToDict(
        message,
        preserving_proto_field_name=True,
        use_integers_for_enums=True,
        **kwargs,
    )


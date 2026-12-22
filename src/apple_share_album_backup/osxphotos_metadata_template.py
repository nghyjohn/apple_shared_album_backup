# Copyright (c) 2026 John Ng (nghyjohn)
# SPDX-License-Identifier: MIT

import json


def render(photo, options=None, **kwargs):
    description = (photo.description or "").strip()
    comments = []
    for comment in getattr(photo, "comments", []) or []:
        user_name = getattr(comment, "user", None) or ""
        text = getattr(comment, "text", None) or ""
        if user_name or text:
            comments.append({"user_name": user_name, "text": text})

    likes = []
    for like in getattr(photo, "likes", []) or []:
        user_name = getattr(like, "user", None) or ""
        if user_name:
            likes.append({"user_name": user_name})

    payload = {
        "description": description,
        "comments": comments,
        "likes": likes,
    }
    encoded = json.dumps(payload, ensure_ascii=False).replace("</", "<\\/")
    return f"<osxphotos-metadata>{encoded}</osxphotos-metadata>"

"""样本厚度：把一条判断引用的证据折算成「独立来源」数量。

规则（对应开发方案 3.2 第 3 条）：
- 同一讨论串（同一帖子或同一视频）下的多条评论只算 1 个独立来源；
- 原话完全相同的转帖合并为 1 个独立来源；
- 不同平台地位相同，跨平台印证照样分别计数。
本模块只做计数，不改写任何原话与链接。
"""
import re
from urllib.parse import parse_qs, urlsplit


def _thread(item):
    """证据所属的讨论串标识：优先用上游给的 source，其次退回链接本身。"""
    platform = str(item.get("platform") or "")
    raw = str(item.get("source") or item.get("url") or "").split("#")[0]
    parts = urlsplit(raw)
    if platform == "youtube":
        video = parse_qs(parts.query).get("v",[""])[0]
        if parts.hostname == "youtu.be":
            video = parts.path.strip("/")
        if video:
            return platform, video
    if parts.scheme and parts.netloc:
        raw = parts.netloc + parts.path
    return platform, raw.rstrip("/").lower()


def _fingerprint(item):
    """原话指纹：用于识别一字不差的转帖。"""
    return re.sub(r"\s+", " ", str(item.get("quote") or "")).strip().lower()[:200]


def _groups(ids, items):
    parent = {i: i for i in ids}

    def find(node):
        while parent[node] != node:
            parent[node] = parent[parent[node]]
            node = parent[node]
        return node

    def union(a, b):
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra

    by_thread, by_print = {}, {}
    for i in ids:
        item = items.get(i) or {}
        for index, key in ((by_thread, _thread(item)), (by_print, _fingerprint(item))):
            if key in index:
                union(i, index[key])
            else:
                index[key] = i
    return {i: find(i) for i in ids}


def thickness(refs, items):
    """返回一条判断的支撑力度：独立来源数、引用条数与可直接展示的标注。"""
    ids = [i for i in dict.fromkeys(refs or []) if isinstance(i, str) and i in (items or {})]
    if not ids:
        return {"sources": 0, "refs": 0, "label": "无可用证据"}
    count = len(set(_groups(ids, items).values()))
    label = f"{count} 个独立来源印证" if count >= 2 else "仅 1 条孤证提及"
    return {"sources": count, "refs": len(ids), "label": label}

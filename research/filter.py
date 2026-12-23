"""证据筛选：同行自推软广剔除与高讨论帖排序。

软广判断只看“有没有推广动作”，不看“有没有提到自己的工具”——
真实吐槽里出现 “my app 老是崩” 这类句子必须保留。
"""
import re
from itertools import zip_longest
from appkit import CONFIG

PROMO = CONFIG.get("promo") or {}
PHRASES = tuple(str(p).lower() for p in (PROMO.get("phrases") or ()))
MIN_DISCUSSION = int(CONFIG.get("min_discussion") or 0)


MERCHANT = re.compile(CONFIG["merchant_pattern"], re.I)


def merchant_post(item):
    return any(MERCHANT.search(str(item.get(k) or "")) for k in ("context", "title", "quote", "caption", "url"))


def is_promo(item):
    blob = (str(item.get("title") or "") + " " + str(item.get("quote") or "")).lower()
    return any(phrase in blob for phrase in PHRASES)


def clean(items):
    """返回 (保留的证据, 被剔除的条数)。"""
    kept, dropped = [], 0
    for item in items:
        if is_promo(item):
            dropped += 1
            continue
        kept.append(item)
    return kept, dropped


def hot(items, limit):
    """挑出值得读评论的帖子：讨论量高者优先，且必须能打开原帖。"""
    ranked = sorted(items, key=lambda e: (e.get("discussion") or 0), reverse=True)
    with_url = [e for e in ranked if e.get("url")]
    hot_enough = [e for e in with_url if (e.get("discussion") or 0) >= MIN_DISCUSSION]
    return (hot_enough or with_url)[:limit]


def interleave(rows, key):
    """Keep relevance order within groups, taking one item per group each round."""
    groups = {}
    for row in rows:
        groups.setdefault(key(row), []).append(row)
    return [item for chunk in zip_longest(*groups.values()) for item in chunk if item is not None]

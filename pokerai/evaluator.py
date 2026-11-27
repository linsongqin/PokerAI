from __future__ import annotations

from collections import Counter
from itertools import combinations
from typing import Iterable

from .cards import Card


HAND_NAMES = {
    8: "同花顺",
    7: "四条",
    6: "葫芦",
    5: "同花",
    4: "顺子",
    3: "三条",
    2: "两对",
    1: "一对",
    0: "高牌",
}


def _straight_high(ranks: Iterable[int]) -> int | None:
    unique = set(ranks)
    if {14, 2, 3, 4, 5}.issubset(unique):
        return 5
    ordered = sorted(unique, reverse=True)
    for high in ordered:
        if all(high - offset in unique for offset in range(5)):
            return high
    return None


def rank_five(cards: Iterable[Card]) -> tuple[int, ...]:
    cards = tuple(cards)
    if len(cards) != 5 or len(set(cards)) != 5:
        raise ValueError("五张牌评估需要 5 张不同的牌。")
    ranks = [card.rank for card in cards]
    counts = Counter(ranks)
    groups = sorted(((count, rank) for rank, count in counts.items()), reverse=True)
    flush = len({card.suit for card in cards}) == 1
    straight_high = _straight_high(ranks)
    if flush and straight_high:
        return (8, straight_high)
    if groups[0][0] == 4:
        four_rank = groups[0][1]
        kicker = max(rank for rank in ranks if rank != four_rank)
        return (7, four_rank, kicker)
    if groups[0][0] == 3 and groups[1][0] == 2:
        return (6, groups[0][1], groups[1][1])
    if flush:
        return (5, *sorted(ranks, reverse=True))
    if straight_high:
        return (4, straight_high)
    if groups[0][0] == 3:
        trip = groups[0][1]
        kickers = sorted((rank for rank in ranks if rank != trip), reverse=True)
        return (3, trip, *kickers)
    if groups[0][0] == 2 and groups[1][0] == 2:
        pair_high, pair_low = sorted((groups[0][1], groups[1][1]), reverse=True)
        kicker = next(rank for rank in ranks if rank not in {pair_high, pair_low})
        return (2, pair_high, pair_low, kicker)
    if groups[0][0] == 2:
        pair = groups[0][1]
        kickers = sorted((rank for rank in ranks if rank != pair), reverse=True)
        return (1, pair, *kickers)
    return (0, *sorted(ranks, reverse=True))


def best_hand(cards: Iterable[Card]) -> tuple[int, ...]:
    cards = tuple(cards)
    if len(cards) < 5 or len(cards) > 7 or len(set(cards)) != len(cards):
        raise ValueError("最佳牌型评估需要 5 至 7 张不同的牌。")
    return max(rank_five(combo) for combo in combinations(cards, 5))


def hand_name(rank: tuple[int, ...]) -> str:
    return HAND_NAMES[rank[0]]


def describe_hand(cards: Iterable[Card]) -> str:
    rank = best_hand(cards)
    return f"{hand_name(rank)}（比较值：{rank[1:]}）"

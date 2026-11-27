from __future__ import annotations

import math
import random
from collections import Counter
from dataclasses import dataclass
from itertools import combinations
from typing import Iterable

from .cards import Card, DeckError, remaining_deck
from .evaluator import HAND_NAMES, best_hand, hand_name


@dataclass(frozen=True)
class EquityResult:
    hero: tuple[Card, ...]
    board: tuple[Card, ...]
    opponents: int
    method: str
    samples: int
    wins: int
    ties: int
    losses: int
    equity_points: float
    equity_square_points: float
    hand_distribution: dict[str, int]
    outs: tuple[Card, ...]

    @property
    def win_probability(self) -> float:
        return self.wins / self.samples if self.samples else 0.0

    @property
    def tie_probability(self) -> float:
        return self.ties / self.samples if self.samples else 0.0

    @property
    def loss_probability(self) -> float:
        return self.losses / self.samples if self.samples else 0.0

    @property
    def equity(self) -> float:
        return self.equity_points / self.samples if self.samples else 0.0

    @property
    def standard_error(self) -> float:
        if self.samples <= 1:
            return 0.0
        mean = self.equity
        variance = (self.equity_square_points - self.samples * mean * mean) / (self.samples - 1)
        return math.sqrt(max(0.0, variance) / self.samples)

    @property
    def confidence_interval_95(self) -> tuple[float, float]:
        margin = 1.96 * self.standard_error
        return max(0.0, self.equity - margin), min(1.0, self.equity + margin)

    @property
    def current_hand(self) -> str:
        if len(self.hero) + len(self.board) < 5:
            return "尚未形成完整五张牌型"
        return hand_name(best_hand(self.hero + self.board))

    @property
    def river_distribution(self) -> dict[str, float]:
        if not self.hand_distribution:
            return {}
        return {
            name: count / sum(self.hand_distribution.values())
            for name, count in sorted(self.hand_distribution.items(), key=lambda item: -item[1])
        }


def _validate(hero: Iterable[Card], board: Iterable[Card], opponents: int) -> tuple[list[Card], list[Card]]:
    hero = list(hero)
    board = list(board)
    if len(hero) != 2:
        raise DeckError("德州扑克手牌必须为 2 张。")
    if len(board) not in (0, 3, 4, 5):
        raise DeckError("公共牌应输入 0 张，或按翻牌、转牌、河牌输入 3、4、5 张。")
    all_cards = hero + board
    if len(set(all_cards)) != len(all_cards):
        raise DeckError("手牌和公共牌存在重复牌。")
    if not isinstance(opponents, int) or isinstance(opponents, bool):
        raise ValueError("对手人数必须是整数。")
    if opponents < 1 or opponents > 8:
        raise ValueError("对手人数需要在 1 到 8 人之间。")
    remaining_count = 52 - len(all_cards)
    cards_needed = 2 * opponents + (5 - len(board))
    if cards_needed > remaining_count:
        raise ValueError("对手人数过多，剩余牌不足以发完公共牌和所有对手手牌。")
    return hero, board


def _compare(hero: tuple[int, ...], opponent: tuple[int, ...]) -> int:
    return (hero > opponent) - (hero < opponent)


def _result(
    hero: list[Card],
    board: list[Card],
    method: str,
    samples: int,
    wins: int,
    ties: int,
    losses: int,
    equity_points: float,
    equity_square_points: float,
    distribution: Counter[str],
    opponents: int,
) -> EquityResult:
    return EquityResult(
        hero=tuple(hero),
        board=tuple(board),
        opponents=opponents,
        method=method,
        samples=samples,
        wins=wins,
        ties=ties,
        losses=losses,
        equity_points=equity_points,
        equity_square_points=equity_square_points,
        hand_distribution=dict(distribution),
        outs=tuple(calculate_outs(hero, board)),
    )


def calculate_equity(
    hero: Iterable[Card],
    board: Iterable[Card],
    *,
    opponents: int = 1,
    iterations: int = 50_000,
    seed: int = 42,
    exact: bool = False,
) -> EquityResult:
    """Calculate equity against one or more uniformly random opponents.

    Exact enumeration is intended for turn and river inputs. Preflop and flop
    use Monte Carlo by default because the full state space grows quickly.
    """
    hero, board = _validate(hero, board, opponents)
    if iterations <= 0:
        raise ValueError("模拟次数必须为正数。")
    if exact and len(board) < 4:
        raise ValueError("翻牌前和翻牌阶段的精确枚举规模较大，请使用蒙特卡洛，或先输入转牌。")
    if exact:
        estimated = _estimated_exact_states(hero, board, opponents)
        if estimated > 100_000:
            raise ValueError(f"当前对手人数下精确枚举约需 {estimated:,} 个状态，计算量过大，请取消精确枚举并使用蒙特卡洛。")
        return _calculate_exact(hero, board, opponents)
    return _calculate_monte_carlo(hero, board, opponents, iterations, seed)


def _estimated_exact_states(hero: list[Card], board: list[Card], opponents: int) -> int:
    remaining_count = 52 - len(hero) - len(board)
    need = 5 - len(board)
    total = math.comb(remaining_count, need)
    pool = remaining_count - need
    for _ in range(opponents):
        total *= math.comb(pool, 2)
        pool -= 2
    return total


def _iter_opponent_deals(pool: list[Card], opponents: int):
    if opponents == 0:
        yield ()
        return
    for hand in combinations(pool, 2):
        selected = set(hand)
        rest = [card for card in pool if card not in selected]
        for later in _iter_opponent_deals(rest, opponents - 1):
            yield (hand, *later)


def _outcome(hero_rank: tuple[int, ...], opponent_ranks: list[tuple[int, ...]]) -> tuple[str, float]:
    best_rank = max([hero_rank, *opponent_ranks])
    winners = sum(rank == best_rank for rank in [hero_rank, *opponent_ranks])
    if hero_rank < best_rank:
        return "loss", 0.0
    if winners == 1:
        return "win", 1.0
    return "tie", 1.0 / winners


def _calculate_exact(hero: list[Card], board: list[Card], opponents: int) -> EquityResult:
    remaining = remaining_deck(hero + board)
    need = 5 - len(board)
    wins = ties = losses = 0
    distribution: Counter[str] = Counter()
    samples = 0
    equity_points = 0.0
    equity_square_points = 0.0
    for runout in combinations(remaining, need):
        final_board = tuple(board) + tuple(runout)
        opponent_pool = [card for card in remaining if card not in runout]
        hero_rank = best_hand(tuple(hero) + final_board)
        for opponent_deal in _iter_opponent_deals(opponent_pool, opponents):
            distribution[HAND_NAMES[hero_rank[0]]] += 1
            outcome, share = _outcome(hero_rank, [best_hand(tuple(hand) + final_board) for hand in opponent_deal])
            wins += outcome == "win"
            ties += outcome == "tie"
            losses += outcome == "loss"
            equity_points += share
            equity_square_points += share * share
            samples += 1
    return _result(hero, board, "精确枚举", samples, wins, ties, losses, equity_points, equity_square_points, distribution, opponents)


def _calculate_monte_carlo(hero: list[Card], board: list[Card], opponents: int, iterations: int, seed: int) -> EquityResult:
    rng = random.Random(seed)
    remaining = remaining_deck(hero + board)
    need = 5 - len(board)
    wins = ties = losses = 0
    equity_points = 0.0
    equity_square_points = 0.0
    distribution: Counter[str] = Counter()
    for _ in range(iterations):
        sampled = rng.sample(remaining, 2 * opponents + need)
        opponent_deal = tuple(tuple(sampled[index:index + 2]) for index in range(0, 2 * opponents, 2))
        final_board = tuple(board) + tuple(sampled[2 * opponents:])
        hero_rank = best_hand(tuple(hero) + final_board)
        distribution[HAND_NAMES[hero_rank[0]]] += 1
        outcome, share = _outcome(hero_rank, [best_hand(hand + final_board) for hand in opponent_deal])
        wins += outcome == "win"
        ties += outcome == "tie"
        losses += outcome == "loss"
        equity_points += share
        equity_square_points += share * share
    return _result(hero, board, f"蒙特卡洛（{iterations:,} 次，随机种子 {seed}）", iterations, wins, ties, losses, equity_points, equity_square_points, distribution, opponents)


def calculate_outs(hero: Iterable[Card], board: Iterable[Card]) -> list[Card]:
    hero = list(hero)
    board = list(board)
    if len(board) < 3 or len(board) >= 5:
        return []
    current_category = best_hand(tuple(hero) + tuple(board))[0]
    return [
        card
        for card in remaining_deck(hero + board)
        if best_hand(tuple(hero) + tuple(board) + (card,))[0] > current_category
    ]


def hand_distribution_to_river(
    hero: Iterable[Card],
    board: Iterable[Card],
    *,
    iterations: int = 20_000,
    seed: int = 42,
) -> dict[str, float]:
    """Estimate the hero's final hand-category distribution, independent of opponents."""
    hero = list(hero)
    board = list(board)
    if len(hero) != 2 or len(board) > 5:
        raise DeckError("手牌必须为 2 张，公共牌最多 5 张。")
    remaining = remaining_deck(hero + board)
    need = 5 - len(board)
    total_combos = math.comb(len(remaining), need)
    counts: Counter[str] = Counter()
    if need == 0:
        counts[hand_name(best_hand(hero + board))] = 1
        return dict(counts)
    if total_combos <= 5_000:
        samples = combinations(remaining, need)
    else:
        rng = random.Random(seed)
        samples = (tuple(rng.sample(remaining, need)) for _ in range(iterations))
    for runout in samples:
        counts[hand_name(best_hand(tuple(hero) + tuple(board) + tuple(runout)))] += 1
    total = sum(counts.values())
    return {name: count / total for name, count in sorted(counts.items(), key=lambda item: -item[1])}

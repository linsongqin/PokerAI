from __future__ import annotations

import re
from dataclasses import dataclass
from itertools import product
from typing import Iterable


RANKS = tuple(range(2, 15))
RANK_SYMBOLS = {**{number: str(number) for number in range(2, 10)}, 10: "T", 11: "J", 12: "Q", 13: "K", 14: "A"}
RANK_FROM_TEXT = {symbol: rank for rank, symbol in RANK_SYMBOLS.items()}
RANK_FROM_TEXT.update({"10": 10, "t": 10, "j": 11, "q": 12, "k": 13, "a": 14})
SUITS = ("s", "h", "d", "c")
SUIT_SYMBOLS = {"s": "♠", "h": "♥", "d": "♦", "c": "♣"}
SUIT_FROM_TEXT = {
    "s": "s", "♠": "s", "spade": "s", "spades": "s", "黑桃": "s",
    "h": "h", "♥": "h", "heart": "h", "hearts": "h", "红桃": "h",
    "d": "d", "♦": "d", "diamond": "d", "diamonds": "d", "方块": "d",
    "c": "c", "♣": "c", "club": "c", "clubs": "c", "梅花": "c",
}
SUIT_TEXT = "黑桃|红桃|方块|梅花|spades?|hearts?|diamonds?|clubs?|[♠♥♦♣SHDCshdc]"
RANK_TEXT = r"10|[2-9TJQKAtjqka]"


class DeckError(ValueError):
    """Invalid, incomplete, or duplicated card input."""


@dataclass(frozen=True, order=True)
class Card:
    rank: int
    suit: str

    def __post_init__(self) -> None:
        if self.rank not in RANKS:
            raise DeckError(f"无效点数：{self.rank}")
        if self.suit not in SUITS:
            raise DeckError(f"无效花色：{self.suit}")

    @property
    def symbol(self) -> str:
        return f"{RANK_SYMBOLS[self.rank]}{SUIT_SYMBOLS[self.suit]}"

    @property
    def short(self) -> str:
        return f"{RANK_SYMBOLS[self.rank]}{self.suit}"

    def __str__(self) -> str:
        return self.symbol


def _normalize_rank(value: str) -> int:
    key = value.strip().lower()
    if key not in RANK_FROM_TEXT:
        raise DeckError(f"无效点数：{value}")
    return RANK_FROM_TEXT[key]


def _normalize_suit(value: str) -> str:
    key = value.strip().lower()
    if key not in SUIT_FROM_TEXT:
        raise DeckError(f"无效花色：{value}")
    return SUIT_FROM_TEXT[key]


def parse_card(token: str) -> Card:
    """Parse common Chinese, Unicode, and compact English card notation."""
    text = token.strip()
    chinese = re.fullmatch(rf"(?P<suit>{SUIT_TEXT})\s*(?P<rank>{RANK_TEXT})", text, re.I)
    reverse_chinese = re.fullmatch(rf"(?P<rank>{RANK_TEXT})\s*(?P<suit>{SUIT_TEXT})", text, re.I)
    if chinese:
        return Card(_normalize_rank(chinese.group("rank")), _normalize_suit(chinese.group("suit")))
    if reverse_chinese:
        return Card(_normalize_rank(reverse_chinese.group("rank")), _normalize_suit(reverse_chinese.group("suit")))
    raise DeckError(f"无法识别牌面：{token}")


_CARD_PATTERN = re.compile(
    rf"(?P<suit>{SUIT_TEXT})\s*(?P<rank>{RANK_TEXT})|(?P<rank2>{RANK_TEXT})\s*(?P<suit2>{SUIT_TEXT})",
    re.I,
)


def parse_cards(text: str) -> list[Card]:
    cards: list[Card] = []
    for match in _CARD_PATTERN.finditer(text):
        if match.group("rank"):
            card = Card(_normalize_rank(match.group("rank")), _normalize_suit(match.group("suit")))
        else:
            card = Card(_normalize_rank(match.group("rank2")), _normalize_suit(match.group("suit2")))
        cards.append(card)
    if not cards:
        raise DeckError("没有识别到牌面。示例：黑桃A、红桃K、方块10。")
    duplicates = {card for card in cards if cards.count(card) > 1}
    if duplicates:
        raise DeckError("牌面重复：" + "、".join(card.symbol for card in sorted(duplicates)))
    return cards


def parse_hand_and_board(text: str) -> tuple[list[Card], list[Card]]:
    """Parse explicit hand/board groups, or use first two cards as the hand."""
    board_match = re.search(r"(?:公共牌|公牌|community\s*cards?|board)\s*[:：]?\s*(.*)", text, re.I)
    hand_match = re.search(r"(?:手牌|底牌|hole\s*cards?)\s*[:：]?\s*(.*?)(?=(?:公共牌|公牌|community\s*cards?|board)|$)", text, re.I)
    if hand_match and board_match:
        hand = parse_cards(hand_match.group(1))
        board = parse_cards(board_match.group(1))
    else:
        cards = parse_cards(text)
        hand, board = cards[:2], cards[2:]
    if len(hand) != 2:
        raise DeckError(f"手牌需要正好 2 张，目前识别到 {len(hand)} 张。")
    if len(board) > 5:
        raise DeckError("公共牌最多 5 张。")
    if set(hand) & set(board):
        raise DeckError("手牌和公共牌不能重复。")
    return hand, board


def full_deck() -> list[Card]:
    return [Card(rank, suit) for rank, suit in product(RANKS, SUITS)]


def remaining_deck(known: Iterable[Card]) -> list[Card]:
    known = list(known)
    known_set = set(known)
    deck = full_deck()
    if len(known_set) != len(known):
        raise DeckError("输入牌面存在重复。")
    return [card for card in deck if card not in known_set]

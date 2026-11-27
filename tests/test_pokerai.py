from __future__ import annotations

import json
import os
import sys
from pathlib import Path
import unittest
from unittest.mock import MagicMock, patch
from urllib.error import URLError
from urllib.parse import parse_qs

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from pokerai.cards import Card, DeckError, parse_cards
from pokerai.evaluator import best_hand, hand_name, rank_five
from pokerai.explainer import MAX_QUESTION_LENGTH, explain_with_model, offline_explanation
from pokerai.simulator import calculate_equity, calculate_outs
from poker_app import render


class CardAndEvaluatorTests(unittest.TestCase):
    def test_chinese_and_compact_card_notation(self) -> None:
        cards = parse_cards("黑桃A、红桃K、方块10、梅花2")
        self.assertEqual([card.short for card in cards], ["As", "Kh", "Td", "2c"])

    def test_duplicate_cards_are_rejected(self) -> None:
        with self.assertRaises(DeckError):
            parse_cards("As、As")

    def test_ace_low_straight(self) -> None:
        cards = parse_cards("As、2d、3h、4c、5s")
        self.assertEqual(hand_name(rank_five(cards)), "顺子")
        self.assertEqual(rank_five(cards), (4, 5))

    def test_best_seven_card_hand_uses_best_five(self) -> None:
        cards = parse_cards("As、Ks、Qs、Js、Ts、2d、2c")
        self.assertEqual(hand_name(best_hand(cards)), "同花顺")


class SimulationTests(unittest.TestCase):
    def test_made_royal_flush_has_certain_equity(self) -> None:
        hero = parse_cards("As、Ks")
        board = parse_cards("Qs、Js、Ts、2d、2c")
        result = calculate_equity(hero, board, exact=True)
        self.assertEqual(result.win_probability, 1.0)
        self.assertEqual(result.tie_probability, 0.0)
        self.assertEqual(result.loss_probability, 0.0)

    def test_exact_river_result_is_reproducible(self) -> None:
        hero = parse_cards("As、Kd")
        board = parse_cards("Ah、7c、2d、9s、3h")
        first = calculate_equity(hero, board, exact=True)
        second = calculate_equity(hero, board, exact=True)
        self.assertEqual((first.wins, first.ties, first.losses), (second.wins, second.ties, second.losses))
        self.assertEqual(first.samples, 990)

    def test_monte_carlo_is_reproducible_with_seed(self) -> None:
        hero = parse_cards("As、Ks")
        board = parse_cards("Qs、7d、2c")
        first = calculate_equity(hero, board, iterations=2000, seed=7)
        second = calculate_equity(hero, board, iterations=2000, seed=7)
        self.assertEqual((first.wins, first.ties, first.losses), (second.wins, second.ties, second.losses))

    def test_multiway_equity_uses_pot_share(self) -> None:
        hero = parse_cards("As、Ks")
        board = parse_cards("Qs、Js、Ts、2d、2c")
        result = calculate_equity(hero, board, opponents=3, iterations=500, seed=7)
        self.assertEqual(result.opponents, 3)
        self.assertEqual(result.samples, 500)
        self.assertEqual(result.wins + result.ties + result.losses, result.samples)
        self.assertEqual(result.equity, 1.0)

    def test_multiway_board_tie_splits_equity(self) -> None:
        hero = parse_cards("2c、3c")
        board = parse_cards("As、Ks、Qs、Js、Ts")
        result = calculate_equity(hero, board, opponents=3, iterations=500, seed=7)
        self.assertEqual(result.wins, 0)
        self.assertEqual(result.ties, result.samples)
        self.assertAlmostEqual(result.equity, 0.25)

    def test_invalid_opponent_count_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            calculate_equity(parse_cards("As、Ks"), [], opponents=0, iterations=100)
        with self.assertRaises(ValueError):
            calculate_equity(parse_cards("As、Ks"), [], opponents=9, iterations=100)

    def test_outs_improve_pair_to_three_of_a_kind_or_better(self) -> None:
        hero = parse_cards("As、Ad")
        board = parse_cards("7c、2h、Ks")
        outs = calculate_outs(hero, board)
        self.assertEqual(len(outs), 11)
        self.assertEqual(sum(card.rank == 14 for card in outs), 2)

    def test_offline_explanation_uses_calculated_values(self) -> None:
        result = calculate_equity(parse_cards("As、Ks"), parse_cards("Qs、7d、2c"), iterations=1000, seed=42)
        explanation = offline_explanation(result)
        self.assertIn("胜率", explanation)
        self.assertIn("样本数", explanation)

    def test_preflop_calculation_accepts_empty_board(self) -> None:
        page = render(parse_qs("hero=As%2CKs&board=&opponents=1&iterations=1000", keep_blank_values=True))
        self.assertIn("尚未形成完整五张牌型", page)
        self.assertIn("1 名对手 Equity", page)
        self.assertIn("黑桃 = s", page)

    def test_empty_hero_shows_input_prompt_without_using_defaults(self) -> None:
        page = render(parse_qs("hero=&board=", keep_blank_values=True))
        self.assertIn("请先输入自己的两张手牌", page)
        self.assertIn('name="board" value=""', page)


class ModelExplainerTests(unittest.TestCase):
    def setUp(self) -> None:
        result = calculate_equity(
            parse_cards("As Ks"), parse_cards("Qs Js Ts 2d 3c"), iterations=10, seed=42
        )
        self.result = result
        settings = patch.dict(
            os.environ,
            {
                "LLM_API_KEY": "example-key",
                "LLM_BASE_URL": "https://example.invalid/v1/",
                "LLM_MODEL": "example-model",
                "LLM_TIMEOUT_SECONDS": "8",
            },
            clear=True,
        )
        settings.start()
        self.addCleanup(settings.stop)

    @patch("pokerai.explainer.request.urlopen")
    def test_configured_api_returns_explanation(self, urlopen: MagicMock) -> None:
        response = urlopen.return_value.__enter__.return_value
        response.read.return_value = json.dumps(
            {"choices": [{"message": {"content": "模型说明"}}]}
        ).encode("utf-8")
        self.assertEqual(
            explain_with_model(self.result, "问" * (MAX_QUESTION_LENGTH + 1)),
            ("模型说明", "模型 API：example-model"),
        )
        req = urlopen.call_args.args[0]
        self.assertEqual(req.full_url, "https://example.invalid/v1/chat/completions")
        self.assertEqual(req.get_header("Authorization"), "Bearer example-key")
        self.assertEqual(urlopen.call_args.kwargs["timeout"], 8)
        payload = json.loads(req.data)
        self.assertEqual(payload["model"], "example-model")
        self.assertEqual(payload["max_tokens"], 350)
        self.assertFalse(payload["enable_thinking"])
        self.assertIn('"hero": ["As", "Ks"]', payload["messages"][1]["content"])
        self.assertEqual(payload["messages"][1]["content"].count("问"), MAX_QUESTION_LENGTH + 1)

    @patch("pokerai.explainer.request.urlopen")
    def test_empty_response_and_network_failure_use_offline_explanation(self, urlopen: MagicMock) -> None:
        response = urlopen.return_value.__enter__.return_value
        response.read.return_value = b'{"choices":[{"message":{"content":null}}]}'
        expected = (offline_explanation(self.result), "离线解释器（模型 API 不可用）")
        self.assertEqual(explain_with_model(self.result), expected)
        urlopen.side_effect = URLError("unavailable")
        self.assertEqual(explain_with_model(self.result), expected)

    @patch("pokerai.explainer.request.urlopen")
    def test_missing_api_key_skips_network_call(self, urlopen: MagicMock) -> None:
        del os.environ["LLM_API_KEY"]
        self.assertEqual(explain_with_model(self.result)[1], "离线解释器")
        urlopen.assert_not_called()


if __name__ == "__main__":
    unittest.main()

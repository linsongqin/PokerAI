from __future__ import annotations

import json
import os
from dataclasses import asdict
from urllib import request

from .cards import Card
from .simulator import EquityResult


def _percent(value: float) -> str:
    return f"{value * 100:.2f}%"


def offline_explanation(result: EquityResult) -> str:
    low, high = result.confidence_interval_95
    outs = "、".join(card.symbol for card in result.outs[:18]) or "暂无能直接提升牌型的下一张牌"
    distribution = "；".join(f"{name} {_percent(prob)}" for name, prob in result.river_distribution.items())
    opponent_text = f"{result.opponents} 个随机对手" if result.opponents > 1 else "1 个随机对手"
    equity_text = "多人 Equity 按英雄实际分到的底池份额平均计算" if result.opponents > 1 else "单挑 Equity 按胜率加一半平局率计算"
    return (
        f"当前最佳牌型是{result.current_hand}。在 {opponent_text}的假设下，"
        f"胜率为 {_percent(result.win_probability)}，平局概率为 {_percent(result.tie_probability)}，"
        f"失败概率为 {_percent(result.loss_probability)}，Equity 为 {_percent(result.equity)}。"
        f"本次使用{result.method}，样本数为 {result.samples:,}。"
        f"如果是蒙特卡洛结果，95% 近似区间为 {_percent(low)} 至 {_percent(high)}。"
        f"下一张牌中能让牌型类别提升的牌有 {len(result.outs)} 张，包括：{outs}。"
        f"到河牌的牌型分布为：{distribution}。"
        f"{equity_text}。这里的‘胜率’建立在对手随机发牌的假设上，不能代表已知对手范围下的结果。"
    )


def _structured_result(result: EquityResult) -> dict:
    return {
        "hero": [card.short for card in result.hero],
        "board": [card.short for card in result.board],
        "opponents": result.opponents,
        "current_hand": result.current_hand,
        "method": result.method,
        "samples": result.samples,
        "win_probability": result.win_probability,
        "tie_probability": result.tie_probability,
        "loss_probability": result.loss_probability,
        "equity": result.equity,
        "outs": [card.short for card in result.outs],
        "river_distribution": result.river_distribution,
    }


def explain_with_ollama(result: EquityResult, question: str = "") -> tuple[str, str]:
    """Use an optional local Ollama model, then fall back without network."""
    model = os.getenv("OLLAMA_MODEL")
    if not model:
        return offline_explanation(result), "离线解释器"
    base_url = os.getenv("OLLAMA_URL", "http://127.0.0.1:11434").rstrip("/")
    prompt = (
        "你是德州扑克概率讲解助手。只能根据给定 JSON 解释，不要编造牌面或概率。"
        "明确说明这是对随机对手的假设，多人局 Equity 按底池份额计算，不提供下注建议。使用简洁中文。\n"
        f"数据：{json.dumps(_structured_result(result), ensure_ascii=False)}\n"
        f"用户问题：{question or '请解释这次计算结果。'}"
    )
    body = json.dumps({"model": model, "prompt": prompt, "stream": False}, ensure_ascii=False).encode("utf-8")
    req = request.Request(
        f"{base_url}/api/generate",
        data=body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with request.urlopen(req, timeout=20) as response:
            payload = json.loads(response.read().decode("utf-8"))
        return payload["response"].strip(), f"本地模型：{model}"
    except Exception:
        return offline_explanation(result), "离线解释器（本地模型不可用）"

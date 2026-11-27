from __future__ import annotations

import json
import os
from urllib import request

from .simulator import EquityResult


MAX_QUESTION_LENGTH = 500


def _percent(value: float) -> str:
    return f"{value * 100:.2f}%"


def offline_explanation(result: EquityResult) -> str:
    low, high = result.confidence_interval_95
    outs = "、".join(card.symbol for card in result.outs[:18]) or "暂无能直接提升牌型的下一张牌"
    distribution = "，".join(
        f"{name} {_percent(prob)}" for name, prob in result.river_distribution.items()
    )
    opponent_text = f"{result.opponents} 个随机对手" if result.opponents > 1 else "1 个随机对手"
    equity_text = (
        "多人 Equity 按英雄实际分到的底池份额平均计算"
        if result.opponents > 1
        else "单挑 Equity 按胜率加一半平局率计算"
    )
    return (
        f"当前最佳牌型是{result.current_hand}。在 {opponent_text} 的假设下，"
        f"胜率为 {_percent(result.win_probability)}，平局概率为 {_percent(result.tie_probability)}，"
        f"失败概率为 {_percent(result.loss_probability)}，Equity 为 {_percent(result.equity)}。"
        f"本次使用{result.method}，样本数为 {result.samples:,}。"
        f"如果是蒙特卡洛结果，95% 近似区间为 {_percent(low)} 至 {_percent(high)}。"
        f"下一张牌中能让牌型类别提升的牌有 {len(result.outs)} 张，包括：{outs}。"
        f"到河牌的牌型分布为：{distribution}。"
        f"{equity_text}。这里的胜率建立在对手随机发牌的假设上，不能代表已知对手范围下的结果。"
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


def _model_prompt(result: EquityResult, question: str) -> str:
    data = json.dumps(_structured_result(result), ensure_ascii=False)
    user_question = question.strip()[:MAX_QUESTION_LENGTH] or "请解释这次计算结果。"
    return f"计算数据：{data}\n用户问题：{user_question}"


def _content_from_response(payload: dict) -> str:
    content = payload["choices"][0]["message"]["content"]
    if isinstance(content, str):
        return content.strip()
    if isinstance(content, list):
        parts = [
            part["text"]
            for part in content
            if isinstance(part, dict) and isinstance(part.get("text"), str)
        ]
        return "".join(parts).strip()
    return ""


def explain_with_model(result: EquityResult, question: str = "") -> tuple[str, str]:
    """Call an OpenAI-compatible API when configured, then use the offline fallback."""
    api_key = (os.getenv("DASHSCOPE_API_KEY") or os.getenv("LLM_API_KEY") or "").strip()
    base_url = (
        os.getenv("LLM_BASE_URL")
        or "https://maas.qianwenaiapi.com/compatible-mode/v1"
    ).strip().rstrip("/")
    model = os.getenv("LLM_MODEL") or "qwen3.8-flash"
    model = model.strip()
    if not all((api_key, base_url, model)):
        return offline_explanation(result), "离线解释器"

    try:
        body = json.dumps(
            {
                "model": model,
                "messages": [
                    {
                        "role": "system",
                        "content": (
                            "用简洁中文解释给定的德州扑克概率数据。"
                            "说明结果基于随机对手假设，多人局 Equity 按实际底池份额计算。"
                            "不要重新计算或编造牌面与概率，不提供下注建议。"
                        ),
                    },
                    {"role": "user", "content": _model_prompt(result, question)},
                ],
                "temperature": 0.2,
                "max_tokens": 350,
                "extra_body": {"enable_thinking": False},
            },
            ensure_ascii=False,
        ).encode("utf-8")
        req = request.Request(
            f"{base_url}/chat/completions",
            data=body,
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        timeout = float(os.getenv("LLM_TIMEOUT_SECONDS", "8"))
        with request.urlopen(req, timeout=timeout) as response:
            payload = json.loads(response.read().decode("utf-8"))
        text = _content_from_response(payload)
        if text:
            return text, f"模型 API：{model}"
    except Exception:
        pass
    return offline_explanation(result), "离线解释器（模型 API 不可用）"


# Keep the old import name working for callers that used the previous version.
explain_with_ollama = explain_with_model

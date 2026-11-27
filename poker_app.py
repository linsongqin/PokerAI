from __future__ import annotations

import html
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from pokerai.cards import DeckError, parse_cards
from pokerai.explainer import explain_with_model
from pokerai.simulator import calculate_equity


DEFAULT_HERO = ""
DEFAULT_BOARD = ""


def _pct(value: float) -> str:
    return f"{value * 100:.2f}%"


def _card_list(cards: list) -> str:
    return "、".join(card.symbol for card in cards) if cards else "无"


def _result_html(result, question: str) -> str:
    explanation, explanation_source = explain_with_model(result, question)
    rows = "".join(
        f"<tr><td>{html.escape(name)}</td><td>{count:,}</td><td>{_pct(count / result.samples)}</td></tr>"
        for name, count in sorted(result.hand_distribution.items(), key=lambda item: -item[1])
    )
    low, high = result.confidence_interval_95
    ci = ""
    if result.method.startswith("蒙特"):
        ci = f"<p class='muted'>95% 近似区间：{_pct(low)} 至 {_pct(high)}</p>"
    return f"""
    <section class="results">
      <div class="metrics">
        <div><span>获胜概率</span><strong>{_pct(result.win_probability)}</strong></div>
        <div><span>平局概率</span><strong>{_pct(result.tie_probability)}</strong></div>
        <div><span>失败概率</span><strong>{_pct(result.loss_probability)}</strong></div>
        <div class="accent"><span>{result.opponents} 名对手 Equity</span><strong>{_pct(result.equity)}</strong></div>
      </div>
      <p><b>当前牌型：</b>{html.escape(result.current_hand)}　<b>样本数：</b>{result.samples:,}　<b>计算方式：</b>{html.escape(result.method)}</p>
      {ci}
      <h2>下一张牌的牌型提升 Outs</h2>
      <p class="outs">{html.escape(_card_list(list(result.outs)))}</p>
      <h2>到河牌的牌型分布</h2>
      <table><tr><th>牌型</th><th>样本数</th><th>概率</th></tr>{rows}</table>
      <h2>AI 牌局解释</h2>
      <p class="explanation">{html.escape(explanation)}</p>
      <p class="muted">解释来源：{html.escape(explanation_source)}</p>
    </section>
    """


def render(query: dict[str, list[str]]) -> str:
    hero_text = query.get("hero", [DEFAULT_HERO])[0]
    board_text = query.get("board", [DEFAULT_BOARD])[0]
    question = query.get("question", [""])[0]
    iterations_text = query.get("iterations", ["20000"])[0]
    opponents_text = query.get("opponents", ["1"])[0]
    exact = query.get("exact", [""])[0] == "1"
    error = ""
    result_section = ""
    try:
        if not hero_text.strip():
            raise DeckError("请先输入自己的两张手牌。公共牌可以留空，用于计算翻牌前概率。")
        hero = parse_cards(hero_text)
        board = parse_cards(board_text) if board_text.strip() else []
        iterations = max(1_000, min(500_000, int(iterations_text)))
        opponents = int(opponents_text)
        result = calculate_equity(hero, board, opponents=opponents, iterations=iterations, seed=42, exact=exact)
        result_section = _result_html(result, question)
    except (DeckError, ValueError) as exc:
        error = f"<p class='error'>{html.escape(str(exc))}</p>"
    checked = " checked" if exact else ""
    return f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>PokerAI 德州扑克概率计算器</title>
<style>
body{{font-family:system-ui,-apple-system,"Segoe UI",sans-serif;background:#f5f7fb;color:#202938;margin:0}}
main{{max-width:1050px;margin:0 auto;padding:34px 20px 70px}}
h1{{font-size:32px;color:#173b67;margin-bottom:8px}}h2{{font-size:19px;color:#214c7b;margin-top:24px}}
.subtitle{{color:#5d6b7b;margin-top:0}}section{{background:#fff;border-radius:16px;padding:22px;margin-top:20px;box-shadow:0 5px 20px #16385b12}}
label{{display:block;font-weight:650;margin:12px 0 6px}}input[type=text],input[type=number]{{width:100%;box-sizing:border-box;padding:11px;border:1px solid #cbd5e1;border-radius:9px;font-size:16px}}
.grid{{display:grid;grid-template-columns:1fr 1fr;gap:18px}}.options{{display:flex;gap:20px;align-items:center;flex-wrap:wrap}}
button{{margin-top:18px;background:#1769aa;color:#fff;border:0;border-radius:9px;padding:12px 22px;font-size:16px;font-weight:650;cursor:pointer}}button:hover{{background:#0f4f84}}
.metrics{{display:grid;grid-template-columns:repeat(4,1fr);gap:10px}}.metrics div{{background:#eef4fa;border-radius:12px;padding:15px}}.metrics span{{display:block;color:#607084;font-size:13px}}.metrics strong{{display:block;color:#173b67;font-size:26px;margin-top:6px}}.metrics .accent{{background:#e3f5ed}}.metrics .accent strong{{color:#087447}}
.outs{{line-height:2;background:#f8fafc;padding:11px;border-radius:9px}}table{{width:100%;border-collapse:collapse}}th,td{{padding:10px;border-bottom:1px solid #e5eaf0;text-align:left}}th{{background:#f7f9fc}}.explanation{{line-height:1.8;background:#f8fafc;border-left:4px solid #1769aa;padding:13px 16px}}.muted{{color:#667587;font-size:13px}}.error{{background:#fff0f0;color:#a11616;padding:12px;border-radius:9px}}.note{{background:#fff8e7;padding:13px;border-radius:10px;color:#765318;line-height:1.6}}
.suit-guide{{background:#f1f6fb;color:#42566d;border-radius:8px;padding:10px 12px;font-size:14px}}
@media(max-width:700px){{.grid,.metrics{{grid-template-columns:1fr 1fr}}}}
</style></head><body><main>
<h1>♠ PokerAI 德州扑克概率计算器</h1>
<p class="subtitle">输入手牌、公共牌和对手人数，计算对随机对手的胜率、Equity、Outs 与牌型分布。</p>
<section><form method="get"><div class="grid"><div><label for="hero">我的两张手牌</label><input id="hero" name="hero" value="{html.escape(hero_text)}"><p class="muted">必填。示例：黑桃A、黑桃K　或　As Kh</p></div><div><label for="board">公共牌（可留空，或输入 3 / 4 / 5 张）</label><input id="board" name="board" value="{html.escape(board_text)}"><p class="muted">留空即可计算翻牌前概率。示例：黑桃Q、黑桃7、红桃2</p></div></div>
<p class="suit-guide"><b>花色简写：</b>♠ 黑桃 = s　♥ 红桃 = h　♦ 方块 = d　♣ 梅花 = c</p>
<div class="options"><label>对手人数 <input type="number" name="opponents" value="{html.escape(opponents_text)}" min="1" max="8" step="1" style="width:90px"></label><label><input type="checkbox" name="exact" value="1"{checked}> 使用精确枚举（建议转牌或河牌，人数多时计算量会明显增加）</label><label>蒙特卡洛次数 <input type="number" name="iterations" value="{html.escape(iterations_text)}" min="1000" max="500000" step="1000" style="width:130px"></label></div>
<label for="question">想让解释器说明什么（可选）</label><input id="question" name="question" value="{html.escape(question)}" placeholder="例如：为什么这里有同花听牌？"><button type="submit">计算概率</button></form>{error}</section>
{result_section}
<section><h2>计算假设</h2><div class="note">当前版本使用 Texas Hold’em 和 1—8 个随机对手。对手从剩余牌中依次随机获得两张牌。多人局的 Equity 按每局英雄实际分到的底池份额计算，英雄单独获胜记 1，和 1 名对手平分记 0.5，和 2 名对手平分记 0.333。胜率不代表已知对手范围下的结果。Outs 表示下一张牌能提升牌型类别的未知牌张数，不等同于必胜牌。核心概率计算完全离线，不需要 API Key。</div></section>
<section><h2>AI 的作用</h2><p>系统先用确定性算法计算牌型和概率，再由解释器生成中文说明。部署到 Vercel 后，可以通过 <code>LLM_API_KEY</code>、<code>LLM_BASE_URL</code> 和 <code>LLM_MODEL</code> 接入 OpenAI-compatible API。没有配置这些变量或接口调用失败时，页面会自动使用离线解释器。</p></section>
</main></body></html>"""


class Handler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        body = render(parse_qs(urlparse(self.path).query, keep_blank_values=True)).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format: str, *args: object) -> None:
        return


if __name__ == "__main__":
    server = ThreadingHTTPServer(("127.0.0.1", 8787), Handler)
    print("PokerAI 已启动：http://127.0.0.1:8787")
    print("按 Ctrl+C 停止")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        server.server_close()

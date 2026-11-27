# PokerAI 德州扑克概率计算与牌局解释助手

这是一个 Texas Hold'em 概率计算 Demo。用户输入自己的两张手牌、0—5 张公共牌和对手人数，程序计算对随机对手的获胜概率、平局概率、失败概率、Equity、牌型提升 Outs 以及到河牌的牌型分布。

核心概率算法不需要 API Key、网络连接或第三方服务。页面默认使用本地解释器生成中文说明。部署到 Vercel 后，可以通过 OpenAI-compatible API 接入外部模型，牌面和概率仍由确定性算法计算。

## 接入模型 API

使用 Qwen 付费 API 时，在 Vercel 项目 **Settings → Environment Variables** 中为 **Production** 添加以下三个变量。保存后重新部署。

```text
DASHSCOPE_API_KEY=你的 Qwen API Key
LLM_BASE_URL=https://maas.qianwenaiapi.com/compatible-mode/v1
LLM_MODEL=qwen3.8-flash
```

代码会请求 `{LLM_BASE_URL}/chat/completions`，并自动发送 `enable_thinking=false` 以控制延迟和输出量。使用其他兼容服务时，可以把 `DASHSCOPE_API_KEY` 换成 `LLM_API_KEY`，再一起替换 API 地址和模型名。

API Key 保存在服务端环境变量中。每次成功计算都会尝试向配置的服务发送计算结果和可选问题，模型输出限制为 350 tokens。变量缺失、额度耗尽或调用失败时，页面自动使用离线解释器。使用付费模型公开部署时，请在服务商侧为这把密钥设置用量或消费上限。

## 运行

在 `pokerai_project` 目录打开 PowerShell：

```powershell
py poker_app.py
```

浏览器打开：

```text
http://127.0.0.1:8787
```

运行测试：

```powershell
py -m unittest discover -s tests -v
```

## 输入示例

网页首次打开时手牌和公共牌均为空。手牌必须由用户输入，公共牌可以留空。手牌可以写成：

```text
黑桃A、黑桃K
```

也可以写成：

```text
As Kh
```

花色简写为 `s` 黑桃、`h` 红桃、`d` 方块、`c` 梅花。例如 `As Kh` 表示黑桃 A 和红桃 K。

公共牌留空时，程序计算翻牌前概率。进入翻牌、转牌或河牌后，可以输入 3、4 或 5 张公共牌，例如：

```text
黑桃Q、黑桃7、红桃2
```

转牌或河牌已经确定时，可以勾选精确枚举。翻牌前和翻牌阶段默认使用固定随机种子的 Monte Carlo 模拟，网页默认 20,000 次，并显示样本数与 95% 近似区间。

## 计算假设

- Texas Hold'em 规则
- 支持 1—8 个随机对手
- 对手从剩余牌中均匀随机获得两张牌
- 胜率、平局率和失败率总和为 100%
- 单挑 Equity = 胜率 + 0.5 × 平局率，多人 Equity 按每局实际底池份额平均计算
- Outs 表示下一张牌能让牌型类别提升的未知牌张数，不等同于必胜牌

这不是针对已知对手范围的下注建议工具。真实牌局中，对手范围、弃牌行为和位置信息都会影响决策。

## 项目结构

```text
poker_app.py              标准库网页 Demo
pokerai/cards.py          牌面解析、牌库和重复牌校验
pokerai/evaluator.py      五张牌和七张牌最佳牌型评估
pokerai/simulator.py      精确枚举、Monte Carlo、Outs 和牌型分布
pokerai/explainer.py      离线解释器和 OpenAI-compatible API 适配器
tests/test_pokerai.py     自动化测试
docs/POKER_REPORT.md      项目报告
```

# Documentation

| File | Content |
|---|---|
| [architecture.md](architecture.md) | Event loop, modules and repository layout |
| [data.md](data.md) | Data format, data sources, cleaning your own files, loading them, and what must not be committed |
| [execution.md](execution.md) | [Trading rules](execution.md#trading-rules) (what the broker allows when filling an order), commission and slippage models, the [broker](execution.md#broker) (fill price step by step, fills and rejections, worked example) |
| [portfolio.md](portfolio.md) | Cash, position and the equity curve: applying fills, marking to market, order of calls, worked example |
| [strategy.md](strategy.md) | Writing a strategy: reading data, placing, viewing and cancelling orders, fill rules |

Planned as the modules are implemented:

- `metrics.md`: definition and units of each metric (daily vs. annualized, simple vs. log returns, risk-free rate)

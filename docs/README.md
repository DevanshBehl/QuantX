# QUANTX documentation

These documents describe how QUANTX works and why it is built the way it is. They are kept in
step with the code: when a module changes, its document changes in the same pull request.

| Document | Read it for |
|---|---|
| [architecture.md](architecture.md) | The big picture: layers, modules, how a request flows, what is built so far |
| [data_pipeline.md](data_pipeline.md) | Module A: where market data comes from, every cleaning rule and its reason, snapshots |
| [data_analysis.md](data_analysis.md) | What the data shows (fat tails, volatility, correlations) and what that means for the models |
| [indicators.md](indicators.md) | RSI, MACD, moving averages, Bollinger Bands, ATR: formulas, meaning, how they are verified |
| [features.md](features.md) | The modelling dataset: every feature, how labels are defined and chosen, splits with purge and embargo |
| [models.md](models.md) | Module C: the three direction models, how they are scored and tuned, saved models and the registry, results |
| [decision_engine.md](decision_engine.md) | Module E: BUY / SELL / HOLD / NO TRADE rules, expected return, stops and sizing, thresholds chosen on validation |
| [detector.md](detector.md) | Module B: z-scores, pattern rules, Isolation Forest, synthetic events, and what OHLCV-only detection cannot show |
| [backtesting.md](backtesting.md) | Modules F and G: stops, sizing, portfolio limits, the event-driven backtester and its metrics |
| [performance.md](performance.md) | Measured API, prediction, backtest and scan times against the plan's targets (generated) |
| [database.md](database.md) | Every table, what a row means, and the constraints that protect it |
| [configuration.md](configuration.md) | Every setting in `config/default.yaml` and environment variables |
| [decisions.md](decisions.md) | Design decisions with the alternatives considered and the reasons for the choice |
| [development.md](development.md) | Setting up, running, testing, and the team workflow |

The full specification, including modules not yet built, is [`plan.md`](../plan.md). Where these
documents and the plan disagree, these documents describe what the code actually does, and
[decisions.md](decisions.md) records why it differs.

## Status

| Module | Name | State |
|---|---|---|
| A | Market data ingestion | **Built** (providers, cleaning, snapshots, storage, CLI) |
| — | Features | **Built** (indicators, 32 features, labels, purged splits, pooled dataset) |
| B | Manipulation & anomaly detection | **Built**: Layers 1–3, SAS, alerts, evaluation (O2 met at the HIGH threshold) |
| C | Price direction prediction | **Built** (three models, walk-forward tuning, registry) |
| D | Probability calibration | **Built**: sigmoid calibration, reliability rule (models not yet reliable), abstention |
| E | Trading decision engine | **Built**: rules, reason codes, explanations, expected return, thresholds chosen on validation |
| F | Risk management | **Built**: volatility, ATR stops and targets, sizing, portfolio exposure / risk / limits |
| G | Backtesting | **Built**: engine, walk-forward predictions, statistics (bootstrap CI, deflated Sharpe, costs, random baseline), backtest API; development-period results |
| H | Dashboard | Design system from design.md; Scanner, Asset Research, Surveillance, Predictive Research and Decision Intelligence built; Overview, Risk, Backtesting and landing page in Week 12 |

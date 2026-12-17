# QUANTX — Project Plan

## AI-Powered Market Intelligence & Probabilistic Trading System

> **Detect Anomalies. Predict Probabilities. Trade Intelligently.**

| Item | Value |
|---|---|
| Document | `plan.md`, the master planning document |
| Project type | University capstone (AI/ML + quantitative finance) |
| Status | Planning. No application code yet |
| Plan date | 2026-12-14 |
| Duration | 14 weeks (MVP) |
| Usage scope | Academic research, market surveillance research and **simulated** trading only |

> **Disclaimer (also shown in the product UI):** QUANTX is not investment advice. It does not trade real money or connect to any broker. Anomaly alerts are statistical signals, **not proof of market manipulation**. Model probabilities are estimates whose reliability is measured empirically. They are not guarantees.

---

## Table of Contents

1. [Executive Summary](#1-executive-summary)
2. [Problem Statement](#2-problem-statement)
3. [Project Objectives](#3-project-objectives)
4. [MVP Scope](#4-mvp-scope)
5. [Functional Requirements](#5-functional-requirements)
6. [Non-Functional Requirements](#6-non-functional-requirements)
7. [System Architecture](#7-system-architecture)
8. [Module Specifications](#8-module-specifications)
9. [Market Data Strategy](#9-market-data-strategy)
10. [Feature Engineering](#10-feature-engineering)
11. [ML Model Architecture](#11-ml-model-architecture)
12. [Manipulation Detection Methodology](#12-manipulation-detection-methodology)
13. [Probability Calibration](#13-probability-calibration)
14. [Trading Decision Methodology](#14-trading-decision-methodology)
15. [Risk Management](#15-risk-management)
16. [Backtesting Methodology](#16-backtesting-methodology)
17. [Database Schema](#17-database-schema)
18. [Backend API Design](#18-backend-api-design)
19. [Frontend Architecture](#19-frontend-architecture)
20. [Repository Structure](#20-repository-structure)
21. [Testing Strategy](#21-testing-strategy)
22. [Evaluation Metrics](#22-evaluation-metrics)
23. [Security and Ethical Considerations](#23-security-and-ethical-considerations)
24. [Week-by-Week Development Plan](#24-week-by-week-development-plan)
25. [Acceptance Criteria](#25-acceptance-criteria)
26. [Final Demonstration Plan](#26-final-demonstration-plan)
27. [References and Research Papers](#27-references-and-research-papers)
- [Appendix A: Pre-Planning Findings](#appendix-a-pre-planning-findings)
- [Appendix B: Default Configuration](#appendix-b-default-configuration)
- [Appendix C: Glossary](#appendix-c-glossary)

---

## 1. Executive Summary

QUANTX is a research-grade market intelligence platform built on free, historical daily OHLCV data. It combines four analytical capabilities in one auditable pipeline:

1. **Market anomaly detection.** A transparent, three-layer detector (statistical z-scores, rolling-window price/volume rules and Isolation Forest) produces a 0–100 *Suspicious Activity Score* for pump-and-dump-like price-volume patterns. Every alert comes with its supporting evidence.
2. **Probabilistic direction prediction.** A three-class classifier (UP / DOWN / SIDEWAYS over a configurable horizon). Logistic Regression is the baseline and XGBoost the primary model. Both are trained with strictly chronological, purged splits.
3. **Probability calibration.** Platt scaling and isotonic regression, evaluated with Brier score, log loss, Expected Calibration Error and reliability diagrams. The aim is that "68% UP" means roughly 68% empirically. An explicit **abstention** mechanism refuses to predict when the evidence is weak.
4. **Cost-aware decision engine, risk management and backtesting.** The engine turns calibrated probabilities into BUY / SELL / HOLD / NO TRADE using expected net return after costs, ATR-based stops, position sizing and a manipulation-risk veto. A custom event-driven backtester then validates it against buy-and-hold with next-bar execution, transaction costs and slippage.

The system is a **FastAPI + SQLite** backend with a **React + TypeScript + Vite + Tailwind** dashboard (TradingView Lightweight Charts and Recharts). It has eight pages and a dark, institutional design. The dashboard visibly separates **historical data**, **model predictions** and **simulated results**.

**Research contributions:** (a) a calibrated, abstaining three-class direction model with honest out-of-sample evaluation; (b) an explainable OHLCV-only anomaly score validated on synthetic injected events and documented historical episodes; (c) a leakage-free, cost-aware backtest that shows whether calibrated probabilities lead to any economic value over buy-and-hold. **A negative or neutral result is acceptable and will be reported honestly.** Daily equity returns are hard to predict, and the project's value is in rigorous measurement, not in a promise of profit.

---

## 2. Problem Statement

Retail and academic market participants face three related problems:

1. **Manipulation and abnormal activity are hard to spot.** Pump-and-dump schemes inflate prices through coordinated buying and promotion, then sell into the rally and leave late buyers with losses (SEC/Investor.gov investor alerts; Aggarwal & Wu, 2006). Surveillance tools at exchanges and regulators use order-book and participant-level data that the public cannot access. What remains is OHLCV data, which can show *symptoms* (volume spikes, rapid run-ups, reversals) but not *intent*.
2. **Predictions are usually overconfident point forecasts.** Most student and hobbyist trading models output "BUY" or a predicted price with no measure of reliability. Modern classifiers are often miscalibrated (Niculescu-Mizil & Caruana, 2005; Guo et al., 2017), so a "90% confident" signal may be right far less often than 90% of the time.
3. **Backtests are routinely invalid.** Look-ahead bias, leakage from overlapping labels, same-bar execution, ignored costs and multiple-testing overfitting make reported results look much better than reality (Bailey et al., 2017; López de Prado, 2018).

QUANTX addresses these with one pipeline built for transparency. It flags suspicious activity while stating its limits, produces calibrated probabilities that can abstain, makes cost-aware decisions that may decline to trade, and evaluates everything out-of-sample under realistic execution assumptions.

---

## 3. Project Objectives

| # | Objective | Measurable target (MVP) |
|---|---|---|
| O1 | Ingest, clean and validate multi-asset daily OHLCV from a free provider through a provider-independent interface | ≥ 25 assets × ≥ 10 years; 100% of stored rows pass validation rules |
| O2 | Detect suspicious price-volume activity with an explainable 0–100 score | On synthetic injected pump-and-dump events: recall ≥ 0.80 at ≤ 1 false alert per asset-year on clean baseline data (target, to be measured) |
| O3 | Predict calibrated UP/DOWN/SIDEWAYS probabilities | XGBoost log loss < baseline LR and < climatological (class-prior) baseline on the held-out test set; post-calibration ECE ≤ 0.05 (target) |
| O4 | Generate explainable BUY/SELL/HOLD/NO TRADE decisions | Every decision has probabilities, expected net return, stop, target, R:R, manipulation risk and a text explanation |
| O5 | Enforce model-independent risk management | Position sizing, stops and exposure limits computed without reference to the model |
| O6 | Run realistic backtests | Next-bar execution, costs and slippage; all eight required metrics plus a buy-and-hold benchmark |
| O7 | Deliver a professional dashboard | 8 pages, dark theme, responsive, clear labelling of historical vs predicted vs simulated |
| O8 | Reproducibility | One command reproduces a training run from a pinned data snapshot and config, with identical metrics (fixed seeds) |

> Targets in O2 and O3 are *evaluation goals*, not assumed outcomes. If a target is not met, the final report documents the result and analyses why.

---

## 4. MVP Scope

### 4.1 In scope (Modules A–H only)

| Module | Name | Core output |
|---|---|---|
| A | Market Data Ingestion | Clean, validated OHLCV in SQLite + versioned snapshot |
| B | Manipulation & Anomaly Detection | Suspicious Activity Score (0–100), category, evidence, alerts |
| C | AI Price Direction Prediction | Raw 3-class probabilities (LR baseline, XGBoost primary) |
| D | Probability Calibration | Calibrated probabilities, reliability metrics, abstention flag |
| E | Trading Decision Engine | BUY / SELL / HOLD / NO TRADE + full rationale |
| F | Quantitative Risk Management | Stops, targets, sizing, exposure, drawdown |
| G | Historical Backtesting | Equity curve, trades, metrics, benchmark comparison |
| H | Dashboard | 8-page React application |

### 4.2 Key scoping decisions

| Decision | Choice | Rationale |
|---|---|---|
| Bar frequency | **Daily (1d)** | Free intraday history from Yahoo is short (minute data covers only recent weeks). Daily gives 10+ years for robust training and backtesting |
| Universe | ~25–30 assets: liquid US large caps, broad ETFs (SPY as benchmark), several high-volatility names and 2–3 crypto pairs (e.g. BTC-USD) | Liquid names for prediction; volatile names and crypto where anomalies are more frequent |
| Model scope | One **pooled** cross-asset model on scale-free features | More training data, less overfitting than per-asset models |
| Trading direction | **Long-only by default**; SELL = exit/avoid long. Simulated short available behind `allow_short=false` flag | Simpler and more realistic for retail; shorting costs (borrow) are out of scope |
| Execution | Signal at close *t* → fill at open *t+1* ± slippage | Removes same-bar look-ahead |
| "Real-time" | **Not claimed.** UI shows "Data as of <last bar date> (delayed/historical)" | Honesty requirement |

### 4.3 Out of scope (explicitly excluded)

Real-money or automated trading · broker integrations · live order execution · any form of market manipulation execution · spoofing/layering/wash-trading *implementation* or *detection* (these need order-book/participant data) · advanced order-book surveillance · LSTM/Transformer models · FinBERT/advanced NLP/sentiment · GARCH · distributed architecture · cloud infrastructure · Docker/Redis/PostgreSQL · complex portfolio optimization (mean-variance, Black-Litterman, etc.) · mobile apps · user accounts/multi-tenancy · intraday/tick data.

---

## 5. Functional Requirements

| ID | Module | Requirement |
|---|---|---|
| FR-A1 | A | Fetch daily OHLCV for a list of tickers over a configurable `[start, end]` range |
| FR-A2 | A | Support multiple providers behind a common `MarketDataProvider` interface (yfinance primary; CSV-file provider for offline/fallback) |
| FR-A3 | A | Normalize timestamps to UTC dates (`YYYY-MM-DD`), with exchange timezone recorded per asset |
| FR-A4 | A | Detect and remove duplicate (asset, date) rows, keeping the latest fetch |
| FR-A5 | A | Handle missing values: no forward-fill of prices across > N missing days; flag gaps; drop rows with missing close |
| FR-A6 | A | Validate rows: `low ≤ min(open, close)`, `high ≥ max(open, close)`, `volume ≥ 0`, prices > 0, no future dates |
| FR-A7 | A | Store a data-quality report per asset (rows, gaps, repaired, rejected, last date) |
| FR-A8 | A | Use split/dividend-adjusted prices consistently (`auto_adjust=True`) and record the adjustment mode |
| FR-B1 | B | Compute rolling z-scores for return, volume, range and volume-to-average ratio |
| FR-B2 | B | Compute rolling-window rules: run-up, volume spike, volatility expansion, reversal, price-volume divergence |
| FR-B3 | B | Fit Isolation Forest on trailing data only and score each bar |
| FR-B4 | B | Combine into a 0–100 Suspicious Activity Score with 4 categories |
| FR-B5 | B | Emit alerts with asset, detection timestamp, score, category, supporting indicators and text explanation |
| FR-B6 | B | Display a standing limitation notice on every anomaly view |
| FR-C1 | C | Build features and labels with a configurable horizon `h` and neutral threshold |
| FR-C2 | C | Train LR baseline and XGBoost on identical chronological splits |
| FR-C3 | C | Persist models with metadata (version, data hash, config, metrics) |
| FR-C4 | C | Serve predictions for the latest available bar of any supported asset |
| FR-D1 | D | Calibrate using Platt (sigmoid) and isotonic on a dedicated calibration split; select by validation log loss |
| FR-D2 | D | Report Brier score, log loss, ECE, reliability curves and classification metrics |
| FR-D3 | D | Abstain when max probability, margin or data quality fail thresholds |
| FR-E1 | E | Combine calibrated probabilities, indicators, anomaly score, expected net return and risk metrics |
| FR-E2 | E | Output decision, probabilities, expected return, entry reference, stop, take-profit, R:R, manipulation risk, explanation |
| FR-E3 | E | All thresholds configurable (YAML + API overrides) |
| FR-F1 | F | Compute historical volatility, ATR stop/target, R:R, position size, exposure caps, max drawdown |
| FR-F2 | F | Provide a portfolio risk overview for a simulated portfolio |
| FR-G1 | G | Simulate strategies over a date range with costs, slippage, sizing and next-bar execution |
| FR-G2 | G | Record equity curve and trade log; compute all required metrics vs buy-and-hold |
| FR-G3 | G | Use walk-forward (out-of-sample) predictions only |
| FR-H1 | H | Provide 8 pages (Overview, Scanner, Asset Analysis, Manipulation, Predictions, Signals, Risk, Backtests) |
| FR-H2 | H | Use visual labels/badges: **HISTORICAL**, **MODEL ESTIMATE**, **SIMULATED** |

---

## 6. Non-Functional Requirements

| Category | Requirement |
|---|---|
| Correctness | No look-ahead: every value at time *t* uses only data with timestamp ≤ *t*; enforced by tests |
| Reproducibility | Fixed random seeds; pinned dependency versions; data snapshot hash stored with each model and backtest |
| Performance | Cached API reads < 300 ms; single-asset prediction < 1 s; 10-year single-asset backtest < 10 s; full universe scan < 60 s on a laptop |
| Usability | Dashboard usable at ≥ 1280 px and down to tablet width (≥ 768 px); dark theme; keyboard accessible controls |
| Accessibility | WCAG AA contrast for text; signals encoded by color **and** text/icon (not color alone) |
| Maintainability | Modular packages with typed interfaces (Pydantic / TypeScript); ruff + mypy (backend), ESLint + tsc (frontend) |
| Testability | ≥ 80% line coverage on core computational modules (features, detection, decision, risk, backtesting) |
| Portability | Runs locally on macOS/Windows/Linux with Python 3.11+ and Node 20+; no Docker required |
| Cost | Free/open-source only; no paid APIs |
| Transparency | Every signal/alert is explainable; limitations shown in UI |
| Data honesty | No "real-time" claims; data date shown on every page |

---

## 7. System Architecture

### 7.1 High-level architecture

```mermaid
flowchart LR
    subgraph EXT[External / Local Sources]
        YF[(Yahoo Finance<br/>via yfinance)]
        CSV[(Local CSV<br/>snapshots)]
    end

    subgraph BE[FastAPI Backend - Python]
        DATA[Module A<br/>Data Ingestion]
        FEAT[Feature Engineering<br/>Indicators]
        MANIP[Module B<br/>Anomaly Detection]
        PRED[Module C<br/>Prediction]
        CAL[Module D<br/>Calibration + Abstention]
        DEC[Module E<br/>Decision Engine]
        RISK[Module F<br/>Risk Mgmt]
        BT[Module G<br/>Backtester]
        API[REST API /api/v1]
    end

    subgraph ML[ml/ - Offline Training]
        TRAIN[Training & Tuning<br/>scripts]
        ART[(Model artifacts<br/>joblib + metadata)]
    end

    DB[(SQLite<br/>quantx.db)]
    FE[React + TS Dashboard<br/>Module H]

    YF --> DATA
    CSV --> DATA
    DATA --> DB
    DB --> FEAT
    FEAT --> MANIP
    FEAT --> PRED
    TRAIN --> ART
    ART --> PRED
    PRED --> CAL
    CAL --> DEC
    MANIP --> DEC
    RISK --> DEC
    DEC --> BT
    RISK --> BT
    MANIP --> DB
    DEC --> DB
    BT --> DB
    DB --> API
    API <-->|JSON over HTTP| FE
```

### 7.2 Layered design

| Layer | Responsibility | Technology |
|---|---|---|
| Presentation | Dashboard, charts, user inputs | React 18/19, TypeScript, Vite, Tailwind, Lightweight Charts, Recharts, TanStack Query |
| API | Routing, validation, error handling, serialization | FastAPI, Pydantic v2 |
| Service | Orchestrates modules per use case (e.g. "analyze asset") | Plain Python service classes |
| Domain | Pure computational modules A–G (no I/O inside computations) | pandas, NumPy, scikit-learn, XGBoost |
| Persistence | Repositories over SQLite | SQLAlchemy 2.x Core/ORM, sqlite3 |
| Offline ML | Training, tuning, calibration, evaluation, artifact export | Python scripts + notebooks (EDA only) |

**Design principle:** the domain modules are pure functions/classes over DataFrames. The same feature, decision and risk code runs in training, inference and backtesting, so there is no training/serving skew.

### 7.3 Communication

| From → To | Mechanism | Notes |
|---|---|---|
| Frontend → Backend | HTTPS/HTTP REST, JSON, `/api/v1/*` | Vite dev proxy in development; CORS restricted to `localhost` origins |
| Backend → Data providers | Python library calls (yfinance), file reads (CSV) | Only via `MarketDataProvider` interface; rate-limited with retry/backoff |
| Backend → ML artifacts | `joblib.load` of versioned artifacts at startup (lazy) | `ModelRegistry` resolves the active version from `model_versions` table |
| Backend ↔ Database | SQLAlchemy sessions; WAL mode | Single-writer SQLite is adequate for single-user local MVP |
| ml/ training → Backend | Shared Python package `backend/app` imported by training scripts | Guarantees identical feature code |
| Long-running jobs (ingest, backtest) | FastAPI `BackgroundTasks` + `jobs` table polling | No Celery/Redis; frontend polls `GET /jobs/{id}` |

### 7.4 Request sequence (asset analysis)

```mermaid
sequenceDiagram
    participant UI as Dashboard
    participant API as FastAPI
    participant SVC as AnalysisService
    participant DB as SQLite
    participant M as Modules (B,C,D,E,F)
    UI->>API: GET /api/v1/signals/AAPL
    API->>SVC: get_signal("AAPL", config)
    SVC->>DB: load OHLCV (<= as_of)
    SVC->>M: features → anomaly score
    SVC->>M: features → raw probs → calibrated probs
    SVC->>M: risk (ATR stop/target/size)
    SVC->>M: decision engine
    M-->>SVC: SignalResult
    SVC->>DB: persist signal + prediction
    SVC-->>API: SignalResponse (Pydantic)
    API-->>UI: 200 JSON
```

### 7.5 Module dependency graph

```mermaid
flowchart TD
    A[A: Data] --> FE[Features/Indicators]
    FE --> B[B: Anomaly]
    FE --> C[C: Prediction]
    C --> D[D: Calibration]
    FE --> F[F: Risk]
    B --> E[E: Decision]
    D --> E
    F --> E
    E --> G[G: Backtesting]
    F --> G
    A --> G
    B & C & D & E & F & G --> API[API] --> H[H: Dashboard]
```

Risk (F) depends only on price data and features (ATR, volatility). It never depends on model output, which satisfies the requirement that risk management be independent of the directional model.

---

## 8. Module Specifications

### Module A: Market Data Ingestion

**Interface**

```text
class MarketDataProvider(Protocol):
    name: str
    def fetch_ohlcv(symbol, start, end, interval="1d") -> DataFrame   # columns: date, open, high, low, close, volume
    def get_asset_info(symbol) -> AssetInfo                           # name, exchange, currency, type, timezone
```

Implementations: `YFinanceProvider` (primary) and `CsvProvider` (offline snapshots, tests, fallback). A new free provider can be added without touching downstream code.

**Pipeline**

```mermaid
flowchart LR
    F[Fetch] --> N[Normalize<br/>columns, dtypes, UTC date]
    N --> D[De-duplicate<br/>asset,date]
    D --> V[Validate<br/>OHLC rules]
    V --> M[Missing values<br/>gap flags]
    M --> Q[Quality report]
    Q --> S[Upsert SQLite<br/>+ snapshot CSV/Parquet hash]
```

**Cleaning rules**

| Issue | Rule |
|---|---|
| Duplicates | Keep last fetched row per (asset, date); count in quality report |
| Missing `close` | Drop row |
| Missing `open/high/low` with valid close | Drop row (do not synthesize), count |
| Zero volume on trading day | Keep, flag (`zero_volume=1`); excluded from volume z-score baselines |
| Calendar gaps | No forward-fill of prices. Gaps > 5 trading days are flagged; features spanning a gap are set to NaN |
| OHLC inconsistency | Reject row if `high < max(open,close)` or `low > min(open,close)` or any price ≤ 0 |
| Extreme returns (abs log-return > 0.5 on equities) | **Keep** (could be genuine or an anomaly) but flag for review. Never silently "clean" away the events Module B is meant to detect |
| Timezone | yfinance daily index is exchange-local; convert to a timezone-naive date, store exchange tz in `assets` |
| Future dates | Reject |

### Module B: Manipulation & Anomaly Detection
See [Section 12](#12-manipulation-detection-methodology).

### Module C: Price Direction Prediction
See [Sections 10–11](#10-feature-engineering).

### Module D: Probability Calibration
See [Section 13](#13-probability-calibration).

### Module E: Trading Decision Engine
See [Section 14](#14-trading-decision-methodology).

### Module F: Risk Management
See [Section 15](#15-risk-management).

### Module G: Backtesting
See [Section 16](#16-backtesting-methodology).

### Module H: Dashboard
See [Section 19](#19-frontend-architecture).

---

## 9. Market Data Strategy

### 9.1 Providers evaluated

| Provider | Cost | Coverage | Pros | Cons / Risks | Decision |
|---|---|---|---|---|---|
| **Yahoo Finance via `yfinance`** | Free, no key | Global equities, ETFs, indices, FX, crypto; daily history for decades | Simple; adjusted prices; multi-ticker download | **Unofficial** scraper of Yahoo endpoints, not affiliated with Yahoo; endpoints can change or rate-limit; Yahoo terms restrict usage to personal/research use | **Primary** |
| Local CSV snapshots | Free | Whatever is exported | Offline, reproducible, testable | Manual refresh | **Required fallback & reproducibility layer** |
| Alpha Vantage (free tier) | Free API key | US equities daily | Official API | Strict free-tier request limits (check current limits) | Optional adapter only if yfinance becomes unavailable |
| Stooq CSV | Free | Equities/indices daily | Simple CSV | Availability/format may change; verify before use | Optional |
| Exchange-native crypto APIs (e.g. Binance public klines) | Free | Crypto OHLCV, also intraday | Granular history | Out of the daily-equity core; geographic restrictions | Not in MVP |

**Mitigation for yfinance fragility:** each successful ingestion writes a dated snapshot (`ml/datasets/snapshots/<date>/<symbol>.csv` + SHA-256 manifest). Training and backtests always run from a snapshot, never from a live download, so experiments stay reproducible even if Yahoo changes.

### 9.2 Proposed default universe (configurable)

| Group | Examples | Purpose |
|---|---|---|
| Benchmark | SPY | Buy-and-hold benchmark, market regime |
| Broad ETFs | QQQ, IWM, DIA | Prediction, diversification |
| Large-cap equities | AAPL, MSFT, AMZN, GOOGL, JPM, XOM, JNJ, NVDA, … (~15) | Prediction training data |
| High-volatility equities | Names with documented extreme episodes, e.g. GME and AMC (Jan 2021) | Anomaly case studies (see 9.3 caveat) |
| Crypto | BTC-USD, ETH-USD, DOGE-USD | Higher anomaly frequency; 7-day trading calendar |

History: 2010-01-01 to present where available (`start`/`end` configurable).

### 9.3 Manipulation / anomaly data: what exists and how it is used

| Source | Type | Accessible? | Use in QUANTX |
|---|---|---|---|
| SEC litigation releases & enforcement actions (sec.gov) | Documented, adjudicated or charged cases | Yes (public text) | **Case-study research only.** Most charged pump-and-dumps involve OTC micro-caps that are often delisted or absent from Yahoo. Where a ticker *is* available, it is used as a labelled case study with a citation |
| Investor.gov / FINRA investor alerts | Descriptions of pump-and-dump mechanics | Yes | Defines detection heuristics |
| Kamps & Kleinberg (2018) | Crypto P&D definition + detection criteria | Paper | Informs rule design (price/volume thresholds, windows) |
| Xu & Livshits (2019) | Crypto P&D anatomy (Telegram-coordinated) | Paper | Informs pump/dump phase modelling |
| La Morgia et al. (2020, 2023) | >1,000 confirmed crypto P&D events from Telegram groups, dataset released by authors (SystemsLab-Sapienza) | Public research dataset (verify repository/licence before use) | **Optional stretch** reference evaluation. Events are on small exchange-listed coins at minute resolution, which do not match daily Yahoo data. Not required for MVP |
| Meme-stock episodes (e.g. GME, Jan 2021) | Extreme, well-documented price-volume events | Yes via yfinance | Example of **genuine market events producing manipulation-like patterns**. Used to show false-positive risk, **never labelled as manipulation** |
| **Synthetic injected events** | Programmatically injected pump → dump patterns | Generated | **Primary quantitative validation** of detection logic. Always labelled `source='synthetic'` |

**Labelling policy (non-negotiable):**
- `label_source ∈ {synthetic, documented_case, unlabeled}`.
- Synthetic events are never shown or reported as real manipulation.
- A real-data alert is always described as an "anomaly / suspicious pattern", never as "manipulation detected".
- No dataset is fabricated. Case-study tickers and dates must cite a public source in `docs/case_studies.md`.

---

## 10. Feature Engineering

### 10.1 Indicator implementation decision

| Option | Status (checked Dec 2026) | Decision |
|---|---|---|
| `pandas-ta` (upstream) | Recent beta releases exist, but the project publicly warned of possible archival around mid-2026 due to maintenance funding | Not a hard dependency |
| `pandas-ta-classic` (community fork) | Actively maintained fork | Acceptable alternative |
| `ta` (bukosabino) | Mature, widely used | **Used as a test oracle** |
| **In-house implementation** (`app/features/indicators.py`) | RSI, MACD, EMA, SMA, Bollinger, ATR are ~150 lines of vectorized pandas | **Chosen**: no fragile dependency, fully auditable, explicit causal windows; unit-tested against `ta`/textbook values |

Formulas follow the original definitions: Wilder (1978) for RSI/ATR with Wilder smoothing, Appel for MACD (12/26/9), Bollinger (2001) for 20-period ±2σ bands.

### 10.2 Feature set (all computed causally, i.e. only data ≤ t)

| Group | Feature | Definition (default params) | Scale-free? |
|---|---|---|---|
| Trend | `sma_ratio_{10,20,50}` | close / SMA(n) − 1 | ✓ |
| Trend | `ema_ratio_{12,26}` | close / EMA(n) − 1 | ✓ |
| Trend | `sma_20_50_cross` | SMA20/SMA50 − 1 | ✓ |
| Momentum | `rsi_14` | Wilder RSI, scaled to [0,1] | ✓ |
| Momentum | `macd_hist_norm` | (MACD − signal) / close | ✓ |
| Momentum | `mom_{5,10,20}` | close_t / close_{t−n} − 1 | ✓ |
| Volatility | `bb_pctb` | (close − lower)/(upper − lower) | ✓ |
| Volatility | `bb_width` | (upper − lower)/middle | ✓ |
| Volatility | `atr_pct_14` | ATR14 / close | ✓ |
| Volatility | `hv_{10,20,60}` | std of log returns × √252 | ✓ |
| Volatility | `vol_ratio_10_60` | hv10 / hv60 (volatility expansion) | ✓ |
| Returns | `logret_1` | ln(C_t / C_{t−1}) | ✓ |
| Returns | `ret_{5,10,20}` | rolling cumulative log return | ✓ |
| Range | `hl_range` | (H − L)/C | ✓ |
| Range | `gap` | O_t / C_{t−1} − 1 | ✓ |
| Volume | `vol_chg_1` | ln(V_t / V_{t−1}) (with ε) | ✓ |
| Volume | `vol_ratio_{20,60}` | V_t / SMA(V, n) | ✓ |
| Volume | `vol_z_20` | (ln V_t − mean) / std over 20 | ✓ |
| Price-volume | `pv_corr_20` | rolling corr(logret, Δln V) | ✓ |
| Price-volume | `obv_slope_20` | slope of normalized OBV | ✓ |
| Market context | `spy_ret_5`, `spy_hv_20` | benchmark features aligned by date | ✓ |
| Calendar | `dow` | day-of-week (one-hot), optional | ✓ |

Raw price levels are **not** used as features. Scale-free features let one pooled model generalize across assets.

### 10.3 Target definition

Forward log return over horizon *h* (default **h = 5 trading days**):

$$ r_{t,h} = \ln\left(\frac{C_{t+h}}{C_t}\right) $$

Neutral threshold τ (two configurable modes):

| Mode | τ | Notes |
|---|---|---|
| `fixed` | constant, e.g. 1.0% | Simple; class balance varies by asset volatility |
| `vol_scaled` (**default**) | τ_t = k · σ_{20,t} · √h, k = 0.5 | Adapts to each asset's volatility; uses only σ known at t |

Label: **UP** if r > τ, **DOWN** if r < −τ, else **SIDEWAYS**.

The label at *t* uses prices up to *t+h*. The last *h* rows of any training window have no label and are dropped. Purging and embargo (Section 11.3) handle the overlap.

---

## 11. ML Model Architecture

### 11.1 Models

| Role | Model | Why chosen |
|---|---|---|
| Naive reference | Class-prior ("climatology") predictor | Any model must beat always predicting base rates on log loss/Brier; this exposes a common silent failure |
| Baseline | Multinomial **Logistic Regression** (`StandardScaler` → `LogisticRegression(multinomial, L2)`) | Interpretable, well-calibrated by construction, robust on noisy financial data |
| Primary | **XGBoost** `XGBClassifier(objective="multi:softprob", num_class=3)` | Captures non-linear interactions, handles mixed-scale features, strong on tabular data (Chen & Guestrin, 2016); native early stopping |

Hyperparameters are searched with **Optuna** (or `RandomizedSearchCV` with a custom time-series splitter if dependencies must be minimal). The search space is kept small to limit overfitting:

| Param | Range |
|---|---|
| `max_depth` | 2–6 |
| `learning_rate` | 0.01–0.1 (log) |
| `n_estimators` | up to 1000 with early stopping (50 rounds) on validation log loss |
| `min_child_weight` | 1–20 |
| `subsample`, `colsample_bytree` | 0.5–1.0 |
| `reg_lambda`, `reg_alpha` | 1e-3–10 (log) |
| LR `C` | 1e-3–10 (log) |

Budget: ≤ 50 trials. The number of trials is recorded so the multiple-testing burden is reported (cf. deflated Sharpe ratio, Bailey & López de Prado, 2014).

### 11.2 Experimentation workflow

```mermaid
flowchart TD
    S1[1. Data collection<br/>snapshot + hash] --> S2[2. EDA<br/>notebook: distributions, gaps, class balance, stationarity]
    S2 --> S3[3. Feature engineering<br/>causal features]
    S3 --> S4[4. Target creation<br/>h, τ]
    S4 --> S5[5. Chronological split<br/>train / val / calib / test + purge + embargo]
    S5 --> S6[6. Baseline LR]
    S5 --> S7[7. XGBoost]
    S7 --> S8[8. Hyperparameter tuning<br/>walk-forward CV on train+val only]
    S6 --> S9
    S8 --> S9[9. Calibration<br/>Platt vs isotonic on calib split]
    S9 --> S10[10. Final test<br/>ONE evaluation on locked test split]
    S10 --> S11[11. Persist<br/>joblib + metadata JSON + DB row]
    S11 --> S12[12. Inference<br/>ModelRegistry → API]
```

### 11.3 Chronological splitting & leakage prevention

Default split (pooled across assets, by **date**, not by row):

| Split | Period (default) | Purpose |
|---|---|---|
| Train | 2010-01-01 → 2018-12-31 | Fit models |
| Validation | 2019-01-01 → 2020-12-31 | Early stopping, hyperparameter selection, model selection |
| Calibration | 2021-01-01 → 2022-06-30 | Fit calibrators only |
| Test (locked) | 2022-07-01 → latest | Single final evaluation; never used for any choice |

Between adjacent splits a **purge + embargo gap of h trading days** (default 5) is removed so no label window crosses a boundary (López de Prado, 2018, ch. 7).

```mermaid
gantt
    dateFormat YYYY-MM-DD
    axisFormat %Y
    section Splits
    Train           :2010-01-01, 2018-12-31
    Embargo         :crit, 2019-01-01, 7d
    Validation      :2019-01-08, 2020-12-31
    Embargo         :crit, 2021-01-01, 7d
    Calibration     :2021-01-08, 2022-06-30
    Embargo         :crit, 2022-07-01, 7d
    Test (locked)   :2022-07-08, 2026-12-01
```

**Leakage checklist (each enforced by a test):**

| Risk | Control |
|---|---|
| Rolling features using future data | Only `rolling(...)`/`ewm(...)` without `center=True`; no `shift(-k)` outside label code; test: features at t unchanged when rows > t are deleted |
| Overlapping labels across split boundaries | Purge + embargo of h days |
| Scaler/imputer fitted on full data | All preprocessing inside `sklearn.Pipeline`, fitted on train only |
| Threshold τ using future volatility | τ uses σ known at t |
| Hyperparameter selection on test | Test split loaded only by `evaluate_final.py`, guarded by a `--confirm-final` flag and logged |
| Calibration on training predictions | Calibrators fitted on a disjoint calibration split |
| Survivorship bias | Documented limitation: Yahoo lacks delisted tickers; universe is fixed *ex ante* and listed in config |
| Backtest using in-sample predictions | Backtester only consumes walk-forward out-of-sample predictions |
| Cross-asset same-date leakage | Splits by date for all assets simultaneously |

### 11.4 Walk-forward predictions for backtesting

For the backtest period, models are retrained on an **expanding window** at a fixed cadence (default: every 12 months, configurable to 6 months). Each retrain repeats tuning-free fitting with the selected hyperparameters, plus calibration on the most recent purged slice of the window. Each prediction is therefore made by a model that saw only past data.

```mermaid
flowchart LR
    W1[Train ≤ 2018 → predict 2019] --> W2[Train ≤ 2019 → predict 2020] --> W3[Train ≤ 2020 → predict 2021] --> W4[... → predict latest year]
```

### 11.5 Reproducibility & versioning (MVP-appropriate)

- `requirements.txt` with pinned versions; `package-lock.json` for the frontend.
- Global seed (`numpy`, `random`, XGBoost `random_state`, Optuna sampler seed).
- Every artifact folder `ml/artifacts/<model_name>/<version>/` contains `model.joblib`, `calibrator.joblib`, `metadata.json` (version, git commit if available, data snapshot SHA-256, feature list, config, train/val/calib/test date ranges, metrics, library versions, created_at).
- Version string: `<model>-<YYYYMMDD>-<shortsha>` (e.g. `xgb-20270310-a1b2c3d`).
- `model_versions` table stores the same metadata and an `is_active` flag. The API serves the active version and returns `model_version` in every prediction response.
- No MLflow (unnecessary for MVP). A simple run log (`ml/artifacts/runs.csv`) records every experiment, including failed ones.

---

## 12. Manipulation Detection Methodology

### 12.1 What OHLCV can and cannot reveal

| Can detect (symptoms) | Cannot detect (requires data we do not have) |
|---|---|
| Abnormal volume vs history | Spoofing / layering (needs order-book events) |
| Rapid run-ups and reversals | Wash trading (needs account/participant IDs) |
| Volatility expansion | Coordinated promotion (needs social/text data, out of scope) |
| Price-volume divergence | Intent, identity, legal culpability |

> **UI notice (always visible):** "Suspicious Activity Scores identify statistically unusual price-volume behaviour using daily OHLCV only. Genuine news (earnings, M&A, index inclusion, macro events, retail enthusiasm) can create identical patterns. An alert is **not** evidence of manipulation. QUANTX does not detect spoofing, layering or wash trading."

### 12.2 Three-layer detector

**Layer 1: Statistical z-scores** (rolling lookback L = 60 bars, excluding the current bar from mean/std so the bar does not dilute its own anomaly):

| Signal | Statistic |
|---|---|
| `z_ret` | z of 1-day log return |
| `z_vol` | z of ln(volume) |
| `z_range` | z of (H−L)/C |
| `z_ret5` | z of 5-day cumulative return (run-up) |

Robust variant: median/MAD z-scores (`0.6745·(x−median)/MAD`) are the default, because volume is heavy-tailed.

**Layer 2: Rolling-window pattern rules** (pump-and-dump heuristics informed by Kamps & Kleinberg, 2018, and Xu & Livshits, 2019, adapted to daily bars):

| Rule | Default condition |
|---|---|
| R1 Sudden price increase | `ret_k` (k = 1..5 days) ≥ max(15%, 3·σ_60·√k) |
| R2 Volume spike | V_t / median(V, 60) ≥ 3 |
| R3 Volatility expansion | hv_10 / hv_60 ≥ 2 |
| R4 Rapid reversal (dump) | after a R1 run-up peak, drawdown from peak ≥ 50% of the run-up within 10 bars |
| R5 Price-volume divergence | volume ratio ≥ 3 with abs return < 0.5σ (heavy trading, no price discovery), or price z ≥ 3 with volume ratio < 1 |
| R6 Abnormal activity persistence | ≥ 3 of the last 5 bars with `z_vol` ≥ 2 |

**Pattern label:** `PUMP_AND_DUMP_PATTERN` requires R1 ∧ R2 followed by R4. Because R4 needs the dump to have *happened*, the full pattern alert is emitted on the bar where the reversal is observed. The `detection_timestamp` is that bar, so no future data is used. Earlier bars may raise `PUMP_PHASE_SUSPECTED` (R1 ∧ R2 ∧ R3).

**Layer 3: Isolation Forest** (Liu, Ting & Zhou, 2008), `sklearn.ensemble.IsolationForest`:

- Input: `[z_ret, z_vol, z_range, z_ret5, vol_ratio_20, vol_ratio_10_60, hl_range, pv_corr_20, gap]`.
- Fitted **pooled across assets** on a trailing window (default 3 years) of data strictly before the scoring period. In the backtest it is refit at each walk-forward step.
- `n_estimators=300`, `max_samples=256`, `contamination="auto"`, seeded.
- The score `-score_samples(x)` is converted to a percentile against the training distribution → `S_if ∈ [0,1]`.

### 12.3 Combined Suspicious Activity Score

$$ \text{SAS}_t = 100 \cdot \text{clip}\Big(w_z S_z + w_r S_r + w_{if} S_{if},\ 0,\ 1\Big) $$

| Component | Mapping to [0,1] | Default weight |
|---|---|---|
| S_z | max of key robust z-scores mapped via `1 − 2·(1 − Φ(z))` for z>0 (two-sided tail prob), max over {z_ret, z_vol, z_range, z_ret5} | 0.35 |
| S_r | weighted fraction of rules fired (R1 0.2, R2 0.2, R3 0.15, R4 0.25, R5 0.1, R6 0.1) | 0.35 |
| S_if | Isolation Forest percentile | 0.30 |

Weights are set *a priori* and then checked by a sensitivity analysis on synthetic data. They are not tuned on any real "manipulation" labels, because no such labels exist.

| Category | SAS range | UI color |
|---|---|---|
| Low suspicion | 0–39 | neutral grey |
| Moderate suspicion | 40–64 | amber |
| High suspicion | 65–84 | orange |
| Critical anomaly | 85–100 | red |

**Alert payload:** `asset, detection_timestamp, score, category, pattern_label, supporting_indicators{z_*, rules_fired[], if_percentile, vol_ratio, run_up_pct, reversal_pct}, explanation, label_source, limitations_note`.

**Explanation template example:**
> "GME on 2021-01-27: score 93 (Critical anomaly). Volume was 7.8× its 60-day median (z = 5.1), the 5-day return was +1,0xx% (z = 6.2) and 10-day volatility was 4.3× its 60-day level. Isolation Forest ranks this bar above the 99.9th percentile. Pattern: PUMP_PHASE_SUSPECTED. This is a statistical anomaly. Widely reported retail-driven activity and short-interest dynamics occurred in this period, and no manipulation is implied."

(Numbers above are illustrative placeholders. Real values are computed from data.)

### 12.4 Validation of the detector

1. **Synthetic injection study (primary).** Take clean segments of real series and inject parameterized pump-and-dump shapes: run-up magnitude 20–300% over 1–5 days, volume multiplier 3–20×, dump retracement 50–100% over 1–10 days, at random dates. Measure precision, recall and F1 at each category threshold, detection delay (bars from pump start to first ≥ Moderate alert) and the false alert rate per asset-year on non-injected data. Ablation: z-only vs rules-only vs IF-only vs combined.
2. **Documented case review (qualitative).** For any cited case available on Yahoo, show whether and when alerts fired.
3. **Known non-manipulation events (false-positive analysis).** Earnings days, index additions and macro shocks such as March 2020, to show that genuine events score high and why human review is needed.

```mermaid
flowchart LR
    F[Features] --> Z[Layer 1<br/>Robust z-scores]
    F --> R[Layer 2<br/>Pattern rules R1–R6]
    F --> I[Layer 3<br/>Isolation Forest]
    Z --> C[Weighted combination]
    R --> C
    I --> C
    C --> S[SAS 0–100 + category]
    S --> A[Alert + explanation<br/>+ limitations]
```

---

## 13. Probability Calibration

### 13.1 Methods

| Method | Mechanism | When appropriate |
|---|---|---|
| **Platt / sigmoid** (Platt, 1999) | Logistic fit on scores; scikit-learn applies one-vs-rest for multiclass and renormalizes | Small calibration sets; distortion is sigmoid-shaped; low variance |
| **Isotonic** (Zadrozny & Elkan, 2002) | Non-parametric monotone fit, one-vs-rest + renormalize | Calibration set large (≳ 1,000 samples per class); can overfit when small |
| None | Raw probabilities | LR is often already well calibrated and is kept as a candidate |

Implementation: `CalibratedClassifierCV(FrozenEstimator(fitted_model), method=...)` fitted on the calibration split. This follows scikit-learn ≥ 1.6, where `cv="prefit"` is deprecated in favour of `FrozenEstimator`. The selection rule is lowest log loss on the calibration split's last 25%, held out from calibrator fitting, with ties broken by ECE.

### 13.2 Metrics

| Metric | Definition | Purpose |
|---|---|---|
| Multiclass **Brier score** (Brier, 1950) | (1/N) Σ_i Σ_k (p_ik − y_ik)² | Overall probabilistic accuracy (lower better) |
| **Log loss** | −(1/N) Σ_i ln p_i,y_i | Penalizes confident errors (lower better) |
| **ECE** (Naeini et al., 2015) | Σ_b (n_b/N) · abs(acc_b − conf_b), 10–15 bins, top-label and per-class | Calibration gap |
| Brier Skill Score | 1 − Brier_model / Brier_climatology | Skill vs base rates |
| **Reliability (calibration) curves** | `sklearn.calibration.calibration_curve` per class | Visual check |
| Classification | Accuracy, balanced accuracy, macro-F1, per-class precision/recall, confusion matrix | Discrimination |
| ROC-AUC (OvR) | per class | Ranking quality |

Reliability conclusion rule: the probabilities are called **"reliable"** only if test ECE ≤ 0.05, test log loss < climatology log loss, and the reliability curves stay inside bootstrap 95% confidence bands. Otherwise the dashboard shows a **"Probabilities not reliable for this model version"** banner and the decision engine forces NO TRADE.

### 13.3 Abstention mechanism

Prediction status ∈ `{OK, ABSTAIN}` with reason codes:

| Reason code | Condition (defaults) |
|---|---|
| `LOW_CONFIDENCE` | max calibrated prob < 0.45 |
| `LOW_MARGIN` | top-1 − top-2 prob < 0.10 |
| `HIGH_ENTROPY` | normalized entropy > 0.95 |
| `INSUFFICIENT_HISTORY` | < 252 valid bars before t |
| `DATA_QUALITY` | gaps / rejected rows in last 60 bars > 5%, or stale data (> 5 trading days old) |
| `FEATURE_OUT_OF_RANGE` | any feature outside the [0.1%, 99.9%] training range (simple distribution-shift guard) |
| `MODEL_UNRELIABLE` | active model version failed the reliability rule |

Evaluation includes a **coverage vs accuracy/log-loss curve** (selective prediction): performance as the confidence threshold rises, which shows whether abstaining improves the quality of the predictions that are made.

---

## 14. Trading Decision Methodology

### 14.1 Inputs

Calibrated probabilities (p_up, p_down, p_side), abstention status, SAS and category, indicators (RSI, MACD hist, SMA trend), ATR, volatility, transaction cost c, slippage s and risk parameters.

### 14.2 Expected return

Class-conditional mean forward returns μ_up, μ_down, μ_side are estimated on the **calibration split** (per asset-volatility bucket, or pooled, then scaled by the current σ_t·√h):

$$ \mathbb{E}[r] = p_{up}\,\mu_{up} + p_{down}\,\mu_{down} + p_{side}\,\mu_{side} $$

$$ \mathbb{E}[r_{net}] = \mathbb{E}[r] - 2(c + s) \quad\text{(round trip, for a long)} $$

Defaults: c = 10 bps per side, s = 5 bps per side (equities); crypto c = 10 bps, s = 10 bps. All configurable.

### 14.3 Decision rules (evaluated in order)

```mermaid
flowchart TD
    START([Bar t closes]) --> Q1{Data OK and model reliable?}
    Q1 -- no --> NT1[NO TRADE<br/>reason: data/model]
    Q1 -- yes --> Q2{SAS ≥ 65?<br/>High/Critical}
    Q2 -- yes --> NT2[NO TRADE<br/>reason: manipulation risk]
    Q2 -- no --> Q3{Prediction abstained?}
    Q3 -- yes --> NT3[NO TRADE<br/>reason: uncertainty]
    Q3 -- no --> Q4{p_up ≥ θ_buy AND<br/>p_up − p_down ≥ δ AND<br/>E r_net ≥ ρ_min AND<br/>R:R ≥ 1.5}
    Q4 -- yes --> Q4b{Trend filter ok?<br/>RSI < 80}
    Q4b -- yes --> BUY[BUY]
    Q4b -- no --> HOLD1[HOLD]
    Q4 -- no --> Q5{p_down ≥ θ_sell AND<br/>p_down − p_up ≥ δ AND<br/>−E r_net ≥ ρ_min}
    Q5 -- yes --> SELL[SELL<br/>exit long / short if allowed]
    Q5 -- no --> HOLD2[HOLD]
```

| Parameter | Default | Meaning |
|---|---|---|
| θ_buy | 0.50 | min calibrated P(UP) |
| θ_sell | 0.50 | min calibrated P(DOWN) |
| δ | 0.15 | min directional margin |
| ρ_min | 0.30% | min expected net return over horizon |
| SAS veto | 65 | NO TRADE at High/Critical suspicion |
| SAS caution | 40–64 | allowed but position size × 0.5 and flagged |
| min R:R | 1.5 | from Module F |
| RSI guard | BUY blocked if RSI > 80; SELL blocked if RSI < 20 | mild technical sanity filter |

Thresholds are selected on the **validation** split only (a small grid, number of combinations logged) and frozen before the test backtest.

**HOLD vs NO TRADE semantics:** HOLD means "the inputs are valid but there is no sufficient edge; keep any existing position as is". NO TRADE means "the system declines to act because the inputs are unreliable or risky; do not open new positions". In the backtest, NO TRADE for a held position triggers no new entries and keeps the protective stop in force.

### 14.4 Output

`decision, probabilities{up,down,sideways}, prediction_status, expected_return_gross, expected_return_net, entry_reference_price (last close; fill assumed next open), stop_loss, take_profit, risk_reward, position_size_pct, manipulation_risk{score, category}, reasons[], explanation, model_version, data_as_of`.

**Example explanation:**
> "HOLD: calibrated P(UP) = 0.46 is below the 0.50 threshold. Expected net return over 5 days is +0.12% after 30 bps round-trip costs, below the 0.30% minimum. Manipulation risk is low (score 18). No trade is forced when the edge is insufficient."

---

## 15. Risk Management

Risk computations depend only on price data and portfolio state, **never on model probabilities**.

| Metric | Formula / rule (defaults) |
|---|---|
| Historical volatility | σ_n = std(log returns, n) × √252, for n ∈ {20, 60} (crypto √365) |
| ATR | Wilder ATR(14) |
| Stop-loss (long) | entry − k_sl · ATR, k_sl = 2.0 |
| Take-profit (long) | entry + k_tp · ATR, k_tp = 3.0 |
| Risk/Reward | (TP − entry) / (entry − SL) → 1.5 by default |
| Position sizing (fixed-fractional risk) | shares = floor((equity × r_trade) / (entry − SL)), r_trade = 1% of equity |
| Max position | ≤ 20% of equity per asset |
| Max gross exposure | ≤ 100% of equity (no leverage) |
| Max concurrent positions | 5 |
| Manipulation-risk scaling | SAS 40–64 → size × 0.5 |
| Portfolio drawdown | DD_t = equity_t / max_{s≤t} equity_s − 1; max DD reported |
| Drawdown circuit breaker (optional, default off) | halt new entries if DD < −20% |
| Portfolio overview | exposure by asset, cash %, open risk (Σ distance-to-stop × shares), portfolio volatility from trailing 60-day returns of holdings (simple covariance), current/max drawdown |

The UI includes the note: *"A high predicted probability does not guarantee profit. Stops can gap through (fills at next open may be worse than the stop price)."*

---

## 16. Backtesting Methodology

### 16.1 Engine design (custom, event-driven over daily bars)

```mermaid
flowchart TD
    L[Load OHLCV + walk-forward predictions + SAS] --> LOOP{For each date t}
    LOOP --> X[1. Execute pending orders at open t ± slippage, pay costs]
    X --> STP[2. Check stops/targets intrabar on t's H/L<br/>gap-aware fills]
    STP --> MTM[3. Mark-to-market at close t]
    MTM --> SIG[4. Generate decision from info ≤ close t]
    SIG --> ORD[5. Queue orders for open t+1]
    ORD --> LOOP
    LOOP -- end --> MET[Metrics, trade log, benchmark]
```

### 16.2 Execution assumptions

| Aspect | Rule |
|---|---|
| Signal timing | Computed after close t from data ≤ t |
| Fill | Open of t+1; buy fill = open × (1 + s), sell fill = open × (1 − s) |
| Costs | c bps of notional per side (configurable; optional fixed fee per trade) |
| Stops/targets | If low ≤ SL during bar: fill at min(open, SL) × (1 − s) (gap-aware). If high ≥ TP: fill at max(open, TP) × (1 − s). If both are touched in the same bar, **assume the stop hit first** (conservative) |
| Time exit | Close position after h bars if neither stop nor target is hit (aligns with prediction horizon) |
| Liquidity | Order notional capped at 1% of the 20-day average dollar volume. Excess is not filled and is logged |
| Shares | Integer shares for equities; fractional for crypto |
| Cash | No leverage, no margin interest; idle cash earns 0% (configurable rf) |
| Shorts | Disabled by default. If enabled: symmetric rules, borrow cost not modelled (documented limitation) |
| Benchmark | Buy-and-hold of the same asset (single-asset runs) and SPY / equal-weight universe (multi-asset runs), same costs on initial entry |

### 16.3 Metrics

| Metric | Definition |
|---|---|
| Total return | E_T / E_0 − 1 |
| CAGR | (E_T/E_0)^(252/N) − 1 |
| Sharpe ratio | √252 · mean(r_d − rf_d) / std(r_d) |
| Sortino ratio | √252 · mean(r_d − rf_d) / downside deviation (Sortino & Price, 1994) |
| Max drawdown | min_t DD_t |
| Win rate | winning trades / closed trades |
| Profit factor | Σ gains / abs(Σ losses) |
| Number of trades | closed round trips |
| Average trade return | mean net return per trade |
| Exposure | % of days invested |
| Turnover & total costs paid | for cost transparency |

**Statistical honesty additions (lightweight):**
- Bootstrap 95% confidence interval for the Sharpe ratio (block bootstrap, 20-day blocks) and the Lo (2002) standard error.
- Report the number of strategy configurations tried, and the **Deflated Sharpe Ratio** (Bailey & López de Prado, 2014) for the final reported configuration.
- **Cost sensitivity table:** results at 0, 10, 25 and 50 bps per side.
- Compare against buy-and-hold and against a **random-signal strategy with the same trade frequency** (100 seeds) to test whether performance beats chance.

---

## 17. Database Schema

SQLite with WAL mode, accessed through SQLAlchemy. Indicators are **computed on demand and cached**, not stored for every bar: they are cheap to compute and storing them risks staleness. An optional `features_cache` table is used only for the walk-forward pipeline.

```mermaid
erDiagram
    ASSETS ||--o{ OHLCV_BARS : has
    ASSETS ||--o{ DATA_QUALITY_REPORTS : has
    ASSETS ||--o{ PREDICTIONS : has
    ASSETS ||--o{ ANOMALY_ALERTS : has
    ASSETS ||--o{ TRADING_SIGNALS : has
    MODEL_VERSIONS ||--o{ PREDICTIONS : produces
    MODEL_VERSIONS ||--o{ MODEL_METRICS : evaluated_by
    PREDICTIONS ||--o| TRADING_SIGNALS : informs
    BACKTEST_RUNS ||--o{ SIMULATED_TRADES : contains
    BACKTEST_RUNS ||--o{ BACKTEST_EQUITY : tracks
    ASSETS ||--o{ SIMULATED_TRADES : traded
```

| Table | Key columns | Notes |
|---|---|---|
| `assets` | `id PK, symbol UNIQUE, name, asset_type (equity/etf/crypto/index), exchange, currency, timezone, is_active, created_at` | |
| `ohlcv_bars` | `asset_id FK, date, open, high, low, close, volume, adj_mode, source, quality_flags INT (bitmask), ingested_at`; **PK(asset_id, date)** | Index on (asset_id, date) |
| `data_quality_reports` | `id, asset_id, run_at, rows_fetched, rows_stored, duplicates, rejected, gaps, first_date, last_date, snapshot_sha256` | |
| `model_versions` | `id PK, version UNIQUE, model_type (logreg/xgb), calibration_method, horizon, threshold_mode, threshold_k, feature_list JSON, config JSON, data_snapshot_sha256, split_ranges JSON, artifact_path, is_active, is_reliable, created_at` | |
| `model_metrics` | `id, model_version_id FK, split (val/calib/test), metric_name, value, details JSON` | Long format: flexible and simple |
| `predictions` | `id, asset_id, model_version_id, as_of_date, horizon, p_up, p_down, p_sideways, raw_probs JSON, status (OK/ABSTAIN), abstain_reasons JSON, created_at`; UNIQUE(asset_id, model_version_id, as_of_date, horizon) | CHECK p in [0,1] |
| `anomaly_alerts` | `id, asset_id, detection_date, score, category, pattern_label, indicators JSON, explanation, label_source (synthetic/documented_case/unlabeled), detector_version, created_at` | |
| `trading_signals` | `id, asset_id, prediction_id FK NULL, as_of_date, decision, expected_return_gross, expected_return_net, entry_ref, stop_loss, take_profit, risk_reward, position_size_pct, sas_score, reasons JSON, explanation, config_hash, created_at` | |
| `backtest_runs` | `id, name, status (queued/running/done/failed), symbols JSON, start_date, end_date, config JSON, model_version, metrics JSON, benchmark_metrics JSON, error, created_at, finished_at` | |
| `backtest_equity` | `run_id FK, date, equity, cash, exposure, drawdown, benchmark_equity`; PK(run_id, date) | |
| `simulated_trades` | `id, run_id FK, asset_id, side, entry_date, entry_price, exit_date, exit_price, quantity, costs, pnl, return_pct, exit_reason (tp/sl/time/signal), signal_id NULL` | |
| `jobs` | `id, type (ingest/scan/backtest/train), status, progress, payload JSON, result_ref, error, created_at, updated_at` | Background task tracking |

Synthetic data lives in separate test fixtures or with `label_source='synthetic'`. It is never mixed silently with real bars: synthetic series use a `SYN_` symbol prefix.

---

## 18. Backend API Design

**Base path:** `/api/v1` · **Format:** JSON · **Docs:** auto-generated OpenAPI at `/docs` · **Auth:** none (local single-user MVP; see Section 23).

### 18.1 Conventions

- Dates are ISO `YYYY-MM-DD`; symbols are matched with `^[A-Z0-9.\-^=]{1,15}$` (upper-cased).
- Each analytics response includes a `meta` block: `{ data_as_of, model_version?, detector_version?, generated_at, disclaimer, data_nature: "historical" | "model_estimate" | "simulated" }`.
- Error envelope:

```json
{ "error": { "code": "ASSET_NOT_FOUND", "message": "Symbol 'XYZ' is not in the asset universe.", "details": {} } }
```

| HTTP | Code(s) | When |
|---|---|---|
| 400 | `INVALID_DATE_RANGE`, `INVALID_PARAMETER` | start ≥ end, horizon out of range, etc. |
| 404 | `ASSET_NOT_FOUND`, `RUN_NOT_FOUND`, `MODEL_NOT_FOUND` | |
| 409 | `JOB_ALREADY_RUNNING` | |
| 422 | (FastAPI/Pydantic validation) | schema violations |
| 424 | `INSUFFICIENT_DATA` | fewer bars than required lookback |
| 502 | `PROVIDER_ERROR` | upstream data provider failure |
| 503 | `MODEL_UNAVAILABLE` | no active model artifact |

### 18.2 Endpoints

| # | Method | Route | Params / Body | Response (summary) |
|---|---|---|---|---|
| 1 | GET | `/health` | – | `{status, db, active_model_version, data_as_of}` |
| 2 | GET | `/assets` | `type?`, `active?` | `AssetOut[]`: `{symbol, name, asset_type, exchange, currency, first_date, last_date, bars}` |
| 3 | POST | `/assets` | `{symbol, asset_type?}` | `AssetOut` (validated via provider) |
| 4 | POST | `/data/ingest` | `{symbols[], start, end, provider="yfinance"}` | `202 {job_id}` |
| 5 | GET | `/data/quality/{symbol}` | – | `DataQualityReport` |
| 6 | GET | `/market/{symbol}/ohlcv` | `start?, end?, limit≤5000` | `{meta, bars:[{date,open,high,low,close,volume}]}` |
| 7 | GET | `/analysis/{symbol}/indicators` | `start?, end?, indicators=rsi,macd,ema,sma,bb,atr` | `{meta, series:{date[], rsi_14[], macd[], macd_signal[], macd_hist[], ema_12[], ema_26[], sma_20[], sma_50[], bb_upper[], bb_mid[], bb_lower[], atr_14[]}}` |
| 8 | GET | `/anomalies/{symbol}` | `start?, end?, min_score=0` | `{meta, scores:[{date, score, category}], alerts: AlertOut[]}` |
| 9 | GET | `/anomalies/scan` | `min_category=moderate, lookback_days=30` | `{meta, alerts: AlertOut[]}` sorted by score |
| 10 | GET | `/predictions/{symbol}` | `horizon? (must match a trained model), as_of?` | `PredictionOut` |
| 11 | GET | `/predictions/{symbol}/history` | `start?, end?` | `PredictionOut[]` (walk-forward OOS) |
| 12 | GET | `/models` | – | `ModelVersionOut[]` |
| 13 | GET | `/models/{version}/evaluation` | `split=test` | `{metrics:{brier, log_loss, ece, accuracy, balanced_accuracy, macro_f1, roc_auc_ovr}, confusion_matrix, calibration_curves:{up:{prob_pred[],prob_true[]},...}, coverage_curve[], comparison:{logreg:{...}, xgb:{...}, climatology:{...}}}` |
| 14 | GET | `/signals/{symbol}` | `as_of?`, optional threshold overrides | `SignalOut` |
| 15 | GET | `/signals` | `decision?` | latest `SignalOut[]` for universe (scanner) |
| 16 | GET | `/risk/{symbol}` | `equity=100000, risk_per_trade=0.01, k_sl=2, k_tp=3` | `{atr, hv_20, hv_60, entry_ref, stop_loss, take_profit, risk_reward, shares, position_value, position_pct, max_drawdown_hist}` |
| 17 | POST | `/risk/portfolio` | `{equity, positions:[{symbol, quantity, entry_price}]}` | `{exposure_by_asset[], gross_exposure, cash_pct, open_risk, portfolio_vol, current_drawdown, limit_breaches[]}` |
| 18 | POST | `/backtests` | `BacktestRequest` | `202 {run_id, job_id}` |
| 19 | GET | `/backtests` | `limit?` | `BacktestSummary[]` |
| 20 | GET | `/backtests/{run_id}` | – | `BacktestResult` |
| 21 | GET | `/backtests/{run_id}/trades` | `page, page_size≤500` | `TradeOut[]` |
| 22 | GET | `/jobs/{job_id}` | – | `{id, type, status, progress, error?, result_ref?}` |
| 23 | GET | `/overview` | – | `{meta, universe_size, data_as_of, signal_counts{BUY,SELL,HOLD,NO_TRADE}, top_alerts[], model_summary, latest_backtest}` |

### 18.3 Key schemas (Pydantic, abridged)

```text
PredictionOut:
  symbol: str; as_of: date; horizon: int (1..20)
  probabilities: {up: float[0,1], down: float[0,1], sideways: float[0,1]}   # validator: abs(sum − 1) ≤ 1e-6
  predicted_class: Literal["UP","DOWN","SIDEWAYS"] | None
  status: Literal["OK","ABSTAIN"]; abstain_reasons: list[str]
  calibration_method: Literal["sigmoid","isotonic","none"]
  model_version: str; is_model_reliable: bool
  meta: Meta(data_nature="model_estimate")

AlertOut:
  symbol; detection_date; score: float[0,100]
  category: Literal["LOW","MODERATE","HIGH","CRITICAL"]
  pattern_label: Literal["NONE","PUMP_PHASE_SUSPECTED","PUMP_AND_DUMP_PATTERN","VOLUME_ANOMALY","PRICE_VOLUME_DIVERGENCE"]
  indicators: {z_ret, z_vol, z_range, z_ret5, vol_ratio, if_percentile, rules_fired: list[str], run_up_pct?, reversal_pct?}
  explanation: str; label_source: Literal["synthetic","documented_case","unlabeled"]
  limitations: str

SignalOut:
  symbol; as_of; decision: Literal["BUY","SELL","HOLD","NO_TRADE"]
  probabilities; prediction_status
  expected_return_gross: float; expected_return_net: float
  entry_reference_price; stop_loss; take_profit; risk_reward
  position_size_pct; manipulation_risk: {score, category}
  reasons: list[str]; explanation: str
  thresholds_used: dict; costs_used: {commission_bps, slippage_bps}
  meta(data_nature="model_estimate")

BacktestRequest:
  symbols: list[str] (1..30); start: date; end: date (start < end, ≥ 1 year)
  initial_capital: float > 0 = 100000
  commission_bps: 0..100 = 10; slippage_bps: 0..100 = 5
  risk_per_trade: 0.001..0.05 = 0.01; max_position_pct: 0.01..1 = 0.2
  k_sl = 2.0; k_tp = 3.0; allow_short = False
  thresholds: {theta_buy, theta_sell, delta, rho_min, sas_veto}
  model_version: str | None (default active)
  benchmark: Literal["buy_and_hold","SPY"] = "buy_and_hold"

BacktestResult:
  run_id; status; config; meta(data_nature="simulated")
  metrics: {total_return, cagr, sharpe, sortino, max_drawdown, win_rate, profit_factor, n_trades, avg_trade_return, exposure, total_costs, sharpe_ci95, deflated_sharpe?}
  benchmark_metrics: {...same keys...}
  equity_curve: [{date, equity, benchmark_equity, drawdown}]
```

### 18.4 Validation & error handling

- Pydantic v2 models with `Field` constraints and `model_validator` for cross-field rules (date order, probability sum).
- Custom exception classes (`AssetNotFound`, `InsufficientData`, `ProviderError`, ...) mapped by FastAPI exception handlers to the error envelope.
- Provider calls wrapped with timeout + 3 retries with exponential backoff; failures produce `502 PROVIDER_ERROR` and never corrupt stored data (transactional upserts).
- Structured logging (JSON lines) with request IDs.

---

## 19. Frontend Architecture

### 19.1 Stack

| Concern | Choice | Reason |
|---|---|---|
| Build | Vite + React + TypeScript (strict) | Fast dev server, typed |
| Styling | Tailwind CSS with a custom dark theme token set | Consistent design system |
| Routing | React Router | 8 pages |
| Data fetching | TanStack Query | Caching, polling for jobs, loading/error states |
| Financial charts | **TradingView Lightweight Charts v5** (Apache-2.0; ESM-only) | Candlesticks, volume histogram, overlays, markers for signals/alerts. Keep the TradingView attribution required by its licence (default attribution logo) |
| Analytical charts | **Recharts** | Probability bars, calibration curves, confusion matrix heat-grid, equity/drawdown, risk/reward |
| Tables | TanStack Table (headless) | Sorting/paging of alerts and trades |
| Types | Generated from OpenAPI (`openapi-typescript`) | Backend/frontend contract stays in sync |

### 19.2 Design system

| Token | Value |
|---|---|
| Background | `#0B0D0E` (near-black), surfaces `#121517`, `#181C1F` (charcoal) |
| Borders | `#23282C` |
| Text | primary `#E6E8EA`, secondary `#9AA3AB` |
| Accent / positive | emerald `#10B981` (hover `#34D399`) |
| Negative | `#EF4444`; warning amber `#F59E0B`; high orange `#F97316` |
| Neutral info | slate `#64748B` |
| Font | Inter (UI), JetBrains Mono (numbers, tabular-nums) |
| Data-nature badges | `HISTORICAL` (slate outline), `MODEL ESTIMATE` (emerald outline + ~ icon), `SIMULATED` (amber outline + flask icon) |

### 19.3 Pages

| # | Page | Route | Main components |
|---|---|---|---|
| 1 | Overview | `/` | KPI cards (universe, data-as-of, signal counts, active model + reliability badge), top anomaly alerts, latest backtest vs benchmark mini-chart, disclaimer |
| 2 | Market Scanner | `/scanner` | Sortable table: symbol, last close, 1d/5d %, P(UP/DOWN/SIDE) mini-bars, decision chip, SAS gauge, filters |
| 3 | Asset Analysis | `/asset/:symbol` | Candlestick + volume (Lightweight Charts), SMA/EMA/BB overlays, RSI & MACD sub-panes, ATR, date-range picker, data-quality panel |
| 4 | Manipulation Detection | `/anomalies` (+ `?symbol=`) | SAS time series with category bands, alert markers on price chart, alert table, evidence panel (z-scores, rules fired, IF percentile), **limitations banner** |
| 5 | AI Predictions | `/predictions/:symbol?` | Probability bar/donut (UP/DOWN/SIDEWAYS), abstention state, model comparison table (LR vs XGB vs climatology), reliability diagrams, confusion matrix, coverage curve, feature importance (XGB gain) |
| 6 | Trading Signals | `/signals/:symbol?` | Decision card (BUY/SELL/HOLD/NO TRADE with icon + text), explanation, reasons list, expected gross/net return, entry/SL/TP ladder, threshold settings drawer |
| 7 | Risk Analysis | `/risk` | Risk/reward visualization (entry-stop-target bar), position size calculator, volatility & ATR charts, historical drawdown chart, portfolio exposure (simulated positions) |
| 8 | Backtesting Results | `/backtests`, `/backtests/:id` | Run form, job progress, equity vs benchmark, drawdown (underwater) chart, metrics table vs buy-and-hold, cost sensitivity, trade history table, trade markers on price chart |

### 19.4 Component structure

```text
src/
  components/   layout/(Sidebar, TopBar, PageHeader) · ui/(Card, Badge, DataNatureBadge, Stat, Gauge, Table, Tooltip, Disclaimer, ErrorState, Skeleton)
  charts/       CandlestickChart · VolumeOverlay · IndicatorPane · SasTimeline · ProbabilityBars · ReliabilityDiagram · ConfusionMatrix · EquityCurve · DrawdownChart · RiskRewardBar
  pages/        Overview · Scanner · AssetAnalysis · Manipulation · Predictions · Signals · Risk · Backtests · BacktestDetail
  hooks/        useOhlcv · useIndicators · useAnomalies · usePrediction · useSignal · useRisk · useBacktest · useJob
  services/     apiClient.ts (fetch wrapper, error envelope → typed errors) · endpoints.ts
  types/        api.d.ts (generated) · domain.ts
  theme/        tokens.ts · tailwind preset
```

---

## 20. Repository Structure

The suggested layout is kept with two refinements: (1) top-level `tests/` is reserved for **end-to-end/integration** tests that span backend + ML; (2) `config/` holds YAML defaults shared by backend and ML.

```text
QUANTX/
├── backend/
│   ├── app/
│   │   ├── main.py               # FastAPI app factory, routers, exception handlers, CORS
│   │   ├── api/                  # Routers (v1): assets, data, market, analysis, anomalies, predictions, models, signals, risk, backtests, jobs, overview
│   │   │   └── schemas/          # Pydantic request/response models
│   │   ├── core/                 # Settings (pydantic-settings), config loading, logging, exceptions, constants, seeding
│   │   ├── data/                 # MarketDataProvider protocol, YFinanceProvider, CsvProvider, cleaning, validation, quality reports, snapshots
│   │   ├── features/             # indicators.py (RSI, MACD, EMA, SMA, BB, ATR), market_features.py, labels.py, feature_pipeline.py
│   │   ├── manipulation/         # zscores.py, rules.py, isolation_forest.py, scoring.py, explain.py, synthetic.py (injection, test/eval only)
│   │   ├── prediction/           # models.py (LR/XGB factories), splits.py (purged chronological + walk-forward), registry.py, inference.py
│   │   │   └── calibration/      # calibrate.py, metrics.py (Brier, log loss, ECE), abstention.py
│   │   ├── decision/             # engine.py, expected_return.py, explain.py, thresholds.py
│   │   ├── risk/                 # volatility.py, stops.py, sizing.py, portfolio.py, drawdown.py
│   │   ├── backtesting/          # engine.py, broker_sim.py (fills/costs/slippage), metrics.py, benchmark.py, stats.py (bootstrap, DSR)
│   │   ├── database/             # models.py (SQLAlchemy), session.py, repositories/, init_db.py
│   │   └── services/             # AnalysisService, ScanService, BacktestService, JobService (orchestration)
│   ├── tests/                    # unit + API tests (pytest), fixtures/ (small CSVs, synthetic series)
│   ├── requirements.txt
│   └── pyproject.toml            # ruff, mypy, pytest config
├── frontend/
│   ├── src/ (components, pages, charts, hooks, services, types, theme)
│   ├── index.html, package.json, vite.config.ts, tailwind.config.ts, tsconfig.json
├── ml/
│   ├── notebooks/                # 01_eda, 02_feature_analysis, 03_model_results, 04_anomaly_casestudies (analysis only; no logic that is not in backend/app)
│   ├── datasets/                 # snapshots/<date>/ (gitignored), manifest.json (hashes), synthetic/ configs
│   ├── training/                 # build_dataset.py, train_baseline.py, train_xgb.py, tune.py, calibrate.py, walk_forward.py
│   ├── evaluation/               # evaluate_final.py (locked test), detector_eval.py (synthetic injection), backtest_report.py
│   └── artifacts/                # <model>/<version>/{model.joblib, calibrator.joblib, metadata.json}, runs.csv (artifacts gitignored except metadata)
├── config/
│   └── default.yaml              # universe, dates, horizon, thresholds, costs, risk params, detector weights
├── docs/                         # architecture.md, api.md, model_card.md, detector_card.md, case_studies.md, user_guide.md, final_report/
├── scripts/                      # init_db.py, ingest.py, train_all.sh, run_backtest.py, export_openapi.py, dev.sh
├── tests/                        # e2e/integration: ingest→train→predict→signal→backtest on fixture data
├── .env.example                  # QUANTX_DB_PATH, QUANTX_CONFIG, QUANTX_LOG_LEVEL, CORS_ORIGINS (no secrets needed)
├── .gitignore
├── README.md
└── plan.md
```

| Directory | Responsibility |
|---|---|
| `backend/app/api` | HTTP layer only: parse/validate, call services, shape responses. No business logic |
| `backend/app/core` | Cross-cutting: config, logging, errors, seeds |
| `backend/app/data` | Module A |
| `backend/app/features` | Indicators, features, labels shared by B, C, F, G |
| `backend/app/manipulation` | Module B |
| `backend/app/prediction` | Modules C and D |
| `backend/app/decision` | Module E |
| `backend/app/risk` | Module F |
| `backend/app/backtesting` | Module G |
| `backend/app/database` | Schema, sessions, repositories |
| `backend/app/services` | Use-case orchestration across modules; the only layer that touches both DB and modules |
| `frontend/` | Module H |
| `ml/` | Offline experimentation, training, evaluation, artifacts. Imports `backend/app` so there is a single source of truth |
| `config/` | All tunable parameters in one file |
| `docs/` | Model card, detector card, API docs, final report |
| `scripts/` | CLI entry points |
| `tests/` | Cross-module end-to-end tests |

### 20.1 Core dependencies (to be pinned at setup; not installed during planning)

| Backend | Frontend |
|---|---|
| python ≥ 3.11, fastapi, uvicorn, pydantic ≥ 2, pydantic-settings, sqlalchemy ≥ 2, pandas, numpy, scipy, scikit-learn ≥ 1.6, xgboost, yfinance, joblib, pyyaml, optuna (optional), pytest, pytest-cov, httpx, hypothesis (property tests), ta (test oracle only), ruff, mypy | react, react-dom, react-router-dom, @tanstack/react-query, @tanstack/react-table, lightweight-charts (v5), recharts, tailwindcss, typescript, vite, openapi-typescript, vitest, @testing-library/react, eslint |

---

## 21. Testing Strategy

### 21.1 Test pyramid

| Level | Tooling | Scope |
|---|---|---|
| Unit | pytest, hypothesis | Pure functions in every module |
| Property-based | hypothesis | Invariants: probabilities, OHLC validity, no-look-ahead, sizing bounds |
| Integration | pytest + temp SQLite | Ingestion → DB, service orchestration |
| API | pytest + FastAPI `TestClient`/httpx | Status codes, schemas, error envelope |
| End-to-end | `tests/e2e` | Fixture data → train small model → predict → signal → backtest |
| Frontend | vitest + Testing Library | Components render, badges, error states |

All tests run **offline** using fixture CSVs. Network calls to Yahoo are mocked; one optional `@pytest.mark.network` smoke test is skipped by default.

### 21.2 Test catalogue

| Area | Key tests |
|---|---|
| Data ingestion | duplicates removed; invalid OHLC rows rejected; missing close dropped; gaps flagged not filled; timezone → date normalization; future dates rejected; provider error → no partial writes; CSV provider ≡ yfinance schema |
| Indicators | RSI, MACD, EMA, SMA, BB, ATR match `ta` library within 1e-6 on fixture; RSI ∈ [0,100]; ATR ≥ 0; BB upper ≥ mid ≥ lower; warm-up rows are NaN |
| Feature engineering | **No look-ahead test:** features for rows ≤ t identical when computed on data truncated at t; no NaN after warm-up; scale-free (multiplying prices by 10 leaves features unchanged except volume-level ones) |
| Labels | label distribution correct on hand-built series; last h rows unlabeled; τ uses only past σ |
| Splits | no date overlap; embargo ≥ h; test split untouched by tuning code (guard flag) |
| Manipulation detection | injected pump → score ≥ 65 and pattern label set; flat synthetic series → score < 40; R4 alert date ≥ reversal date (no future); IF fitted only on prior data; score ∈ [0,100]; category boundaries; explanation contains rules fired |
| Prediction outputs | shape (n,3); each prob ∈ [0,1]; **row sums = 1 ± 1e-6** (hypothesis over random features); deterministic with seed; class order fixed [DOWN, SIDEWAYS, UP] mapped correctly |
| Calibration | calibrated probs sum to 1; isotonic monotonic; Brier/log loss/ECE match hand-computed examples; perfectly calibrated synthetic → ECE≈0; calibrator never sees training rows |
| Abstention | each reason code triggers under its condition; ABSTAIN → decision NO TRADE |
| Decision logic | truth-table tests for each branch; SAS ≥ 65 → NO TRADE regardless of probs; costs reduce net expected return exactly by 2(c+s); no BUY when E[r_net] < ρ_min; monotonicity: raising p_up never turns BUY into SELL |
| Risk | stop < entry < target for long; R:R = k_tp/k_sl; size never exceeds max position / exposure / cash; zero ATR handled; max drawdown on known series |
| Backtesting | fills at next open (signal on t never fills on t); costs deducted; stop-first rule when both hit; gap-through stop fills at open; buy-and-hold matches analytic return; equity = cash + positions each day; metric functions vs known values (Sharpe, Sortino, PF, win rate); random-shuffle of future prices does not change past decisions |
| API | each endpoint 200 on valid input; 404/400/422/424 error envelope; probability validator rejects bad sums; OpenAPI schema generation |
| E2E | full pipeline on fixture finishes < 60 s and produces persisted run with all metrics |

CI (optional, local is enough): `ruff`, `mypy`, `pytest --cov` with the coverage gate from Section 6, and `npm run build && npm test`.

---

## 22. Evaluation Metrics

| Area | Metrics | Baselines / comparisons |
|---|---|---|
| Direction prediction | Log loss, multiclass Brier, BSS, accuracy, balanced accuracy, macro-F1, per-class P/R, ROC-AUC (OvR), confusion matrix | Climatology, LR vs XGBoost on identical splits; bootstrap CIs; per-year and per-asset-group breakdown |
| Calibration | ECE (top-label + per-class), reliability diagrams, Brier decomposition (reliability/resolution), before vs after Platt/isotonic | Raw vs sigmoid vs isotonic |
| Abstention | Coverage vs log-loss/accuracy curve; % abstained by reason | No abstention |
| Anomaly detection | Precision, recall, F1 by category threshold; detection delay; false alerts per asset-year; PR-AUC on synthetic set; ablation of layers | z-only, rules-only, IF-only |
| Decision engine | Signal distribution; hit rate of BUY/SELL over horizon; average realized net return per decision type | Random decisions with same frequency |
| Backtesting | Total return, CAGR, Sharpe (+CI), Sortino, max DD, win rate, profit factor, #trades, avg trade return, exposure, costs paid, DSR | Buy-and-hold (asset & SPY); random-signal; cost sensitivity |
| System | API latency, scan time, test coverage | NFR targets |

Results go into `docs/model_card.md` and `docs/detector_card.md` (intended use, data, metrics, limitations) and into the final report.

---

## 23. Security and Ethical Considerations

| Topic | Measure |
|---|---|
| No market manipulation | QUANTX only *detects* patterns. It contains no functionality to coordinate, promote or simulate manipulative trading for use. Synthetic injection exists only to test the detector and runs offline |
| False accusations | Alerts are worded as "statistical anomaly", never naming manipulation or individuals; limitations banner on every anomaly view; case studies cite public sources only |
| Financial harm | Persistent disclaimer: not investment advice; simulated results only; probabilities are estimates; past performance does not predict future results |
| No real trading | No broker SDKs, no order routing, no API keys for trading |
| Data licensing | yfinance is unofficial and not affiliated with Yahoo; data used for personal/academic research per Yahoo's terms; raw data snapshots not redistributed publicly in the repo (gitignored); document this in README |
| Honest claims | No "real-time" claims; "data as of" date everywhere; negative results reported |
| Secrets | None required; `.env.example` contains no secrets; `.env` gitignored |
| API security (local) | Bind to `127.0.0.1`; CORS restricted to localhost dev origin; input validation on all params; request-size limits; no arbitrary file paths from user input; SQL via SQLAlchemy parameterization |
| Dependency hygiene | Pinned versions; `pip-audit` / `npm audit` run before final submission |
| Bias & robustness | Survivorship bias and universe selection bias documented; regime dependence analysed by year |
| Attribution | Lightweight Charts licence attribution retained; all papers cited |

---

## 24. Week-by-Week Development Plan

**Assumptions:** a team of 3–4 students, ~10–12 h/week each, a 14-week semester. Roles: **ML lead** (C, D), **Quant lead** (B, E, F, G), **Backend lead** (A, API, DB), **Frontend lead** (H). With 3 people, Backend and Frontend leads share. Phases overlap where dependencies allow.

```mermaid
gantt
    title QUANTX MVP — 14-week schedule
    dateFormat  YYYY-MM-DD
    axisFormat  W%W
    section Foundation
    P1 Setup & architecture          :p1, 2027-01-11, 7d
    P2 Data ingestion & preprocessing :p2, after p1, 14d
    P3 Features & EDA                 :p3, 2027-01-25, 14d
    section Modelling
    P4 Baseline LR + XGBoost          :p4, after p3, 14d
    P5 Manipulation detection         :p5, 2027-02-08, 14d
    P6 Calibration & decisions        :p6, after p4, 14d
    P7 Risk & backtesting             :p7, 2027-03-08, 14d
    section Application
    P8 Backend API                    :p8, 2027-02-22, 21d
    P9 Frontend dashboard             :p9, 2027-03-01, 28d
    section Wrap-up
    P10 Integration, eval, docs       :p10, 2027-03-29, 21d
```

| Week | Focus | Phase(s) |
|---|---|---|
| 1 | Repo scaffold, config, tooling, DB schema draft, design tokens | P1 |
| 2 | Providers, cleaning, validation, ingestion CLI, snapshots | P2 |
| 3 | Data quality reports, DB upserts, indicators + tests; EDA begins | P2, P3 |
| 4 | Market features, labels, splits with purge/embargo; EDA notebook | P3 |
| 5 | LR baseline + climatology; XGBoost first fit; detector Layer 1 | P4, P5 |
| 6 | XGBoost tuning; detector Layers 2–3; synthetic injector | P4, P5 |
| 7 | Calibration + metrics + abstention; SAS scoring + detector eval; API skeleton | P6, P5, P8 |
| 8 | Decision engine + explanations; API endpoints (data, market, analysis, anomalies) | P6, P8 |
| 9 | Risk module; backtest engine core; API (predictions, signals, risk); frontend shell | P7, P8, P9 |
| 10 | Walk-forward predictions; backtest metrics + benchmark; API (backtests, jobs); Asset Analysis + Scanner pages | P7, P8, P9 |
| 11 | Manipulation, Predictions, Signals pages | P9 |
| 12 | Risk, Backtests, Overview pages; responsive polish | P9 |
| 13 | E2E integration, locked test evaluation, cost sensitivity, DSR, bug fixing | P10 |
| 14 | Documentation, model/detector cards, final report, demo rehearsal | P10 |

### Phase details

| Phase | Tasks | Deliverables | Dependencies | Acceptance criteria | Duration |
|---|---|---|---|---|---|
| **P1 Setup & architecture** | Create repo layout; `pyproject.toml`, ruff/mypy/pytest; Vite+TS+Tailwind scaffold; `config/default.yaml`; SQLAlchemy models + `init_db`; README; branch/PR conventions | Running empty FastAPI `/health`, empty React app with theme, DB created | – | `pytest` and `npm run build` pass; `/health` returns 200 | 1 week |
| **P2 Data ingestion & preprocessing** | `MarketDataProvider`, yfinance + CSV providers; normalization, dedupe, validation, gap flags; quality report; snapshot + manifest; ingest CLI; tests | ≥ 25 assets × 10+ years in SQLite; snapshot with hashes | P1 | All validation tests pass; re-running ingest is idempotent; quality report per asset | 2 weeks (W2–3) |
| **P3 Features & EDA** | In-house indicators validated vs `ta`; market features; labels (fixed/vol-scaled); purged splits; EDA notebook (returns distribution, volume tails, class balance by τ, autocorrelation) | `features/` package; EDA notebook; chosen h/τ with justification | P2 | Indicator parity tests; no-look-ahead test passes; class balance documented | 2 weeks (W3–4) |
| **P4 Baseline ML & XGBoost** | Climatology, LR pipeline, XGBoost with early stopping; tuning via walk-forward CV on train+val; feature importance; persistence + registry | Two models persisted with metadata; validation comparison table | P3 | Both models evaluated on identical splits; artifacts reload and reproduce metrics exactly; XGB beats climatology on val log loss (if not, documented) | 2 weeks (W5–6) |
| **P5 Manipulation detection** | Robust z-scores; rules R1–R6; Isolation Forest (trailing fit); SAS + categories; explanations; synthetic injector; detector evaluation + ablation; case-study notes | `manipulation/` package; detector card draft; synthetic eval report | P3 | Score ∈ [0,100]; synthetic recall/false-alert results reported; no-future-data test passes; limitations text present | 2 weeks (W5–7, parallel to P4) |
| **P6 Calibration & decisions** | Sigmoid vs isotonic on calib split; Brier/log loss/ECE/reliability; abstention; expected-return estimation; decision engine + explanations; threshold selection on val | Calibrated active model; decision engine with tests | P4, P5 | Probabilities sum to 1; reliability rule evaluated; decision truth-table tests pass; NO TRADE triggered by SAS/abstention | 2 weeks (W7–8) |
| **P7 Risk & backtesting** | Volatility, ATR stops/targets, sizing, exposure, drawdown, portfolio overview; event-driven engine; fills/costs/slippage; walk-forward predictions; metrics, benchmark, random baseline, bootstrap, DSR, cost sensitivity | `risk/` and `backtesting/` packages; first full backtest report | P6 | Next-bar execution test; buy-and-hold analytic test; all metrics computed; run on ≥ 5 years OOS | 2 weeks (W9–10) |
| **P8 Backend API** | Routers + schemas for all 23 endpoints; services; jobs; error handlers; OpenAPI export; API tests | Documented REST API | P2 (start), P5–P7 (complete) | All endpoints tested; error envelope consistent; p95 latency targets met on cached data | 3 weeks (W7–10, incremental) |
| **P9 Frontend dashboard** | Layout/theme; API client + generated types; 8 pages; charts; data-nature badges; loading/error/empty states; responsive | Complete dashboard | P8 endpoints (mock data allowed earlier) | All 8 pages functional against live API; badges present; works at 1280 px and 768 px | 4 weeks (W9–12) |
| **P10 Integration, testing, evaluation, docs** | E2E tests; locked test-set evaluation (once); final backtests; coverage gate; README/user guide; model & detector cards; final report; demo script | Final report, docs, tagged release | All | All acceptance criteria (Section 25) met; demo runs from clean clone in < 15 min setup | 3 weeks (W12–14) |

**Risk register (project management)**

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| yfinance breaks / rate limits | Medium | High | Snapshots + CSV provider; ingest early (W2) |
| Model shows no predictive skill | High | Medium | Report honestly; emphasis on calibration/abstention; NO TRADE dominates, which is a valid outcome |
| Scope creep | Medium | High | Section 4.3 out-of-scope list; changes need team agreement |
| Frontend falls behind | Medium | Medium | Mock JSON from OpenAPI early; prioritize pages 3, 5, 6, 8 |
| Leakage bug inflates results | Medium | High | Automated no-look-ahead tests; suspiciously good results trigger review |
| Team availability (exams) | Medium | Medium | Buffer in P10; weekly check-ins |

---

## 25. Acceptance Criteria

| # | Criterion | Verification |
|---|---|---|
| AC1 | ≥ 25 assets with ≥ 10 years of validated daily OHLCV ingested; snapshot hash recorded | DB query + manifest |
| AC2 | All indicators match the reference implementation within tolerance | Unit tests |
| AC3 | Automated tests prove no look-ahead in features, labels, detector and backtester | Test suite |
| AC4 | LR and XGBoost evaluated on identical purged chronological splits; comparison table includes climatology | `/models/{v}/evaluation`, report |
| AC5 | Calibration (sigmoid & isotonic) evaluated with Brier, log loss, ECE, reliability curves; reliability verdict displayed | Predictions page |
| AC6 | Every returned probability vector has values in [0,1] summing to 1 ± 1e-6 | Property tests + Pydantic validator |
| AC7 | Abstention implemented with reason codes; abstentions lead to NO TRADE | Tests, Signals page |
| AC8 | SAS 0–100 with 4 categories; each alert shows asset, timestamp, score, category, indicators, explanation; limitations banner present | Manipulation page |
| AC9 | Detector evaluated on clearly labelled synthetic injections with precision/recall/false-alert rate and ablation | Detector card |
| AC10 | Decision engine outputs all required fields; accounts for costs and slippage; never trades when SAS ≥ veto or abstained | Tests, Signals page |
| AC11 | Risk module computes stops, targets, R:R, sizing, exposure caps and drawdown independently of the model | Tests, Risk page |
| AC12 | Backtester uses next-bar fills, costs, slippage, sizing; reports all 8 required metrics + buy-and-hold comparison | Backtests page |
| AC13 | Dashboard has 8 working pages with dark theme and HISTORICAL / MODEL ESTIMATE / SIMULATED labelling | Demo |
| AC14 | Reproducibility: re-running training from snapshot + config reproduces metrics | Script run |
| AC15 | ≥ 80% coverage on core modules; all tests green | `pytest --cov` |
| AC16 | Documentation: README, API docs, model card, detector card, final report with limitations | `docs/` |

---

## 26. Final Demonstration Plan

**Duration:** ~15 minutes + Q&A. **Setup:** local machine, pre-ingested snapshot (no live dependency on Yahoo; a live ingest of one ticker is shown only if the network is available).

| Step | Time | Show | Message |
|---|---|---|---|
| 1 | 1 min | Overview page | Problem, scope, disclaimer, "data as of" |
| 2 | 2 min | Asset Analysis (e.g. AAPL): candlesticks, volume, indicators, data-quality panel | Clean, validated historical data |
| 3 | 3 min | Manipulation Detection: GME Jan 2021 timeline + synthetic injected example | Explainable score; genuine events can look identical; limitations |
| 4 | 3 min | AI Predictions: probabilities, LR vs XGB vs climatology, reliability diagram before/after calibration, coverage curve | Probabilities measured for reliability; abstention |
| 5 | 2 min | Trading Signals: one BUY/HOLD example and one NO TRADE (high SAS or abstain) with explanations | System does not force trades; costs matter |
| 6 | 1 min | Risk Analysis: ATR stop/target, sizing | Risk independent of model |
| 7 | 2 min | Backtesting: equity vs buy-and-hold, drawdown, metrics, cost sensitivity, trade log | Realistic execution; honest comparison |
| 8 | 1 min | Test suite run + leakage tests | Scientific validity |

Backup: screenshots and a recorded video in `docs/final_report/` in case of live failure.

---

## 27. References and Research Papers

### Academic

1. Chen, T., & Guestrin, C. (2016). XGBoost: A Scalable Tree Boosting System. *Proc. 22nd ACM SIGKDD*, 785–794. https://doi.org/10.1145/2939672.2939785
2. Liu, F. T., Ting, K. M., & Zhou, Z.-H. (2008). Isolation Forest. *Proc. 8th IEEE ICDM*, 413–422. https://doi.org/10.1109/ICDM.2008.17
3. Platt, J. C. (1999). Probabilistic Outputs for Support Vector Machines and Comparisons to Regularized Likelihood Methods. In *Advances in Large Margin Classifiers*, MIT Press.
4. Zadrozny, B., & Elkan, C. (2002). Transforming Classifier Scores into Accurate Multiclass Probability Estimates. *Proc. 8th ACM SIGKDD*, 694–699.
5. Niculescu-Mizil, A., & Caruana, R. (2005). Predicting Good Probabilities with Supervised Learning. *Proc. 22nd ICML*, 625–632.
6. Guo, C., Pleiss, G., Sun, Y., & Weinberger, K. Q. (2017). On Calibration of Modern Neural Networks. *Proc. 34th ICML*.
7. Naeini, M. P., Cooper, G. F., & Hauskrecht, M. (2015). Obtaining Well Calibrated Probabilities Using Bayesian Binning. *Proc. AAAI*.
8. Brier, G. W. (1950). Verification of Forecasts Expressed in Terms of Probability. *Monthly Weather Review*, 78(1), 1–3.
9. López de Prado, M. (2018). *Advances in Financial Machine Learning*. Wiley. (Purging, embargo, backtest pitfalls)
10. Bailey, D. H., & López de Prado, M. (2014). The Deflated Sharpe Ratio: Correcting for Selection Bias, Backtest Overfitting and Non-Normality. *Journal of Portfolio Management*, 40(5), 94–107.
11. Bailey, D. H., Borwein, J. M., López de Prado, M., & Zhu, Q. J. (2017). The Probability of Backtest Overfitting. *Journal of Computational Finance*, 20(4).
12. Lo, A. W. (2002). The Statistics of Sharpe Ratios. *Financial Analysts Journal*, 58(4), 36–52.
13. Sharpe, W. F. (1994). The Sharpe Ratio. *Journal of Portfolio Management*, 21(1), 49–58.
14. Sortino, F. A., & Price, L. N. (1994). Performance Measurement in a Downside Risk Framework. *Journal of Investing*, 3(3), 59–64.
15. Gu, S., Kelly, B., & Xiu, D. (2020). Empirical Asset Pricing via Machine Learning. *Review of Financial Studies*, 33(5), 2223–2273.
16. Kamps, J., & Kleinberg, B. (2018). To the Moon: Defining and Detecting Cryptocurrency Pump-and-Dumps. *Crime Science*, 7, 18.
17. Xu, J., & Livshits, B. (2019). The Anatomy of a Cryptocurrency Pump-and-Dump Scheme. *Proc. 28th USENIX Security Symposium*.
18. La Morgia, M., Mei, A., Sassi, F., & Stefa, J. (2020). Pump and Dumps in the Bitcoin Era: Real Time Detection of Cryptocurrency Market Manipulations. *Proc. ICCCN 2020*. arXiv:2005.06610
19. La Morgia, M., Mei, A., Sassi, F., & Stefa, J. (2023). The Doge of Wall Street: Analysis and Detection of Pump and Dump Cryptocurrency Manipulations. *ACM Transactions on Internet Technology*, 23(1), Article 11. https://doi.org/10.1145/3561300 (arXiv:2105.00733)
20. Aggarwal, R. K., & Wu, G. (2006). Stock Market Manipulations. *Journal of Business*, 79(4), 1915–1953.
21. Allen, F., & Gale, D. (1992). Stock-Price Manipulation. *Review of Financial Studies*, 5(3), 503–529.
22. Chandola, V., Banerjee, A., & Kumar, V. (2009). Anomaly Detection: A Survey. *ACM Computing Surveys*, 41(3), Article 15.
23. Pedregosa, F., et al. (2011). Scikit-learn: Machine Learning in Python. *JMLR*, 12, 2825–2830.
24. Wilder, J. W. (1978). *New Concepts in Technical Trading Systems*. Trend Research. (RSI, ATR)
25. Bollinger, J. (2001). *Bollinger on Bollinger Bands*. McGraw-Hill.
26. Appel, G. (2005). *Technical Analysis: Power Tools for Active Investors*. FT Prentice Hall. (MACD)

### Official documentation & regulatory sources

- yfinance: https://github.com/ranaroussi/yfinance (unofficial; not affiliated with Yahoo)
- scikit-learn probability calibration: https://scikit-learn.org/stable/modules/calibration.html; `CalibratedClassifierCV` (FrozenEstimator since 1.6): https://scikit-learn.org/stable/modules/generated/sklearn.calibration.CalibratedClassifierCV.html
- scikit-learn IsolationForest: https://scikit-learn.org/stable/modules/generated/sklearn.ensemble.IsolationForest.html
- XGBoost documentation: https://xgboost.readthedocs.io/
- FastAPI: https://fastapi.tiangolo.com/ · Pydantic: https://docs.pydantic.dev/
- TradingView Lightweight Charts: https://tradingview.github.io/lightweight-charts/ · npm: https://www.npmjs.com/package/lightweight-charts · v5 announcement: https://www.tradingview.com/blog/en/tradingview-lightweight-charts-version-5-50837
- Recharts: https://recharts.org/
- `ta` library (test oracle): https://github.com/bukosabino/ta · pandas-ta-classic: https://github.com/TheNeuroDeveloper/pandas-ta-classic · pandas-ta-openbb (archival notice): https://pypi.org/project/pandas-ta-openbb/
- U.S. SEC / Investor.gov, investor alerts on pump-and-dump schemes: https://www.investor.gov/ · SEC litigation releases: https://www.sec.gov/litigation/litreleases
- FINRA investor insights: https://www.finra.org/investors

> Exact URLs and current versions should be re-checked at implementation time. Every case study in `docs/case_studies.md` must cite its primary public source.

---

## Appendix A: Pre-Planning Findings

| Step | Finding |
|---|---|
| Repository inspection | `QuantX/` was **empty** (no files, not a git repo). Nothing overwritten; only `plan.md` (and `report.pdf`) created |
| Library research | pandas-ta upstream has an archival warning tied to mid-2026 funding → in-house indicators + `ta` oracle. scikit-learn ≥ 1.6 deprecates `cv="prefit"` → `FrozenEstimator`. Lightweight Charts v5 is Apache-2.0 and ESM-only (fine with Vite) |
| Data feasibility | yfinance supplies decades of daily OHLCV for equities/ETFs/crypto at no cost but is unofficial → snapshots + CSV fallback. Free intraday history is short → daily bars |
| Manipulation labels | No accessible, labelled, daily-equity pump-and-dump dataset matches Yahoo coverage. Crypto P&D datasets exist (La Morgia et al.) at a different granularity → unsupervised detection + synthetic validation + case studies |
| Architecture feasibility | Single-user local FastAPI + SQLite + offline-trained models is well within laptop capability for ~30 assets × ~4,000 daily bars (~120k rows) |

## Appendix B: Default Configuration (`config/default.yaml` sketch)

```yaml
universe: [SPY, QQQ, IWM, DIA, AAPL, MSFT, AMZN, GOOGL, NVDA, JPM, XOM, JNJ, PG, KO, WMT, BAC, CVX, PFE, INTC, DIS, TSLA, GME, AMC, BTC-USD, ETH-USD, DOGE-USD]
data: {provider: yfinance, start: 2010-01-01, end: null, interval: 1d, auto_adjust: true, max_gap_days: 5}
labels: {horizon: 5, threshold_mode: vol_scaled, k: 0.5, fixed_threshold: 0.01}
splits: {train_end: 2018-12-31, val_end: 2020-12-31, calib_end: 2022-06-30, embargo_days: 5}
models: {seed: 42, xgb_trials: 50, calibration: [sigmoid, isotonic]}
abstention: {min_max_prob: 0.45, min_margin: 0.10, max_entropy: 0.95, min_history: 252}
detector: {lookback: 60, weights: {z: 0.35, rules: 0.35, iforest: 0.30}, iforest_window_years: 3, categories: [40, 65, 85]}
decision: {theta_buy: 0.50, theta_sell: 0.50, delta: 0.15, rho_min: 0.003, sas_veto: 65, sas_caution: 40, min_rr: 1.5}
costs: {commission_bps: 10, slippage_bps: 5}
risk: {k_sl: 2.0, k_tp: 3.0, risk_per_trade: 0.01, max_position_pct: 0.20, max_gross_exposure: 1.0, max_positions: 5}
backtest: {initial_capital: 100000, allow_short: false, retrain_months: 12, adv_participation: 0.01}
```

## Appendix C: Glossary

| Term | Meaning |
|---|---|
| OHLCV | Open, High, Low, Close, Volume |
| SAS | Suspicious Activity Score (0–100) |
| ECE | Expected Calibration Error |
| Climatology | Predicting historical class frequencies; naive probabilistic baseline |
| Purge / embargo | Removing samples near split boundaries whose labels overlap the other split |
| Walk-forward | Repeated train-on-past, predict-next-period evaluation |
| DSR | Deflated Sharpe Ratio: Sharpe adjusted for multiple testing and non-normality |
| ATR | Average True Range (Wilder) |

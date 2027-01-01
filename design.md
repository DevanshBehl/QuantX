# QUANTX — Product & UI Design Specification

> **Document purpose:** This is the source of truth for the coding agent implementing the QUANTX public landing page and authenticated research application. Follow it as a product design and implementation brief, not as inspiration.
>
> **Product:** QUANTX — AI-Powered Market Intelligence & Probabilistic Trading System  
> **Positioning:** Institutional-style quantitative research and market intelligence workstation  
> **Primary experience:** Desktop-first, light with a dark option, precise, analytical, information-dense  
> **Project status:** Research MVP; historical data and simulated trading only

---

## 1. Product understanding

QUANTX is a research-grade platform built around historical daily OHLCV data. It combines:

1. **Market data ingestion** — validated multi-asset OHLCV data and reproducible, versioned snapshots.
2. **Market anomaly detection** — an explainable Suspicious Activity Score (SAS, 0–100), statistical features, rolling rules and Isolation Forest.
3. **Probabilistic price-direction prediction** — calibrated probabilities for UP, DOWN and SIDEWAYS using Logistic Regression and XGBoost.
4. **Probability calibration and abstention** — calibration metrics and explicit refusal to produce a trade decision when confidence, data quality or model reliability is insufficient.
5. **Trading decision engine** — BUY, SELL, HOLD or NO TRADE based on calibrated probabilities, expected net return, costs and risk constraints.
6. **Risk management** — ATR-based stops and targets, position sizing, exposure limits, volatility and drawdown.
7. **Historical backtesting** — next-bar execution, transaction costs, walk-forward out-of-sample predictions and comparison against buy-and-hold.

This is **not** a broker, execution platform, live market terminal or automated real-money trading system. Do not imply otherwise in copy, UI labels, animations, charts or sample data.

### Product principles

- **Evidence before conclusions:** every alert and signal should expose its supporting evidence.
- **Probabilities, not promises:** never present a model estimate as certainty.
- **Abstention is a valid outcome:** NO TRADE must be treated as a first-class decision.
- **Data honesty:** distinguish historical observations, model estimates and simulated results everywhere.
- **Reproducibility:** surface relevant data snapshot and model metadata.
- **Research utility over decoration:** the interface should help users inspect, compare, investigate and validate.

---

## 2. Design direction

### Design identity: Institutional Quant Research Terminal

Build a contemporary quantitative research workstation. The visual language should take cues from institutional research software and professional financial analytics products, while retaining a clean modern application experience.

Do **not** create:
- A generic fintech SaaS template with oversized KPI cards and excessive whitespace.
- A retail trading app with giant BUY/SELL buttons.
- A Bloomberg clone or a visually noisy terminal parody.
- A crypto dashboard full of neon gradients, glowing borders and animated tickers.
- A portfolio app that suggests real holdings or broker connectivity.

The result should feel measured, technical, trustworthy and purpose-built.

### Visual characteristics

- Light by default (white panels on a cool grey page), with a dark theme the user can switch to.
- A navy navigation frame in both themes.
- One accent, cobalt, for links, selection and the primary button.
- Green and red only for up and down, or good and bad. Never as decoration.
- Thin, low-contrast structural borders.
- Compact, consistent spacing.
- Dense but legible data tables.
- Tabular/monospaced numerals for prices, percentages, scores and metrics.
- Minimal motion; animation must never compete with data.
- No decorative gradients, glassmorphism, excessive shadows or glowing effects.

---

## 3. Design tokens

Use these tokens centrally. Do not define unrelated colours or spacing values inside individual pages.

### Colour palette

Values live only in `frontend/src/index.css`.

| Token | Light | Dark | Usage |
|---|---|---|---|
| `bg` | `#EEF1F5` | `#0C121C` | Page |
| `surface` | `#FFFFFF` | `#121A27` | Panels |
| `surface-2` | `#F4F6F9` | `#192333` | Table heads, hover |
| `chrome` | `#0F1C30` | `#0A101A` | Navigation and landing page bands |
| `border` / `border-strong` | `#DDE2EA` / `#B9C2CF` | `#243044` / `#3B4A62` | Separators / control outlines |
| `text` / `text-muted` / `text-faint` | `#101C2E` / `#43516A` / `#5F6D84` | `#E6EBF2` / `#A6B2C4` / `#8492A7` | Text levels |
| `accent` | `#1F4FA3` | `#7BA7F2` | Links, selection, primary button |
| `positive` / `negative` | `#0B7F5B` / `#C5362F` | `#3FB68B` / `#EA6B64` | Up / down, good / bad |
| `warning` / `high` | `#8F5600` / `#B8440C` | `#DBA544` / `#EA8A50` | Text of the anomaly steps |
| `warning-mark` / `high-mark` | `#E3A008` / `#E8631C` | `#D9A032` / `#E5732F` | Their bars and chart marks |
| `info` / `neutral` | `#1F5FBF` / `#7D899B` | `#6BA6F0` / `#8492A7` | Model information / neutral |
| `chart-1` to `chart-8` | see CSS | see CSS | Line colours, a colour-blind-checked set in fixed order |

Use semantic colours consistently. Do not use green as a general decorative colour. Pair colour with labels, icons or text so meaning is not conveyed by colour alone.

### Typography

Use:
- **IBM Plex Sans** for everything, with tabular figures (the `num` class) for numbers.

Typography rules:
- Use tabular numerals for all changing numeric values.
- Keep headings compact and restrained.
- Use clear label/value hierarchy.
- Avoid oversized marketing typography inside the research application.
- Use uppercase sparingly for compact metadata and section eyebrows.

### Spacing and shape

- Base spacing unit: 4px.
- Common spacing: 4, 8, 12, 16, 20, 24, 32px.
- Panel radius: 5px. Inputs and buttons: 4px. Badges: 3px.
- Borders: 1px, low contrast.
- Avoid pill-shaped controls except compact status badges where appropriate.

### Desktop layout

Design primarily for 1440px-wide desktop and support 1280px without breaking.

Suggested shell:
- Left navigation: 224px, collapsible to icon rail.
- Top application bar: 56px.
- Optional contextual right panel: 320px.
- Main workspace: flexible, min-width-safe.
- Content padding: 20–24px.
- Use CSS grid and flexible layouts; avoid hard-coded page widths.

The application must remain usable at 1024px. At smaller widths, prioritize readable tables and chart controls; do not simply shrink the entire desktop interface.

---

## 4. Information architecture

The product has two distinct surfaces:

1. **Public landing page** — explains the product, its methodology, boundaries and research capabilities.
2. **Research application** — the eight analytical workspaces below.

### Application navigation

Use these labels and order:

1. Overview
2. Market Scanner
3. Asset Research
4. Market Surveillance
5. Predictive Research
6. Decision Intelligence
7. Risk & Exposure
8. Backtesting

The labels may be accompanied by concise explanatory subtitles in page headers. Avoid renaming modules inconsistently across navigation, breadcrumbs and page titles.

### Global application shell

**Left sidebar**
- QUANTX wordmark and simple geometric mark.
- Workspace navigation.
- Active item uses a subtle emerald-tinted background and accent indicator.
- Compact collapse control.
- Bottom area: environment label and application version if available.

**Top bar**
- Current workspace title / breadcrumb.
- Global asset search or asset selector where useful.
- Data-as-of date or snapshot indicator.
- Research environment status.
- User/settings controls only if actually implemented.
- Do not show fake live market status.

**Main area**
- Page title and concise description.
- Page-level filters and controls.
- Analytical content in aligned panels.
- Clear loading, empty, stale-data and error states.

**Contextual detail panel**
- Use only when it improves investigation, such as selected asset details, anomaly evidence or signal rationale.
- Do not permanently reserve a blank right column on pages that do not need it.

**Persistent footer/status area**
- `HISTORICAL DATA · SIMULATED RESEARCH` or equivalent.
- Show data timestamp where available.
- Keep the disclaimer accessible without dominating the interface.

---

## 5. Public landing page specification

### Goal

The landing page should introduce QUANTX as a serious quantitative research platform, communicate what it does and how it approaches market analysis, demonstrate methodological integrity, and guide visitors into the research workspace.

It should feel like the website of a specialist research product—not a student project portfolio, not a crypto exchange and not a generic AI startup landing page.

### Audience

- Quantitative finance and market research learners.
- Developers and technically sophisticated market participants.
- Researchers interested in anomaly detection, probabilistic forecasting, model calibration and strategy evaluation.

Do not imply institutional adoption, regulatory approval, audited performance, live execution, real-time data or production trading capabilities unless those become verifiably true.

### Landing page visual direction

- Use the same design system as the application, with navy bands for the opening and closing sections.
- Use a restrained editorial layout with strong typography.
- Introduce generous spacing compared with the dense research application.
- Use a real product-interface preview or a carefully constructed static mockup based on actual supported modules.
- Avoid stock photos of traders, skyscrapers, bulls/bears, coins, rockets or AI brains.
- Avoid fabricated performance charts and unsupported performance claims.
- No background texture, gradients, glow or floating effects.
- Motion should be subtle and respect `prefers-reduced-motion`.

### Landing page structure

#### 5.1 Navigation

Left:
- QUANTX mark and wordmark.

Right:
- Platform
- Methodology
- Research
- Documentation (only if an actual docs route exists)
- **Open Research Terminal** primary CTA

Navigation should be compact and sticky if useful. On mobile, use an accessible menu.

#### 5.2 Hero

Eyebrow:
`QUANTITATIVE RESEARCH & MARKET INTELLIGENCE`

Headline:
**See the signals. Understand the probabilities. Test the strategy.**

Supporting copy:
`QUANTX brings market anomaly detection, calibrated price-direction probabilities, explainable trading decisions and rigorous historical backtesting into one research environment.`

Primary CTA:
`Explore the Research Platform`

Secondary CTA:
`Explore the Methodology`

Trust/clarity line directly below:
`Historical daily market data · Model estimates clearly identified · Simulated trading only`

Hero visual:
- Show a high-quality, realistic product-interface composition.
- Include a compact market scanner, probability distribution and anomaly evidence preview.
- Use only clearly labelled illustrative data if backend data is not connected.
- Mark all mock data as `ILLUSTRATIVE`.
- Do not invent returns, win rates, Sharpe ratios or model accuracy.
- Do not make the preview look like a live exchange feed.

#### 5.3 Capability overview

Section eyebrow: `RESEARCH WORKFLOW`

Headline:
**One connected workflow. Multiple layers of market analysis.**

Show four capability groups:

1. **Detect unusual activity**  
   Identify statistically abnormal price-volume behaviour using robust rolling statistics, rule-based patterns and Isolation Forest. Explain the evidence behind each alert.

2. **Estimate market direction**  
   Compare Logistic Regression and XGBoost to estimate UP, DOWN and SIDEWAYS probabilities over a defined prediction horizon.

3. **Evaluate probability quality**  
   Inspect calibration, Brier score, log loss, ECE and reliability curves. Abstain when reliability or data quality is insufficient.

4. **Evaluate decisions under risk**  
   Translate estimates into cost-aware simulated decisions and evaluate them with a leakage-conscious, next-bar backtesting process.

Use restrained line icons. No giant gradient icon cards.

#### 5.4 Product workspace preview

Headline:
**From market-wide screening to asset-level investigation.**

Show a wide application screenshot/mockup with annotations for:
- Market Scanner
- Asset Research
- Market Surveillance
- Predictive Research
- Decision Intelligence
- Risk & Exposure
- Backtesting

Use an actual implementation screenshot when available. Until then, build the preview from reusable UI components and clearly mark sample values as illustrative.

#### 5.5 Methodology / how it works

Headline:
**A transparent analytical pipeline.**

Show a clean left-to-right or vertically stacked workflow:

`Historical OHLCV → Data validation & snapshots → Feature engineering → Anomaly detection + prediction → Probability calibration → Decision & risk controls → Historical backtesting`

Explain:
- Features use only information available at the relevant historical time.
- Chronological train/validation/calibration/test separation.
- Purge/embargo gap between adjacent splits.
- Walk-forward out-of-sample predictions for backtesting.
- Next-bar execution and transaction costs.
- Model and data snapshot metadata for reproducibility.

Do not oversimplify this into “AI predicts the market.” Emphasize that the platform evaluates uncertainty and tests whether estimates have historical economic value.

#### 5.6 Research integrity section

This section is essential and should be visually prominent.

Headline:
**Designed to measure uncertainty—not hide it.**

Four principles:
- **Calibrated probabilities:** evaluate whether predicted probabilities correspond to observed frequencies.
- **Explicit abstention:** the system can return NO TRADE when signals are weak, model reliability fails or data quality is insufficient.
- **Leakage-conscious evaluation:** chronological splits, purging/embargo and next-bar execution reduce common backtesting errors.
- **Evidence-led anomaly alerts:** an OHLCV anomaly is not proof of manipulation.

Include a visible limitation statement:
`QUANTX uses historical OHLCV data. Price-volume patterns can arise from legitimate events and cannot establish intent. The platform does not detect order-book or participant-level behaviours such as spoofing, layering or wash trading.`

#### 5.7 Research modules

Present the eight workspaces in a compact grid or editorial list:
- Overview
- Market Scanner
- Asset Research
- Market Surveillance
- Predictive Research
- Decision Intelligence
- Risk & Exposure
- Backtesting

Each item should describe its analytical purpose, not promise outcomes.

#### 5.8 Closing CTA

Headline:
**Research the signal. Validate the decision.**

Copy:
`Explore a connected environment for market surveillance, probabilistic research and historical strategy evaluation.`

CTA:
`Open QUANTX`

Supporting note:
`Research environment · Historical data · No real-money execution`

#### 5.9 Footer

Include:
- QUANTX name and concise product description.
- Platform links.
- Methodology link.
- Documentation link only if available.
- Disclaimer.
- Current project/version metadata only if real.

Disclaimer text:
`QUANTX is an educational and research platform. It uses historical market data and simulated trading results. It does not provide investment advice, execute real-money trades or guarantee future performance.`

### Landing page interaction requirements

- Navigation links scroll to real sections or route to real pages.
- Primary CTA opens the research application route.
- Secondary CTA scrolls to methodology.
- Mobile navigation is keyboard accessible.
- Use focus-visible states.
- Buttons and links must work; do not render decorative controls that imply functionality.
- Do not add fake sign-in, account creation, broker connection or subscription flows.

---

## 6. Research application page specifications

### 6.1 Overview

Purpose: provide a concise operational and analytical summary of the research environment.

Content:
- Assets covered.
- Data snapshot / as-of date.
- Data quality summary.
- Active BUY / SELL / HOLD / NO TRADE counts, if backed by actual signals.
- Anomaly alert counts by category.
- Active model version and reliability state.
- Latest completed backtest summary.
- Recent alerts and signals.

Layout:
- Compact metric strip at top.
- Main market overview chart or market breadth visualization.
- Alert and signal tables below.
- Model/data health panel.
- Every number must carry its data nature and relevant timestamp.

Do not create fabricated “portfolio value”, “profit today” or live market widgets.

### 6.2 Market Scanner

Purpose: compare the supported asset universe and identify assets worth investigating.

Table fields, where available:
- Symbol / asset name.
- Latest historical close and date.
- Daily / selected-period return.
- P(UP), P(DOWN), P(SIDEWAYS).
- SAS and category.
- Decision.
- Data quality / model reliability state.

Requirements:
- Sortable columns.
- Search and filters.
- Clear active filter chips and reset action.
- Sticky table header where useful.
- Tabular numerals and aligned numeric columns.
- Row selection opens Asset Research or a detail drawer.
- Probability bars must retain readable numeric labels.
- Handle missing estimates explicitly; never substitute zero.

### 6.3 Asset Research

Purpose: inspect one asset's historical price action and technical context.

Content:
- Asset selector and date range.
- Daily candlestick chart and volume.
- SMA/EMA and Bollinger Band overlays.
- RSI and MACD subpanels.
- Return/volatility context.
- Data quality and history coverage.
- Relevant anomaly markers and model estimates where available.

Requirements:
- Crosshair and synchronized time axis where supported.
- Clear legend and indicator controls.
- Chart must resize with its container.
- Show data gaps honestly; do not forward-fill missing prices.
- Label the displayed timeframe and last available bar date.
- Do not imply intraday or real-time data.

### 6.4 Market Surveillance

Purpose: investigate OHLCV-based statistical anomalies.

Content:
- SAS score and category.
- SAS history/timeline.
- Alert list with asset, detection date and category.
- Evidence panel showing statistical features and triggered rules.
- Layer contribution: robust statistical score, rolling-rule score and Isolation Forest contribution, if returned by backend.
- Plain-language explanation.
- Synthetic vs non-synthetic label source where available.

Category thresholds:
- LOW: 0–39
- MODERATE: 40–64
- HIGH: 65–84
- CRITICAL: 85–100

Critical limitation copy:
`An anomaly is not proof of manipulation. Legitimate news, earnings, index changes and retail activity can produce similar OHLCV patterns.`

Do not label an alert as confirmed manipulation. Use “anomaly”, “suspicious activity pattern” or the exact backend category.

### 6.5 Predictive Research

Purpose: inspect model estimates and evaluate whether their probabilities are trustworthy.

Content:
- Prediction horizon.
- UP / DOWN / SIDEWAYS probability distribution.
- Model identity and version.
- Logistic Regression, XGBoost and climatology comparison where metrics exist.
- Calibration method: uncalibrated, sigmoid/Platt or isotonic.
- Reliability state.
- Brier score, log loss and ECE.
- Reliability diagrams.
- Confusion matrix and classification metrics.
- Coverage-versus-performance / abstention analysis.

Requirements:
- Probability vector should be visible and sum to 100% (subject to display rounding).
- Clearly distinguish probability from confidence and historical accuracy.
- Display the evaluation split/date range for metrics.
- Do not call a model reliable merely because one metric looks good.
- Show the platform's actual reliability rule and reasons for failure.

### 6.6 Decision Intelligence

Purpose: explain the decision engine's output.

Decision states:
- BUY
- SELL
- HOLD
- NO TRADE

Content:
- Decision and timestamp.
- Asset and prediction horizon.
- Calibrated probabilities.
- Expected gross return.
- Expected net return after costs.
- Entry reference.
- Stop and target.
- Risk/reward.
- Position size / risk budget where available.
- SAS and manipulation-risk context.
- Model/data reliability.
- Ordered decision rationale and abstention reasons.

NO TRADE must be a first-class state, not an error or empty result. Explain why the engine abstained.

Do not show broker order tickets, execution buttons or claims of live execution.

### 6.7 Risk & Exposure

Purpose: inspect model-independent risk constraints and simulated portfolio exposure.

Content:
- Historical volatility.
- ATR.
- Stop and target levels.
- Position-size calculator.
- Per-asset exposure.
- Gross exposure.
- Number of open simulated positions.
- Drawdown history.
- Circuit-breaker status if implemented.

Use neutral, precise visualizations. Clearly state assumptions, units, annualization convention and whether crypto uses a different annualization factor.

Do not imply that a simulated portfolio is a real brokerage account.

### 6.8 Backtesting

Purpose: evaluate the strategy using out-of-sample predictions and realistic execution assumptions.

Content:
- Strategy equity curve vs buy-and-hold benchmark.
- Underwater / drawdown chart.
- Total return and CAGR where calculated.
- Sharpe and Sortino ratios.
- Maximum drawdown.
- Win rate.
- Profit factor.
- Trade count and average trade return.
- Exposure and costs paid.
- Trade log.
- Cost sensitivity.
- Random-signal baseline where available.
- Bootstrap confidence intervals and Deflated Sharpe Ratio where implemented.

Requirements:
- Display test period, asset universe, model version and data snapshot.
- Show execution assumptions and transaction costs.
- State that orders fill at the next bar's open.
- Show whether a run is complete, running or failed.
- Separate in-sample, validation and out-of-sample results.
- Do not cherry-pick a profitable period or hide negative results.
- A neutral or negative backtest is a valid research outcome.

---

## 7. Data semantics and status system

These labels must be globally consistent.

### Data nature

- `HISTORICAL` — observed historical market data.
- `MODEL ESTIMATE` — model-generated prediction or estimate.
- `SIMULATED` — result from simulated decisions or backtesting.

Use compact badges, but also provide accessible text. Never rely on badge colour alone.

### Operational states

Use consistent states:
- `RELIABLE`
- `UNRELIABLE`
- `STALE DATA`
- `INSUFFICIENT HISTORY`
- `RUNNING`
- `COMPLETED`
- `FAILED`
- `NO TRADE`

Every state should have:
- A text label.
- A restrained semantic colour.
- An icon where useful.
- A tooltip or detail explaining the state when the reason is not obvious.

### Timestamp and provenance

Where applicable, display:
- Data as-of date.
- Asset and timeframe.
- Data provider / snapshot identifier.
- Model name and version.
- Prediction horizon.
- Evaluation period.
- Whether the output is historical, estimated or simulated.

Do not invent metadata when the API does not provide it. Omit unavailable fields or show “Not available”.

---

## 8. Charts and data visualization

### Chart style

- Background matches panel surface.
- Minimal grid lines.
- Muted axis labels.
- Clear legends.
- Consistent positive/negative colours.
- Tooltips with exact values and dates.
- No 3D charts, decorative gauges or unnecessary chartjunk.
- Use appropriate chart types; do not force every metric into a line chart.

### Chart library responsibilities

- **Lightweight Charts:** candlesticks, volume and time-series market charts.
- **Recharts:** probability distributions, calibration/reliability plots, equity curves, drawdowns and statistical summaries where suitable.

### Chart requirements

- Every chart has a title and a short description or context.
- Axes include units.
- Dates and timeframes are explicit.
- Missing values and gaps are not silently interpolated.
- Tooltips identify whether values are historical, estimated or simulated.
- Responsive resize behaviour is required.
- Provide a useful empty state when no data exists.

---

## 9. Component system

Build reusable components before duplicating page-specific UI.

Suggested component inventory:

### Shell
- `AppShell`
- `Sidebar`
- `Topbar`
- `PageHeader`
- `Breadcrumbs`
- `StatusFooter`
- `ContextDrawer`

### Data and status
- `DataNatureBadge`
- `ReliabilityBadge`
- `StatusBadge`
- `AsOfLabel`
- `MetricValue`
- `MetricDelta`
- `EmptyState`
- `ErrorState`
- `LoadingSkeleton`

### Financial data
- `AssetSearch`
- `AssetTable`
- `ProbabilityBar`
- `DecisionBadge`
- `SASBadge`
- `SASScore`
- `PriceChart`
- `VolumeChart`
- `IndicatorPanel`
- `EquityCurve`
- `DrawdownChart`
- `ReliabilityDiagram`
- `ConfusionMatrix`

### Investigation
- `AlertList`
- `EvidencePanel`
- `RuleTriggerList`
- `ModelMetadata`
- `DecisionRationale`
- `TradeDetail`
- `BacktestRunSummary`

Use shadcn/ui as a base where useful, but customize its tokens and density to match this specification. Do not leave the default shadcn appearance untouched.

---

## 10. Interaction and motion

- Use subtle hover and focus states.
- Use short transitions, generally 120–180ms.
- Avoid animated counters for financial metrics.
- Avoid flashing prices, pulsing every KPI or continuously moving chart elements.
- Animate only meaningful state changes, panel transitions and chart updates.
- Respect `prefers-reduced-motion`.
- Ensure all interactive elements are keyboard accessible.
- Show visible focus indicators.
- Tables should support keyboard navigation where practical.
- Tooltips must not be the only place essential information exists.

---

## 11. Responsive behaviour

The primary target is desktop research use.

- **1440px and above:** full sidebar and optional contextual panel.
- **1280px:** full sidebar; contextual panel may collapse.
- **1024px:** compact sidebar; panels stack intelligently.
- **Below 768px:** simplified navigation and vertically stacked content. Dense tables should use deliberate horizontal scrolling or a compact alternative, not unreadably small text.

Do not prioritize a mobile trading experience; mobile support is for inspection and basic navigation, not a replacement for the desktop research workstation.

---

## 12. Accessibility and quality

Target WCAG 2.1 AA for core interface contrast and interactions.

Checklist:
- Text contrast is sufficient.
- Status is not communicated by colour alone.
- Inputs have labels.
- Buttons and links have meaningful names.
- Focus states are visible.
- Charts have textual summaries or accessible accompanying data.
- Tables use semantic headers.
- Reduced motion is respected.
- Errors explain what happened and what the user can do next.

---

## 13. Technical implementation guidance for the coding agent

### First inspect the existing repository

Before changing code:
1. Inspect the current project structure, package manager and installed dependencies.
2. Identify existing routes, components, API client and design tokens.
3. Preserve working backend/API contracts.
4. Reuse existing components where appropriate.
5. Do not invent API endpoints or response fields.
6. If a required data field is unavailable, build a clearly labelled placeholder state rather than fabricating a value.

### Suggested frontend structure

Adapt to the existing repository rather than forcing a rewrite:

```text
src/
  app/
    App.tsx
    router.tsx
    providers.tsx
  components/
    shell/
    common/
    data/
    charts/
    investigation/
  features/
    overview/
    market-scanner/
    asset-research/
    market-surveillance/
    predictive-research/
    decision-intelligence/
    risk-exposure/
    backtesting/
  pages/
    landing/
  lib/
    api/
    formatters/
    constants/
  styles/
    tokens.css
    globals.css
```

### Routing

Suggested routes:
- `/` — public landing page.
- `/app` — overview.
- `/app/scanner`
- `/app/assets/:symbol`
- `/app/surveillance`
- `/app/predictions`
- `/app/decisions`
- `/app/risk`
- `/app/backtesting`

Use the routing library already installed. Do not add a second router.

### State and API

- Use TanStack Query for server state if it is already part of the stack or can be added cleanly.
- Keep API calls in a dedicated API layer.
- Use typed request and response contracts.
- Do not put fetch logic directly into large page components.
- Poll background jobs only where the API supports job status.
- Handle loading, empty, stale and error states explicitly.
- Do not silently replace failed API data with hardcoded demo data.

### Formatting

Centralize formatting utilities for:
- Prices.
- Percentages.
- Returns.
- Probabilities.
- Dates and timestamps.
- Ratios and risk metrics.
- Missing/unavailable values.

Avoid inconsistent decimal precision across pages.

### Data integrity in the UI

- Do not infer real-time status from a recent timestamp.
- Do not call an anomaly “manipulation”.
- Do not call probability “accuracy”.
- Do not display simulated performance as actual investment performance.
- Do not fabricate data to make charts look populated.
- Do not silently convert missing data to zero.
- Do not imply a BUY/SELL signal is an executable order.

---

## 14. Implementation order

Implement in this order to establish a coherent product before polishing every page:

### Phase 1 — Foundations
- Global tokens and typography.
- App shell, sidebar and top bar.
- Shared buttons, badges, panels, tables and metric components.
- Route structure.
- Loading, empty and error states.

### Phase 2 — Public landing page
- Navigation and hero.
- Product preview.
- Capabilities.
- Methodology pipeline.
- Research integrity / limitations.
- Module overview and closing CTA.
- Responsive and accessibility pass.

### Phase 3 — Core research workspaces
- Overview.
- Market Scanner.
- Asset Research.
- Market Surveillance.

### Phase 4 — Model and decision workspaces
- Predictive Research.
- Decision Intelligence.
- Risk & Exposure.
- Backtesting.

### Phase 5 — Quality and integration
- API integration and contract validation.
- Responsive behaviour.
- Accessibility.
- Chart/table performance.
- Empty/error/stale states.
- Visual consistency review.

---

## 15. Definition of done

The implementation is not complete merely because the pages render.

### Visual quality
- [ ] All pages use the same token system.
- [ ] Typography and numeric formatting are consistent.
- [ ] Layout density is appropriate for professional research use.
- [ ] Tables, charts and panels align consistently.
- [ ] No generic template styling, excessive gradients or decorative effects remain.

### Product truthfulness
- [ ] Historical, model-estimated and simulated values are distinguishable.
- [ ] Data-as-of dates are visible where relevant.
- [ ] No fake live data or fabricated performance claims.
- [ ] Anomaly alerts are not presented as proof of manipulation.
- [ ] NO TRADE and unreliable model states are clearly represented.
- [ ] Simulated trading is never confused with real execution.

### Functionality
- [ ] Navigation and CTAs work.
- [ ] Filters and sorting work where displayed.
- [ ] Asset selection leads to the correct asset context.
- [ ] Charts handle resizing and missing data.
- [ ] API loading, empty, stale and error states work.
- [ ] No decorative controls imply functionality that does not exist.

### Accessibility and responsiveness
- [ ] Keyboard navigation and focus states work.
- [ ] Semantic labels and table headers are present.
- [ ] Status is not conveyed by colour alone.
- [ ] Reduced-motion preferences are respected.
- [ ] Desktop layouts work at 1280px and 1440px.
- [ ] Smaller screens remain usable.

---

## 16. Final instruction to the coding agent

Build QUANTX as a coherent, professional quantitative research product—not as a project-demo dashboard.

The landing page must establish credibility through clear product positioning, a truthful explanation of the methodology and visible research limitations. The application must prioritize analytical workflows, data provenance, model transparency and disciplined visualization.

Use the design tokens and information architecture in this document consistently. Inspect the existing codebase before implementation, preserve working functionality and backend contracts, and never invent data or capabilities to make the UI look complete.

When a design decision is ambiguous, choose the option that improves analytical clarity, evidence traceability, accessibility and user trust. Prefer a restrained, precise interface over visual novelty.

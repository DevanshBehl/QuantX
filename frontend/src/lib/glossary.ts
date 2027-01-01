/**
 * Plain-language meanings of the backend's codes. Mirrors app/decision/engine.py (REASONS),
 * app/prediction/calibration/abstention.py and app/manipulation/rules.py: keep them in step.
 */

export const DECISION_REASONS: Record<string, string> = {
  DATA_QUALITY: 'The latest bar failed a data-quality check.',
  MODEL_UNRELIABLE: 'The model has not passed the reliability rule, so its probabilities are not acted on.',
  MANIPULATION_RISK: 'Manipulation risk is high (SAS at or above the veto level).',
  UNCERTAIN_PREDICTION: 'The model abstained from predicting.',
  BUY_EDGE: 'Every BUY condition holds.',
  SELL_EDGE: 'Every SELL condition holds.',
  MANIPULATION_CAUTION: 'Moderate manipulation risk: position size halved.',
  PROBABILITY_BELOW_THRESHOLD: 'The leading probability is below its threshold.',
  MARGIN_TOO_SMALL: 'The gap between P(UP) and P(DOWN) is too small.',
  EXPECTED_RETURN_TOO_LOW: 'The expected net return is below the minimum.',
  RISK_REWARD_TOO_LOW: 'Risk/reward is below the minimum.',
  RSI_OVERBOUGHT: 'RSI above 80 blocks a BUY.',
  RSI_OVERSOLD: 'RSI below 20 blocks a SELL.',
  NO_VOLATILITY: 'No ATR or volatility estimate for the day.',
}

export const ABSTAIN_REASONS: Record<string, string> = {
  LOW_CONFIDENCE: 'The highest probability is below 0.45.',
  LOW_MARGIN: 'The two most likely classes are less than 0.10 apart.',
  HIGH_ENTROPY: 'The probabilities are spread almost evenly (normalized entropy above 0.95).',
  INSUFFICIENT_HISTORY: 'Fewer than 252 bars of history before this day.',
  DATA_QUALITY: 'Recent data is flagged as unreliable (gaps or staleness).',
  FEATURE_OUT_OF_RANGE: 'A feature lies outside the 0.1%–99.9% range seen in training.',
  MODEL_UNRELIABLE: 'The model version failed the reliability rule.',
}

export const RULES: { id: string; name: string; when: string }[] = [
  { id: 'R1', name: 'Sudden rise', when: 'A 1–5 day rise of at least 15% and 3σ of recent volatility.' },
  { id: 'R2', name: 'Volume spike', when: 'Volume at least 3× its 60-day median.' },
  { id: 'R3', name: 'Volatility expansion', when: '10-day volatility at least 2× its 60-day level.' },
  { id: 'R4', name: 'Rapid reversal', when: 'A recent run-up has given back at least 50% within 10 bars.' },
  { id: 'R5', name: 'Price-volume divergence', when: 'Heavy volume with no price move, or a large move on thin volume.' },
  { id: 'R6', name: 'Persistent abnormal volume', when: 'Volume z-score ≥ 2 on at least 3 of the last 5 bars.' },
]

export const PATTERNS: Record<string, string> = {
  NONE: 'No named pattern',
  PUMP_PHASE_SUSPECTED: 'A sharp run-up on heavy volume with expanding volatility, all at once',
  PUMP_AND_DUMP_PATTERN: 'A sharp run-up on heavy volume followed by a rapid reversal',
  VOLUME_ANOMALY: 'Unusually heavy trading without a run-up',
  PRICE_VOLUME_DIVERGENCE: 'Price and volume moving out of step',
}

export const LABEL_SOURCES: Record<string, string> = {
  unlabeled: 'Unlabelled: no ground truth for this event',
  synthetic: 'Synthetic: injected for evaluation',
  documented_case: 'Documented case',
}

export const ANOMALY_LIMITATION =
  'An anomaly is not proof of manipulation. Legitimate news, earnings, index changes and retail ' +
  'activity can produce similar OHLCV patterns. QUANTX uses daily OHLCV only and cannot see ' +
  'order-book behaviour such as spoofing, layering or wash trading.'

/** The last date of the development data; later dates belong to the locked test period (D44). */
export const DEVELOPMENT_END = '2022-06-30'

export const explainCode = (code: string) => DECISION_REASONS[code] ?? ABSTAIN_REASONS[code] ?? code

// ---------------------------------------------------------------- plain-language names

/** Short titles for the backend's reason codes (the code itself is shown small next to it). */
export const CODE_TITLES: Record<string, string> = {
  DATA_QUALITY: 'Data quality problem',
  MODEL_UNRELIABLE: 'Model not reliable',
  MANIPULATION_RISK: 'Anomaly score too high',
  UNCERTAIN_PREDICTION: 'Model abstained',
  BUY_EDGE: 'All buy conditions met',
  SELL_EDGE: 'All sell conditions met',
  MANIPULATION_CAUTION: 'Elevated anomaly score',
  PROBABILITY_BELOW_THRESHOLD: 'Probability below threshold',
  MARGIN_TOO_SMALL: 'Up/down gap too small',
  EXPECTED_RETURN_TOO_LOW: 'Expected return too low',
  RISK_REWARD_TOO_LOW: 'Risk/reward too low',
  RSI_OVERBOUGHT: 'Overbought (RSI above 80)',
  RSI_OVERSOLD: 'Oversold (RSI below 20)',
  NO_VOLATILITY: 'No volatility estimate',
  LOW_CONFIDENCE: 'Low confidence',
  LOW_MARGIN: 'Close call',
  HIGH_ENTROPY: 'Probabilities too even',
  INSUFFICIENT_HISTORY: 'Not enough history',
  FEATURE_OUT_OF_RANGE: 'Unusual input values',
}

export const codeTitle = (code: string) => CODE_TITLES[code] ?? code.replaceAll('_', ' ').toLowerCase()

/** The 32 model inputs by name (docs/features.md). */
export const FEATURE_NAMES: Record<string, string> = {
  sma_ratio_10: 'Price vs 10-day average',
  sma_ratio_20: 'Price vs 20-day average',
  sma_ratio_50: 'Price vs 50-day average',
  ema_ratio_12: 'Price vs 12-day exp. average',
  ema_ratio_26: 'Price vs 26-day exp. average',
  sma_20_50_cross: '20-day vs 50-day average',
  rsi_14: 'RSI (14-day)',
  macd_hist_norm: 'MACD histogram',
  mom_5: '5-day momentum',
  mom_10: '10-day momentum',
  mom_20: '20-day momentum',
  bb_pctb: 'Position in Bollinger Bands',
  bb_width: 'Bollinger Band width',
  atr_pct_14: 'Average true range (% of price)',
  hv_10: '10-day volatility',
  hv_20: '20-day volatility',
  hv_60: '60-day volatility',
  vol_ratio_10_60: 'Volatility expansion (10 vs 60 days)',
  logret_1: '1-day return',
  ret_5: '5-day return',
  ret_10: '10-day return',
  ret_20: '20-day return',
  hl_range: 'Daily high-low range',
  gap: 'Overnight gap',
  vol_chg_1: 'Volume change (1 day)',
  vol_ratio_20: 'Volume vs 20-day average',
  vol_ratio_60: 'Volume vs 60-day average',
  vol_z_20: 'Volume z-score (20-day)',
  pv_corr_20: 'Price-volume correlation',
  obv_slope_20: 'On-balance volume trend',
  spy_ret_5: 'Market (SPY) 5-day return',
  spy_hv_20: 'Market (SPY) volatility',
}
export const featureName = (f: string) => FEATURE_NAMES[f] ?? f

export const EXIT_REASONS: Record<string, string> = {
  sl: 'Stop-loss hit',
  tp: 'Take-profit hit',
  time: 'Time exit (5 days)',
  signal: 'Sell signal',
  end: 'End of run',
}
export const exitReason = (r: string | null | undefined) => EXIT_REASONS[r ?? 'end'] ?? String(r)

export const RULE_NAMES: Record<string, string> = Object.fromEntries(RULES.map((r) => [r.id, r.name]))

/** Kinds of unusual index move (backend app/manipulation/index_moves.py). */
export const INDEX_MOVES = {
  DAY_FALL: 'One-day fall',
  DAY_RISE: 'One-day rise',
  FIVE_DAY_FALL: 'Five-day fall',
  FIVE_DAY_RISE: 'Five-day rise',
  WIDE_RANGE: 'Wide swing within a day',
} as const

/** One-sentence explanations for the technical terms that appear in the interface. */
export const TERMS = {
  sas: 'Suspicious Activity Score: 0–100, how statistically unusual a day’s price and volume were for this asset. 40+ moderate, 65+ high, 85+ critical. Not proof of manipulation.',
  indexMoves: 'How large a one-day move, a five-day move or a day’s range was compared with the index’s own recent sessions. Unusual: rarer than 1 day in 100 in the reference period (all indices, up to 2018). Extreme: rarer than 1 in 1,000. Prices only; volume is not used.',
  probability: 'The model’s estimated chance that the price is up, sideways or down five trading days later. Sideways means the move stays within a volatility-scaled band.',
  ece: 'Expected calibration error: the average gap between forecast probabilities and how often things actually happened. 0 is perfect; the reliability rule allows at most 0.05.',
  logLoss: 'Log loss: how surprised the model was by what happened, on average. Lower is better.',
  brier: 'Brier score: the squared error of the probabilities. Lower is better.',
  skill: 'Skill vs climatology: the share of log loss removed compared with always forecasting the historical base rates. 0 = no better than base rates.',
  climatology: 'A baseline that always forecasts the historical frequency of up, sideways and down days.',
  reliability: 'A model may drive decisions only if its calibration error is ≤ 0.05, it beats climatology, and its reliability curves stay inside bootstrap bands.',
  abstention: 'The model declines to predict when its probabilities are too even, it lacks history, data is flagged, inputs are unusual, or it is not reliable.',
  walkForward: 'Each year is forecast by a model fitted only on earlier years, so every forecast is out of sample.',
  atr: 'Average true range: the typical daily price range over 14 days, in price units. Stops and targets are set as multiples of it.',
  volatility: 'Standard deviation of daily log returns, annualised (×√252 for stocks, ×√365 for crypto).',
  drawdown: 'How far the value is below its highest point so far.',
  sharpe: 'Sharpe ratio: annualised average return divided by its volatility.',
  deflatedSharpe: 'Deflated Sharpe ratio: the probability that the Sharpe ratio is real after accounting for how many configurations were tried. 0.95 or more would be convincing.',
  randomBaseline: 'The same number of buys placed on random days, 100 times: shows what luck alone produces.',
  costSensitivity: 'The same trades re-run with higher or lower trading costs.',
  zScore: 'How many robust standard deviations away from the asset’s own recent normal (±3 is very unusual).',
  isolationForest: 'A model that ranks how isolated a day is among the asset’s previous three years; 99% = more unusual than 99% of those days.',
  layers: 'The score combines three detectors: robust statistics, six pattern rules and an Isolation Forest, each weighted.',
  thresholds: 'The decision rules’ cut-offs, chosen once on validation data and frozen.',
  rr: 'Risk/reward: distance to the target divided by distance to the stop.',
  expectedReturn: 'The probability-weighted average of each outcome’s historical return; "net" subtracts round-trip trading costs.',
  coverage: 'Raising the minimum confidence keeps fewer forecasts (coverage) and, if abstaining helps, makes the kept ones more accurate.',
} as const

/** The decision thresholds in plain words (the drawer's labels and the exploration banner). */
export const THRESHOLD_LABELS = {
  theta_buy: 'Minimum probability of up to buy',
  theta_sell: 'Minimum probability of down to sell',
  delta: 'Minimum gap between up and down',
  rho_min: 'Minimum expected return after costs',
  sas_veto: 'Anomaly score that blocks trading',
} as const

/** Short pattern names, for table cells. */
export const PATTERN_SHORT: Record<string, string> = {
  NONE: '—',
  VOLUME_ANOMALY: 'Volume anomaly',
  PRICE_VOLUME_DIVERGENCE: 'Price-volume divergence',
  PUMP_PHASE_SUSPECTED: 'Possible pump phase',
  PUMP_AND_DUMP_PATTERN: 'Pump-and-dump shape',
}

/** Rewrites the engine's notation in plain words: "P(UP) = 0.28" becomes "probability of up = 0.28". */
export function plainWords(text: string): string {
  return text
    .replace(/P\(UP\)/g, 'probability of up')
    .replace(/P\(DOWN\)/g, 'probability of down')
    .replace(/P\(SIDEWAYS\)/g, 'probability of sideways')
    .replace(/\bSAS\b/g, 'anomaly score')
}

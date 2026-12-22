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
  PUMP_PHASE_SUSPECTED: 'A sharp run-up on heavy volume with expanding volatility (R1, R2 and R3 together)',
  PUMP_AND_DUMP_PATTERN: 'A sharp run-up on heavy volume followed by a rapid reversal (R4 after R1 with R2)',
  VOLUME_ANOMALY: 'Unusually heavy trading (R2 or R6) without a run-up pattern',
  PRICE_VOLUME_DIVERGENCE: 'Price and volume moving out of step (R5)',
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

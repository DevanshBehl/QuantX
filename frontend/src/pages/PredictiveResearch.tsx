import { useMemo, useState } from 'react'
import { useNavigate, useParams } from 'react-router-dom'

import { CoverageChart } from '../charts/CoverageChart'
import { ProbabilityHistory } from '../charts/ProbabilityHistory'
import { ReliabilityDiagram } from '../charts/ReliabilityDiagram'
import { PageHeader } from '../components/layout/PageHeader'
import { Badge, ReliabilityBadge, StatusBadge } from '../components/ui/Badges'
import { Card } from '../components/ui/Card'
import { Icon } from '../components/ui/Icon'
import { MetricGrid, MetricValue } from '../components/ui/Metric'
import { ProbabilityBar } from '../components/ui/ProbabilityBar'
import { Empty, ErrorState, Skeleton } from '../components/ui/States'
import { useAssets, useModelEvaluation, useModelEvaluations, useModels, usePrediction, usePredictionHistory } from '../hooks/useApi'
import { num, pct, yearsBefore } from '../lib/format'
import { ABSTAIN_REASONS, DEVELOPMENT_END } from '../lib/glossary'
import type { ModelEvaluation } from '../services/endpoints'
import { APP } from './registry'

const METRICS = [
  { k: 'log_loss', label: 'Log loss', better: 'lower', digits: 4 },
  { k: 'log_loss_skill', label: 'Log-loss skill vs climatology', better: 'higher', digits: 4 },
  { k: 'brier', label: 'Brier score', better: 'lower', digits: 4 },
  { k: 'ece', label: 'ECE', better: 'lower', digits: 4 },
  { k: 'accuracy', label: 'Accuracy', better: 'higher', digits: 3 },
  { k: 'balanced_accuracy', label: 'Balanced accuracy', better: 'higher', digits: 3 },
  { k: 'macro_f1', label: 'Macro F1', better: 'higher', digits: 3 },
  { k: 'roc_auc_ovr', label: 'ROC AUC (one-vs-rest)', better: 'higher', digits: 3 },
] as const
const METHOD_LABEL: Record<string, string> = { none: 'Uncalibrated', sigmoid: 'Sigmoid (Platt)', isotonic: 'Isotonic' }
const TYPE_LABEL: Record<string, string> = { logreg: 'Logistic regression', xgb: 'XGBoost' }

/** LR vs XGBoost vs climatology on the same calibration-holdout rows (plan §19.3, page 5). */
function Comparison({ evals, active }: { evals: ModelEvaluation[]; active?: string }) {
  if (!evals.length) return <Empty>No calibrated models to compare.</Empty>
  const clim = evals.find((e) => e.climatology_holdout)?.climatology_holdout
  const period = evals[0]!.calibration_holdout
  const rows = [
    ...evals.map((e) => {
      const m = e.holdout_metrics[e.calibration_method ?? 'none']
      const t = e.test_metrics
      return { key: e.version, name: `${TYPE_LABEL[e.model_type] ?? e.model_type} (${METHOD_LABEL[e.calibration_method ?? 'none']})`, version: e.version,
        ll: m?.log_loss, brier: m?.brier, skill: m?.log_loss_skill, ece: m?.ece, acc: m?.accuracy, reliable: e.is_reliable as boolean | null,
        tLl: t?.log_loss, tSkill: t?.log_loss_skill, tEce: t?.ece as number | null | undefined }
    }),
    { key: 'clim', name: 'Climatology (training base rates)', version: 'baseline', ll: clim?.log_loss, brier: clim?.brier, skill: 0, ece: null, acc: null, reliable: null,
      tLl: evals.find((e) => e.climatology_test)?.climatology_test?.log_loss, tSkill: evals.some((e) => e.test_metrics) ? 0 : undefined, tEce: null },
  ]
  const tested = evals.find((e) => e.test_evaluated_at)?.test_evaluated_at
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-[13px]">
        <caption className="mb-2 text-left text-xs text-text-faint">
          {period ? <>Same {period.rows.toLocaleString()} holdout rows, <span className="num">{period.start} → {period.end}</span>. </> : null}
          Climatology's log loss and Brier are recovered exactly from the stored skill scores; it has no ECE or accuracy to report.
          {tested
            ? <> Test columns: the locked test split (July 2022 onwards), evaluated once on <span className="num">{tested.slice(0, 10)}</span>; nothing was chosen after it.</>
            : ' The locked test split has not been evaluated yet.'}
        </caption>
        <thead className="text-left text-[11px] text-text-faint">
          <tr className="border-b border-border">
            {['Model', 'Log loss', 'Brier', 'Skill vs climatology', 'ECE', 'Accuracy', 'Reliability'].map((h, i) => (
              <th key={h} scope="col" className={`py-2 font-medium ${i ? 'px-2' : 'pr-2'} ${i >= 1 && i <= 5 ? 'text-right' : ''}`}>{h}</th>
            ))}
            {tested && ['Test log loss', 'Test skill', 'Test ECE'].map((h) => (
              <th key={h} scope="col" className="border-l border-border px-2 py-2 text-right font-medium text-info">{h}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.key} className="border-b border-border/60">
              <th scope="row" className="py-1.5 pr-2 text-left font-normal">
                {r.name}
                {r.version === active && <span className="ml-1.5"><Badge tone="accent">ACTIVE</Badge></span>}
                <span className="num block text-[10px] text-text-faint">{r.version}</span>
              </th>
              <td className="num px-2 py-1.5 text-right">{num(r.ll, 4)}</td>
              <td className="num px-2 py-1.5 text-right">{num(r.brier, 4)}</td>
              <td className="num px-2 py-1.5 text-right">{num(r.skill, 4)}</td>
              <td className="num px-2 py-1.5 text-right">{r.ece === null ? 'n/a' : num(r.ece, 4)}</td>
              <td className="num px-2 py-1.5 text-right">{r.acc === null ? 'n/a' : num(r.acc, 3)}</td>
              <td className="px-2 py-1.5">{r.reliable === null ? <span className="text-xs text-text-faint">reference</span> : <ReliabilityBadge reliable={r.reliable} />}</td>
              {tested && <>
                <td className="num border-l border-border px-2 py-1.5 text-right">{num(r.tLl, 4)}</td>
                <td className="num px-2 py-1.5 text-right">{num(r.tSkill, 4)}</td>
                <td className="num px-2 py-1.5 text-right">{r.tEce === null ? 'n/a' : num(r.tEce, 4)}</td>
              </>}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

function FeatureImportance({ evals }: { evals: ModelEvaluation[] }) {
  const withFi = evals.filter((e) => e.feature_importance)
  const [pick, setPick] = useState<string | undefined>(undefined)
  const chosen = withFi.find((e) => e.version === pick) ?? withFi.find((e) => e.model_type === 'xgb') ?? withFi[0]
  if (!chosen?.feature_importance) return <Empty>No feature importance stored for these models.</Empty>
  const fi = chosen.feature_importance
  const top = fi.values.slice(0, 15)
  const max = top[0]?.share ?? 1
  return (
    <div>
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <div role="group" aria-label="Model" className="flex gap-1">
          {withFi.map((e) => (
            <button key={e.version} type="button" aria-pressed={e.version === chosen.version} onClick={() => setPick(e.version)}
              className={`rounded-[5px] border px-2 py-0.5 text-xs ${e.version === chosen.version ? 'border-accent text-accent' : 'border-border text-text-muted hover:text-text'}`}>
              {TYPE_LABEL[e.model_type] ?? e.model_type}
            </button>
          ))}
        </div>
        <span className="text-[11px] text-text-faint">
          {fi.method === 'total_gain' ? 'Total split gain' : 'Mean |coefficient| on standardized features'} · measured on <span className="num">{fi.source_version}</span>
        </span>
      </div>
      <ol className="space-y-1">
        {top.map((f) => (
          <li key={f.feature} className="grid grid-cols-[150px_1fr_48px] items-center gap-2 text-xs">
            <span className="num truncate text-text-muted" title={f.feature}>{f.feature}</span>
            <span className="h-2 rounded-sm bg-surface-2" aria-hidden="true">
              <span className="block h-full rounded-sm bg-info/70" style={{ width: `${(f.share / max) * 100}%` }} />
            </span>
            <span className="num text-right">{pct(f.share, 1)}</span>
          </li>
        ))}
      </ol>
      <p className="mt-2 text-[11px] text-text-faint">
        Top {top.length} of {fi.values.length} features, as shares of the total. Importance shows what the model relies on, not that the
        relationship is causal or that it predicts well.
      </p>
    </div>
  )
}

const RANGES = [{ label: '1Y', years: 1 }, { label: '3Y', years: 3 }, { label: 'All', years: 0 }] as const

function Check({ ok, label, detail }: { ok: boolean; label: string; detail: string }) {
  return (
    <li className="flex gap-2.5 py-2">
      <span className={ok ? 'text-positive' : 'text-negative'}>
        <Icon name={ok ? 'check' : 'cross'} label={ok ? 'passed' : 'failed'} />
      </span>
      <div>
        <p className="text-[13px]">{label}</p>
        <p className="text-xs text-text-faint">{detail}</p>
      </div>
    </li>
  )
}

function ReliabilityRule({ ev }: { ev: ModelEvaluation }) {
  const r = ev.reliability
  if (!r) return <Empty>This model version was not calibrated, so the reliability rule was not applied.</Empty>
  const skill = ev.holdout_metrics[ev.calibration_method ?? 'none']?.log_loss_skill
  return (
    <>
      <div className="flex items-center gap-2">
        <ReliabilityBadge reliable={r.reliable} />
        <span className="text-xs text-text-faint">
          {r.reliable ? 'All three conditions hold.' : 'A model must pass all three conditions to drive decisions.'}
          {r.provisional && ' Verdict is provisional until the final test evaluation.'}
        </span>
      </div>
      <ul className="mt-2 divide-y divide-border">
        <Check ok={r.ece_ok} label={`Expected calibration error ≤ ${r.max_ece}`} detail={`ECE ${num(r.ece, 4)} on the ${r.checked_on ?? 'holdout'}.`} />
        <Check ok={r.beats_climatology} label="Log loss better than climatology" detail={`Skill ${num(skill, 4)}: share of log loss removed vs. always forecasting the base rates.`} />
        <Check
          ok={r.curves_in_bands}
          label="Reliability curves within bootstrap bands"
          detail={r.misses.length
            ? `${r.misses.length} of ${r.bins_checked ?? '?'} bins outside: ${r.misses.map((m) => `${m.class} bin ${m.bin} (${pct(m.predicted)} vs ${pct(m.lo)}–${pct(m.hi)})`).join('; ')}.`
            : `All ${r.bins_checked ?? ''} bins inside their bands.`}
        />
      </ul>
    </>
  )
}

function MetricsTable({ ev }: { ev: ModelEvaluation }) {
  const methods = Object.keys(ev.holdout_metrics)
  const chosen = ev.calibration_method ?? 'none'
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-[13px]">
        <thead className="text-left text-[11px] text-text-faint">
          <tr className="border-b border-border">
            <th scope="col" className="py-2 pr-2 font-medium">Metric</th>
            {methods.map((m) => (
              <th key={m} scope="col" className="px-2 py-2 text-right font-medium">
                {METHOD_LABEL[m] ?? m}{m === chosen && <span className="ml-1 text-accent">· used</span>}
              </th>
            ))}
            {ev.cv_mean && <th scope="col" className="px-2 py-2 text-right font-medium" title="Walk-forward cross-validation on train + validation, before calibration">CV mean (train+val)</th>}
          </tr>
        </thead>
        <tbody>
          {METRICS.map((m) => (
            <tr key={m.k} className="border-b border-border/60">
              <th scope="row" className="py-1.5 pr-2 text-left font-normal text-text-muted">
                {m.label} <span className="text-[10px] text-text-faint">({m.better} is better)</span>
              </th>
              {methods.map((meth) => {
                const v = (ev.holdout_metrics[meth] as Record<string, unknown>)[m.k] as number | null | undefined
                return <td key={meth} className={`num px-2 py-1.5 text-right ${meth === chosen ? 'text-text' : 'text-text-muted'}`}>{num(v, m.digits)}</td>
              })}
              {ev.cv_mean && <td className="num px-2 py-1.5 text-right text-text-faint">{num(ev.cv_mean[m.k], m.digits)}</td>}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

function ConfusionMatrix({ ev }: { ev: ModelEvaluation }) {
  const m = ev.holdout_metrics[ev.calibration_method ?? 'none']?.confusion_matrix
  if (!m) return <Empty>No confusion matrix stored for this model.</Empty>
  const max = Math.max(...m.flat())
  return (
    <table className="w-full text-[13px]">
      <caption className="mb-2 text-left text-xs text-text-faint">Rows: actual class · columns: predicted (most likely) class · row share in brackets</caption>
      <thead>
        <tr className="text-[11px] text-text-faint">
          <td />
          {ev.classes.map((c) => <th key={c} scope="col" className="px-2 py-1 text-right font-medium">{c}</th>)}
        </tr>
      </thead>
      <tbody>
        {m.map((row, i) => {
          const total = row.reduce((a, b) => a + b, 0) || 1
          return (
            <tr key={i}>
              <th scope="row" className="py-1 pr-2 text-left text-[11px] font-medium text-text-faint">{ev.classes[i]}</th>
              {row.map((v, j) => (
                <td key={j} className="num px-2 py-1.5 text-right" style={{ background: `rgba(96,165,250,${(0.35 * v) / max})` }}>
                  {v.toLocaleString()} <span className="text-[10px] text-text-faint">({Math.round((100 * v) / total)}%)</span>
                </td>
              ))}
            </tr>
          )
        })}
      </tbody>
    </table>
  )
}

export function PredictiveResearch() {
  const { symbol = 'SPY' } = useParams()
  const sym = symbol.toUpperCase()
  const navigate = useNavigate()
  const [range, setRange] = useState<(typeof RANGES)[number]['label']>('1Y')

  const assets = useAssets()
  const prediction = usePrediction(sym)
  const history = usePredictionHistory(sym)
  const models = useModels()
  const active = models.data?.find((m) => m.is_active)
  const evaluation = useModelEvaluation(active?.version)
  const calibrated = useMemo(
    () => (models.data ?? []).filter((m) => m.calibration_method && m.calibration_method !== 'none').map((m) => m.version),
    [models.data],
  )
  const evalQueries = useModelEvaluations(calibrated)
  const evals = evalQueries.flatMap((q) => (q.data ? [q.data] : []))
  const evalsLoading = evalQueries.some((q) => q.isPending)

  const rows = useMemo(() => {
    const pts = history.data?.points ?? []
    const last = pts.at(-1)?.as_of
    const years = RANGES.find((r) => r.label === range)?.years ?? 1
    const from = last && years ? yearsBefore(last, years) : ''
    return pts
      .filter((p) => p.as_of >= from)
      .map((p) => ({ date: p.as_of, fold: p.fold, ...p.probabilities }))
  }, [history.data, range])

  const p = prediction.data
  const ev = evaluation.data

  return (
    <section className="space-y-4 p-5">
      <PageHeader
        title="Predictive Research"
        nature="model_estimate"
        subtitle="Calibrated probabilities that the price ends UP, DOWN or SIDEWAYS after the horizon, and the evidence on whether they can be trusted."
      >
        <label className="flex items-center gap-1.5 text-xs text-text-faint">
          Asset
          <select value={sym} onChange={(e) => navigate(`${APP}/predictions/${e.target.value}`)}>
            {(assets.data ?? [{ symbol: sym }]).map((a) => <option key={a.symbol} value={a.symbol}>{a.symbol}</option>)}
          </select>
        </label>
      </PageHeader>

      <div className="grid gap-4 xl:grid-cols-[380px_minmax(0,1fr)]">
        <Card title="Latest estimate" nature="model_estimate" description={p ? `${sym} · as of ${p.as_of} · horizon ${p.horizon} trading days` : undefined}>
          {prediction.isError ? <ErrorState error={prediction.error} />
            : !p ? <Skeleton className="h-48" />
            : (
              <div className="space-y-4">
                <ProbabilityBar p={p.probabilities} />
                <div className="flex flex-wrap items-center gap-2">
                  {p.status === 'OK'
                    ? <Badge tone="info">Most likely: {p.predicted_class}</Badge>
                    : <StatusBadge status="ABSTAINED" title="The model declined to predict; see the reasons below." />}
                  <ReliabilityBadge reliable={p.is_model_reliable} />
                  {p.in_sample && <StatusBadge status="IN-SAMPLE" title="The model or its calibrator was fitted on this date's period; this is not a forecast." />}
                </div>
                {p.abstain_reasons.length > 0 && (
                  <div>
                    <p className="eyebrow mb-1">Why the model abstained</p>
                    <ul className="space-y-1 text-xs text-text-muted">
                      {p.abstain_reasons.map((r) => (
                        <li key={r}><span className="num text-text">{r}</span> · {ABSTAIN_REASONS[r] ?? r}</li>
                      ))}
                    </ul>
                  </div>
                )}
                <MetricGrid>
                  <MetricValue label="Model" value={p.model_version} />
                  <MetricValue label="Calibration" value={METHOD_LABEL[p.calibration_method] ?? p.calibration_method} />
                </MetricGrid>
                <p className="text-[11px] leading-relaxed text-text-faint">
                  A probability is not a confidence level or an accuracy: a well-calibrated 40% should come true about 4 times in 10.
                </p>
              </div>
            )}
        </Card>

        <Card
          title="Walk-forward history"
          nature="model_estimate"
          description="Out-of-sample: each year's forecasts come from a model refitted only on earlier data. Dashed lines mark yearly refits."
          actions={
            <div role="group" aria-label="History range" className="flex gap-1">
              {RANGES.map((r) => (
                <button key={r.label} type="button" aria-pressed={range === r.label} onClick={() => setRange(r.label)}
                  className={`rounded-[5px] border px-2 py-0.5 text-xs ${range === r.label ? 'border-accent text-accent' : 'border-border text-text-muted hover:text-text'}`}>
                  {r.label}
                </button>
              ))}
            </div>
          }
        >
          {history.isError ? <ErrorState error={history.error} />
            : !history.data ? <Skeleton className="h-56" />
            : rows.length === 0 ? <Empty>No walk-forward predictions for this asset.</Empty>
            : (
              <>
                <ProbabilityHistory rows={rows} />
                <p className="mt-1 text-xs text-text-faint">
                  {rows.length.toLocaleString()} days from <span className="num">{rows[0]!.date}</span> to <span className="num">{rows.at(-1)!.date}</span> ·
                  run <span className="num">{history.data.walk_forward_run}</span> · abstained on{' '}
                  {pct(history.data.points.filter((x) => x.as_of >= rows[0]!.date && x.status === 'ABSTAIN').length / rows.length, 0)} of them
                </p>
                {rows.at(-1)!.date > DEVELOPMENT_END && (
                  <p className="mt-1 flex gap-1.5 text-xs text-text-faint">
                    <Icon name="info" className="mt-px size-3.5" />
                    <span>
                      Forecasts after <span className="num">{DEVELOPMENT_END}</span> fall in the locked test period. They are shown as made,
                      but how well they did is reported only in the final evaluation.
                    </span>
                  </p>
                )}
              </>
            )}
        </Card>
      </div>

      <div className="flex items-baseline justify-between gap-3 pt-2">
        <div>
          <h2 className="text-[15px] font-semibold">Model evaluation</h2>
          <p className="text-xs text-text-faint">
            Active model <span className="num">{active?.version ?? '–'}</span>
            {ev?.calibration_holdout && <> · evaluated on the calibration holdout, <span className="num">{ev.calibration_holdout.start} → {ev.calibration_holdout.end}</span> ({ev.calibration_holdout.rows.toLocaleString()} rows, all assets)</>}
            {ev?.training_period && <> · trained on <span className="num">{ev.training_period.start} → {ev.training_period.end}</span></>}
          </p>
        </div>
      </div>

      {models.isError ? <ErrorState error={models.error} />
        : !active && models.data ? <Card><Empty>No active model. Train and activate one first.</Empty></Card>
        : evaluation.isError ? <ErrorState error={evaluation.error} />
        : !ev ? <Skeleton className="h-64" />
        : (
          <>
            <div className="grid gap-4 xl:grid-cols-[380px_minmax(0,1fr)]">
              <Card title="Reliability rule" description="When the model fails, every decision is NO TRADE."><ReliabilityRule ev={ev} /></Card>
              <Card title="Probability quality" nature="model_estimate" description="Held-out metrics for each calibration method; the model uses the one marked.">
                <MetricsTable ev={ev} />
              </Card>
            </div>

            <Card title="Reliability diagrams" nature="model_estimate" description="Observed frequency against forecast probability, per class, on the calibration holdout. Points on the diagonal are perfectly calibrated; bins with few rows are noisy.">
              <div className="grid gap-4 lg:grid-cols-3">
                {ev.classes.map((c) => (
                  <ReliabilityDiagram key={c} label={c} before={ev.curves.before?.[c.toLowerCase()]} after={ev.curves.after?.[c.toLowerCase()]} />
                ))}
              </div>
            </Card>

            <Card title="Model comparison" nature="model_estimate" description="Logistic regression vs XGBoost vs climatology, each with its chosen calibration.">
              {evalsLoading ? <Skeleton className="h-32" /> : <Comparison evals={evals} active={active?.version} />}
            </Card>

            <div className="grid items-start gap-4 lg:grid-cols-2">
              <Card title="Feature importance" nature="model_estimate" description="Which inputs each model leans on most.">
                {evalsLoading ? <Skeleton className="h-64" /> : <FeatureImportance evals={evals} />}
              </Card>
              <Card title="Confusion matrix" nature="model_estimate" description={`${METHOD_LABEL[ev.calibration_method ?? 'none']} forecasts on the holdout.`}>
                <ConfusionMatrix ev={ev} />
              </Card>
            </div>

            <Card title="Coverage and abstention" nature="model_estimate" description="What abstaining buys, and why rows abstained.">
              <div className="grid items-center gap-6 lg:grid-cols-2">
                {ev.coverage_curve.length ? <CoverageChart points={ev.coverage_curve} /> : <Empty>No coverage curve stored.</Empty>}
                <div>
                <ul className="space-y-1">
                  {Object.entries(ev.abstention_reasons).sort((a, b) => b[1] - a[1]).map(([code, share]) => (
                    <li key={code} className="grid grid-cols-[170px_1fr_44px] items-center gap-2 text-xs" title={ABSTAIN_REASONS[code]}>
                      <span className="num truncate text-text-muted">{code}</span>
                      <span className="h-1.5 rounded-sm bg-surface-2" aria-hidden="true"><span className="block h-full rounded-sm bg-neutral" style={{ width: `${share * 100}%` }} /></span>
                      <span className="num text-right">{pct(share, 0)}</span>
                    </li>
                  ))}
                </ul>
                {ev.abstention_share !== null && ev.abstention_share !== undefined && (
                  <p className="mt-2 text-xs text-text-faint">Overall {pct(ev.abstention_share, 0)} of holdout rows abstain. A row can have several reasons.</p>
                )}
                </div>
              </div>
            </Card>
          </>
        )}

      <Card title="All model versions" description="Every registered version. Metrics come from different splits (validation for base models, calibration holdout for calibrated ones), so compare within a split." flush>
        {models.isError ? <div className="p-4"><ErrorState error={models.error} /></div>
          : !models.data ? <div className="p-4"><Skeleton className="h-32" /></div>
          : (
            <div className="overflow-x-auto">
              <table className="w-full text-[13px]">
                <thead className="text-left text-[11px] text-text-faint">
                  <tr className="border-b border-border">
                    {['Version', 'Model', 'Calibration', 'Split', 'Log loss', 'Skill', 'ECE', 'Accuracy', 'State'].map((h, i) => (
                      <th key={h} scope="col" className={`py-2 font-medium ${i === 0 ? 'px-4' : 'px-2'} ${i >= 4 && i <= 7 ? 'text-right' : ''}`}>{h}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {models.data.map((m) => {
                    // the development split each version was judged on (the test split is shown in the comparison)
                    const split = m.metrics.calib ? 'calib' : m.metrics.val ? 'val' : '–'
                    const mm: Record<string, number> = m.metrics[split] ?? {}
                    return (
                      <tr key={m.version} className="border-b border-border/60">
                        <td className="num px-4 py-1.5">{m.version}</td>
                        <td className="px-2 py-1.5">{m.model_type === 'xgb' ? 'XGBoost' : 'Logistic regression'}</td>
                        <td className="px-2 py-1.5 text-text-muted">{METHOD_LABEL[m.calibration_method ?? 'none']}</td>
                        <td className="px-2 py-1.5 text-text-muted">{split === 'calib' ? 'calibration' : split === 'val' ? 'validation' : split}</td>
                        <td className="num px-2 py-1.5 text-right">{num(mm.log_loss, 4)}</td>
                        <td className="num px-2 py-1.5 text-right">{num(mm.log_loss_skill, 4)}</td>
                        <td className="num px-2 py-1.5 text-right">{num(mm.ece, 4)}</td>
                        <td className="num px-2 py-1.5 text-right">{num(mm.accuracy, 3)}</td>
                        <td className="px-2 py-1.5">
                          <span className="flex gap-1.5">
                            {m.is_active && <Badge tone="accent">ACTIVE</Badge>}
                            <ReliabilityBadge reliable={m.is_reliable} />
                          </span>
                        </td>
                      </tr>
                    )
                  })}
                </tbody>
              </table>
            </div>
          )}
      </Card>
    </section>
  )
}

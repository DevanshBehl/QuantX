import { useMemo, useState } from 'react'
import { useNavigate, useParams } from 'react-router-dom'

import { CoverageChart } from '../charts/CoverageChart'
import { Legend } from '../charts/Legend'
import { ProbabilityHistory } from '../charts/ProbabilityHistory'
import { RELIABILITY_LEGEND } from '../charts/legends'
import { ReliabilityDiagram } from '../charts/ReliabilityDiagram'
import { Page } from '../components/layout/Page'
import { PageHeader } from '../components/layout/PageHeader'
import { Badge, ReliabilityBadge, StatusBadge } from '../components/ui/Badges'
import { Card } from '../components/ui/Card'
import { InlineField, Segmented } from '../components/ui/Controls'
import { Icon } from '../components/ui/Icon'
import { Term } from '../components/ui/InfoTip'
import { MetricGrid, MetricValue } from '../components/ui/Metric'
import { ProbabilityBar } from '../components/ui/ProbabilityBar'
import { Empty, ErrorState, Skeleton } from '../components/ui/States'
import { Table, Td, Th, THead, Tr } from '../components/ui/Table'
import { useAssets, useModelEvaluation, useModelEvaluations, useModels, usePrediction, usePredictionHistory } from '../hooks/useApi'
import { num, pct, yearsBefore } from '../lib/format'
import { ABSTAIN_REASONS, DEVELOPMENT_END, codeTitle, featureName, TERMS } from '../lib/glossary'
import type { ModelEvaluation } from '../services/endpoints'
import { APP } from './registry'

const METRICS = [
  { k: 'log_loss', label: 'Log loss', better: 'lower', digits: 4, tip: TERMS.logLoss },
  { k: 'log_loss_skill', label: 'Skill vs climatology', better: 'higher', digits: 4, tip: TERMS.skill },
  { k: 'brier', label: 'Brier score', better: 'lower', digits: 4, tip: TERMS.brier },
  { k: 'ece', label: 'Calibration error (ECE)', better: 'lower', digits: 4, tip: TERMS.ece },
  { k: 'accuracy', label: 'Accuracy', better: 'higher', digits: 3, tip: 'Share of days where the most likely class was the one that happened.' },
  { k: 'balanced_accuracy', label: 'Balanced accuracy', better: 'higher', digits: 3, tip: 'Accuracy averaged over the three classes, so the commonest class cannot dominate.' },
  { k: 'macro_f1', label: 'Macro F1 score', better: 'higher', digits: 3, tip: 'The balance of precision and recall, averaged over the three classes.' },
  { k: 'roc_auc_ovr', label: 'ROC AUC', better: 'higher', digits: 3, tip: 'How well the probabilities rank each class above the others (0.5 = no better than chance).' },
] as const
const METHOD_LABEL: Record<string, string> = { none: 'Uncalibrated', sigmoid: 'Sigmoid (Platt)', isotonic: 'Isotonic' }
const TYPE_LABEL: Record<string, string> = { logreg: 'Logistic regression', xgb: 'XGBoost' }
const CLASS_LABEL: Record<string, string> = { DOWN: 'Down', SIDEWAYS: 'Sideways', UP: 'Up' }
const RANGES = [
  { value: '1Y', label: '1 year', years: 1 },
  { value: '3Y', label: '3 years', years: 3 },
  { value: 'All', label: 'All', years: 0 },
] as const
type Range = (typeof RANGES)[number]['value']

/** LR vs XGBoost vs climatology on the same calibration-holdout rows (plan §19.3, page 5). */
function Comparison({ evals, active }: { evals: ModelEvaluation[]; active?: string }) {
  if (!evals.length) return <Empty>No calibrated models to compare.</Empty>
  const clim = evals.find((e) => e.climatology_holdout)?.climatology_holdout
  const period = evals[0]!.calibration_holdout
  const tested = evals.find((e) => e.test_evaluated_at)?.test_evaluated_at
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
  return (
    <>
      <p className="px-5 pt-4 text-xs leading-relaxed text-text-faint">
        {period ? <>Development figures: the same {period.rows.toLocaleString()} held-out days, <span className="num">{period.start} to {period.end}</span>. </> : null}
        Climatology's log loss and Brier score are recovered exactly from the stored skill scores; it has no calibration error or accuracy to report.
        {tested
          ? <> <span className="text-info">Test figures</span>: the locked test split (July 2022 onwards), evaluated once on <span className="num">{tested.slice(0, 10)}</span>; nothing was chosen after it.</>
          : ' The locked test split has not been evaluated yet.'}
      </p>
      <Table minWidth={tested ? 1000 : 760} label="Model comparison">
        <THead>
          <Th first>Model</Th>
          <Th numeric><Term tip={TERMS.logLoss}>Log loss</Term></Th>
          <Th numeric><Term tip={TERMS.brier}>Brier</Term></Th>
          <Th numeric><Term tip={TERMS.skill}>Skill</Term></Th>
          <Th numeric><Term tip={TERMS.ece}>Calib. error</Term></Th>
          <Th numeric>Accuracy</Th>
          <Th><Term tip={TERMS.reliability}>Reliability</Term></Th>
          {tested && ['Test log loss', 'Test skill', 'Test calib. error'].map((h, i) => (
            <Th key={h} numeric className={`text-info ${i === 0 ? 'border-l border-border' : ''} ${i === 2 ? 'pr-5' : ''}`}>{h}</Th>
          ))}
        </THead>
        <tbody>
          {rows.map((r, i) => (
            <Tr key={r.key} index={i}>
              <Td first>
                <span className="font-medium">{r.name}</span>
                {r.version === active && <span className="ml-2"><Badge tone="accent">ACTIVE</Badge></span>}
                <span className="num block text-[10.5px] text-text-faint">{r.version}</span>
              </Td>
              <Td numeric>{num(r.ll, 4)}</Td>
              <Td numeric>{num(r.brier, 4)}</Td>
              <Td numeric>{num(r.skill, 4)}</Td>
              <Td numeric>{r.ece === null ? 'n/a' : num(r.ece, 4)}</Td>
              <Td numeric>{r.acc === null ? 'n/a' : num(r.acc, 3)}</Td>
              <Td>{r.reliable === null ? <span className="text-xs text-text-faint">reference</span> : <ReliabilityBadge reliable={r.reliable} />}</Td>
              {tested && <>
                <Td numeric className="border-l border-border">{num(r.tLl, 4)}</Td>
                <Td numeric>{num(r.tSkill, 4)}</Td>
                <Td numeric className="pr-5">{r.tEce === null ? 'n/a' : num(r.tEce, 4)}</Td>
              </>}
            </Tr>
          ))}
        </tbody>
      </Table>
    </>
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
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <Segmented label="Model" value={chosen.version} onChange={setPick}
          options={withFi.map((e) => ({ value: e.version, label: TYPE_LABEL[e.model_type] ?? e.model_type }))} />
        <span className="text-[11px] text-text-faint">
          {fi.method === 'total_gain' ? 'Measured as total split gain' : 'Measured as mean |coefficient| on standardized inputs'}
        </span>
      </div>
      <ol className="space-y-1.5">
        {top.map((f, i) => (
          <li key={f.feature} className="grid grid-cols-[minmax(0,210px)_1fr_48px] items-center gap-3 text-xs">
            <span className="truncate text-text-muted" title={f.feature}>{featureName(f.feature)}</span>
            <span className="h-2 overflow-hidden rounded-full bg-surface-2" aria-hidden="true">
              <span className="block h-full animate-grow-x rounded-full bg-info/75" style={{ width: `${(f.share / max) * 100}%`, animationDelay: `${i * 30}ms` }} />
            </span>
            <span className="num text-right">{pct(f.share, 1)}</span>
          </li>
        ))}
      </ol>
      <p className="mt-3 text-[11px] leading-relaxed text-text-faint">
        Top {top.length} of {fi.values.length} inputs, as shares of the total, measured on the uncalibrated model <span className="num">{fi.source_version}</span>.
        Importance shows what the model relies on, not that the relationship is causal or that it predicts well.
      </p>
    </div>
  )
}

function Check({ ok, label, detail }: { ok: boolean; label: string; detail: string }) {
  return (
    <li className="flex gap-3 py-3">
      <span className={`mt-0.5 flex size-5 shrink-0 items-center justify-center rounded-full ${ok ? 'bg-positive/15 text-positive' : 'bg-negative/15 text-negative'}`}>
        <Icon name={ok ? 'check' : 'cross'} label={ok ? 'passed' : 'failed'} className="size-3" />
      </span>
      <div>
        <p className="text-[13px] font-medium">{label}</p>
        <p className="mt-0.5 text-xs leading-relaxed text-text-faint">{detail}</p>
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
      <div className="flex items-start gap-2">
        <ReliabilityBadge reliable={r.reliable} />
        <span className="text-xs leading-relaxed text-text-faint">
          {r.reliable ? 'All three conditions hold.' : 'A model must pass all three conditions before its probabilities can drive decisions.'}
        </span>
      </div>
      <ul className="mt-2 divide-y divide-border">
        <Check ok={r.ece_ok} label={`Calibration error (ECE) at most ${r.max_ece}`} detail={`Measured ${num(r.ece, 4)} on the ${r.checked_on ?? 'holdout'}.`} />
        <Check ok={r.beats_climatology} label="Better than forecasting the base rates" detail={`Skill ${num(skill, 4)}: the share of log loss removed compared with climatology.`} />
        <Check
          ok={r.curves_in_bands}
          label="Reliability curves inside their bootstrap bands"
          detail={r.misses.length
            ? `${r.misses.length} of ${r.bins_checked ?? '?'} checked bins outside: ${r.misses.map((m) => `${CLASS_LABEL[m.class] ?? m.class}, bin ${m.bin} (forecast ${pct(m.predicted)} vs band ${pct(m.lo)}–${pct(m.hi)})`).join('; ')}.`
            : `All ${r.bins_checked ?? ''} checked bins inside their bands.`}
        />
      </ul>
    </>
  )
}

function MetricsTable({ ev }: { ev: ModelEvaluation }) {
  const methods = Object.keys(ev.holdout_metrics)
  const chosen = ev.calibration_method ?? 'none'
  return (
    <Table label="Probability quality">
      <THead>
        <Th first>Metric</Th>
        {methods.map((m) => (
          <Th key={m} numeric>{METHOD_LABEL[m] ?? m}{m === chosen && <span className="ml-1 normal-case text-accent">· used</span>}</Th>
        ))}
        {ev.cv_mean && <Th numeric className="pr-5" title="Walk-forward cross-validation on train + validation, before calibration">Cross-validation</Th>}
      </THead>
      <tbody>
        {METRICS.map((m, i) => (
          <Tr key={m.k} index={i}>
            <Td first className="text-text-muted">
              <Term tip={m.tip}>{m.label}</Term> <span className="text-[10.5px] text-text-faint">({m.better} is better)</span>
            </Td>
            {methods.map((meth) => {
              const v = (ev.holdout_metrics[meth] as Record<string, unknown>)[m.k] as number | null | undefined
              return <Td key={meth} numeric className={meth === chosen ? 'font-medium text-text' : 'text-text-muted'}>{num(v, m.digits)}</Td>
            })}
            {ev.cv_mean && <Td numeric className="pr-5 text-text-faint">{num(ev.cv_mean[m.k], m.digits)}</Td>}
          </Tr>
        ))}
      </tbody>
    </Table>
  )
}

function ConfusionMatrix({ ev }: { ev: ModelEvaluation }) {
  const m = ev.holdout_metrics[ev.calibration_method ?? 'none']?.confusion_matrix
  if (!m) return <Empty>No confusion matrix stored for this model.</Empty>
  const max = Math.max(...m.flat())
  return (
    <div>
      <table className="w-full text-[13px]">
        <caption className="mb-3 text-left text-xs text-text-faint">Rows: what actually happened. Columns: the model's most likely class. In brackets: the share of each row.</caption>
        <thead>
          <tr className="text-[11px] uppercase tracking-wide text-text-faint">
            <td className="pb-2 text-left">Actual ↓ / Predicted →</td>
            {ev.classes.map((c) => <th key={c} scope="col" className="px-2 pb-2 text-right font-medium">{CLASS_LABEL[c] ?? c}</th>)}
          </tr>
        </thead>
        <tbody>
          {m.map((row, i) => {
            const total = row.reduce((a, b) => a + b, 0) || 1
            return (
              <tr key={i}>
                <th scope="row" className="py-1 pr-2 text-left text-xs font-medium text-text-muted">{CLASS_LABEL[ev.classes[i] ?? ''] ?? ev.classes[i]}</th>
                {row.map((v, j) => (
                  <td key={j} className="p-0.5">
                    <div className="num animate-fade rounded-md px-2 py-2 text-right" style={{ background: `rgba(96,165,250,${0.06 + (0.4 * v) / max})`, animationDelay: `${(i * 3 + j) * 40}ms`, outline: i === j ? '1px solid rgba(96,165,250,0.5)' : undefined }}>
                      {v.toLocaleString()} <span className="text-[10.5px] text-text-faint">({Math.round((100 * v) / total)}%)</span>
                    </div>
                  </td>
                ))}
              </tr>
            )
          })}
        </tbody>
      </table>
      <p className="mt-3 text-[11px] text-text-faint">Outlined cells are correct forecasts.</p>
    </div>
  )
}

export function PredictiveResearch() {
  const { symbol = 'SPY' } = useParams()
  const sym = symbol.toUpperCase()
  const navigate = useNavigate()
  const [range, setRange] = useState<Range>('1Y')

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
    const years = RANGES.find((r) => r.value === range)?.years ?? 1
    const from = last && years ? yearsBefore(last, years) : ''
    return pts.filter((p) => p.as_of >= from).map((p) => ({ date: p.as_of, fold: p.fold, ...p.probabilities }))
  }, [history.data, range])

  const p = prediction.data
  const ev = evaluation.data

  return (
    <Page>
      <PageHeader title="Predictive Research" nature="model_estimate"
        subtitle="Calibrated probabilities that an asset's price is up, sideways or down five trading days from now, and the evidence on whether those probabilities can be trusted.">
        <InlineField label="Asset">
          <select aria-label="Asset" value={sym} onChange={(e) => navigate(`${APP}/predictions/${e.target.value}`)} className="h-8">
            {(assets.data ?? [{ symbol: sym, name: '' }]).map((a) => <option key={a.symbol} value={a.symbol}>{a.symbol}{a.name ? ` · ${a.name}` : ''}</option>)}
          </select>
        </InlineField>
      </PageHeader>

      <div className="grid gap-5 xl:grid-cols-[400px_minmax(0,1fr)]">
        <Card title="Latest estimate" nature="model_estimate" info={TERMS.probability}
          description={p ? <>{sym}, after the close of <span className="num">{p.as_of}</span>, for the next {p.horizon} trading days</> : undefined}>
          {prediction.isError ? <ErrorState error={prediction.error} />
            : !p ? <Skeleton className="h-48" />
            : (
              <div className="space-y-5">
                <ProbabilityBar p={p.probabilities} />
                <div className="flex flex-wrap items-center gap-2">
                  {p.status === 'OK'
                    ? <Badge tone="info">Most likely: {CLASS_LABEL[p.predicted_class ?? ''] ?? p.predicted_class}</Badge>
                    : <StatusBadge status="ABSTAINED" title="The model declined to predict; see the reasons below." />}
                  <ReliabilityBadge reliable={p.is_model_reliable} />
                  {p.in_sample && <StatusBadge status="IN-SAMPLE" title="The model or its calibrator was fitted on this date's period; this is not a forecast." />}
                </div>
                {p.abstain_reasons.length > 0 && (
                  <div>
                    <p className="eyebrow mb-2">Why the model abstained</p>
                    <ul className="space-y-2 text-xs">
                      {p.abstain_reasons.map((r) => (
                        <li key={r} className="flex gap-2">
                          <span className="mt-1 size-1.5 shrink-0 rounded-full bg-warning" />
                          <span><span className="font-medium text-text" title={`Reason code ${r}`}>{codeTitle(r)}</span>
                            <span className="block text-text-muted">{ABSTAIN_REASONS[r] ?? r}</span></span>
                        </li>
                      ))}
                    </ul>
                  </div>
                )}
                <MetricGrid>
                  <MetricValue label="Model" value={p.model_version} />
                  <MetricValue label="Calibration method" value={METHOD_LABEL[p.calibration_method] ?? p.calibration_method} />
                </MetricGrid>
                <p className="text-[11px] leading-relaxed text-text-faint">
                  A probability is not a confidence level or an accuracy: a well-calibrated 40% should come true about 4 times in 10.
                </p>
              </div>
            )}
        </Card>

        <Card title="Forecast history" nature="model_estimate" info={TERMS.walkForward}
          description="Out of sample: each year's forecasts come from a model refitted only on earlier years."
          actions={<Segmented label="History range" options={RANGES} value={range} onChange={setRange} />}>
          {history.isError ? <ErrorState error={history.error} />
            : !history.data ? <Skeleton className="h-56" />
            : rows.length === 0 ? <Empty>No walk-forward predictions for this asset.</Empty>
            : (
              <>
                <ProbabilityHistory rows={rows} />
                <p className="mt-2 text-xs text-text-faint">
                  {rows.length.toLocaleString()} days from <span className="num">{rows[0]!.date}</span> to <span className="num">{rows.at(-1)!.date}</span>;
                  the model abstained on {pct(history.data.points.filter((x) => x.as_of >= rows[0]!.date && x.status === 'ABSTAIN').length / rows.length, 0)} of them
                  (run <span className="num">{history.data.walk_forward_run}</span>).
                </p>
                {rows.at(-1)!.date > DEVELOPMENT_END && (
                  <p className="mt-2 flex gap-1.5 text-xs text-text-faint">
                    <Icon name="info" className="mt-px size-3.5" />
                    <span>Forecasts after <span className="num">{DEVELOPMENT_END}</span> fall in the locked test period; their accuracy is reported in the final evaluation.</span>
                  </p>
                )}
              </>
            )}
        </Card>
      </div>

      <div className="pt-1">
        <h2 className="text-base font-semibold tracking-tight">How good are these probabilities?</h2>
        <p className="mt-1 text-xs text-text-faint">
          Active model <span className="num">{active?.version ?? '–'}</span>
          {ev?.calibration_holdout && <>, judged on held-out days from <span className="num">{ev.calibration_holdout.start}</span> to <span className="num">{ev.calibration_holdout.end}</span> ({ev.calibration_holdout.rows.toLocaleString()} rows, all assets)</>}
          {ev?.training_period && <>, trained on <span className="num">{ev.training_period.start}</span> to <span className="num">{ev.training_period.end}</span></>}.
        </p>
      </div>

      {models.isError ? <ErrorState error={models.error} />
        : !active && models.data ? <Card><Empty>No active model. Train and activate one first.</Empty></Card>
        : evaluation.isError ? <ErrorState error={evaluation.error} />
        : !ev ? <Skeleton className="h-64" />
        : (
          <div className="space-y-5">
            <div className="grid gap-5 xl:grid-cols-[400px_minmax(0,1fr)]">
              <Card title="Reliability rule" info={TERMS.reliability} description="When the model fails it, every decision is No trade."><ReliabilityRule ev={ev} /></Card>
              <Card title="Probability quality" nature="model_estimate" description="Held-out metrics for each calibration method; the model uses the one marked." flush>
                <MetricsTable ev={ev} />
              </Card>
            </div>

            <Card title="Reliability diagrams" nature="model_estimate"
              description="Observed frequency against forecast probability for each outcome, on the held-out days. Points on the diagonal are perfectly calibrated; bins with few days are noisy.">
              <Legend items={RELIABILITY_LEGEND} className="mb-4" />
              <div className="grid gap-5 lg:grid-cols-3">
                {ev.classes.map((c) => (
                  <ReliabilityDiagram key={c} label={`${CLASS_LABEL[c] ?? c}`} before={ev.curves.before?.[c.toLowerCase()]} after={ev.curves.after?.[c.toLowerCase()]} />
                ))}
              </div>
            </Card>

            <Card title="Model comparison" nature="model_estimate" info={TERMS.climatology} description="Logistic regression vs XGBoost vs climatology, each with its chosen calibration." flush>
              {evalsLoading ? <div className="p-5"><Skeleton className="h-32" /></div> : <Comparison evals={evals} active={active?.version} />}
            </Card>

            <div className="grid grid-cols-[minmax(0,1fr)] items-start gap-5 lg:grid-cols-2">
              <Card title="Feature importance" nature="model_estimate" description="Which inputs each model leans on most.">
                {evalsLoading ? <Skeleton className="h-64" /> : <FeatureImportance evals={evals} />}
              </Card>
              <Card title="Confusion matrix" nature="model_estimate" description={`${METHOD_LABEL[ev.calibration_method ?? 'none']} forecasts on the held-out days.`}>
                <ConfusionMatrix ev={ev} />
              </Card>
            </div>

            <Card title="Coverage and abstention" nature="model_estimate" info={TERMS.coverage} description="What declining to forecast buys, and why the model declined.">
              <div className="grid grid-cols-[minmax(0,1fr)] items-start gap-8 lg:grid-cols-2">
                {ev.coverage_curve.length ? <CoverageChart points={ev.coverage_curve} /> : <Empty>No coverage curve stored.</Empty>}
                <div>
                  <p className="eyebrow mb-3">Reasons for abstaining (share of held-out days)</p>
                  <ul className="space-y-2.5">
                    {Object.entries(ev.abstention_reasons).sort((a, b) => b[1] - a[1]).map(([code, share], i) => (
                      <li key={code} className="grid grid-cols-[minmax(0,190px)_1fr_44px] items-center gap-3 text-xs" title={ABSTAIN_REASONS[code]}>
                        <span className="truncate text-text-muted">{codeTitle(code)}</span>
                        <span className="h-1.5 overflow-hidden rounded-full bg-surface-2" aria-hidden="true">
                          <span className="block h-full animate-grow-x rounded-full bg-neutral" style={{ width: `${share * 100}%`, animationDelay: `${i * 50}ms` }} />
                        </span>
                        <span className="num text-right">{pct(share, 0)}</span>
                      </li>
                    ))}
                  </ul>
                  {ev.abstention_share !== null && ev.abstention_share !== undefined && (
                    <p className="mt-3 text-xs text-text-faint">Overall {pct(ev.abstention_share, 0)} of held-out days abstain; a day can have several reasons.</p>
                  )}
                </div>
              </div>
            </Card>
          </div>
        )}

      <Card title="All model versions" description="Every registered version, with the development split it was judged on: validation for the uncalibrated base models, the calibration holdout for calibrated ones." flush>
        {models.isError ? <div className="p-5"><ErrorState error={models.error} /></div>
          : !models.data ? <div className="p-5"><Skeleton className="h-32" /></div>
          : (
            <Table minWidth={900} label="Model versions">
              <THead>
                <Th first>Version</Th><Th>Model</Th><Th>Calibration</Th><Th>Judged on</Th>
                <Th numeric>Log loss</Th><Th numeric>Skill</Th><Th numeric>Calib. error</Th><Th numeric>Accuracy</Th><Th className="pr-5">State</Th>
              </THead>
              <tbody>
                {models.data.map((m, i) => {
                  // the development split each version was judged on (the test split is shown in the comparison)
                  const split = m.metrics.calib ? 'calib' : m.metrics.val ? 'val' : '–'
                  const mm: Record<string, number> = m.metrics[split] ?? {}
                  return (
                    <Tr key={m.version} index={i}>
                      <Td first className="num">{m.version}</Td>
                      <Td>{TYPE_LABEL[m.model_type] ?? m.model_type}</Td>
                      <Td className="text-text-muted">{METHOD_LABEL[m.calibration_method ?? 'none']}</Td>
                      <Td className="text-text-muted">{split === 'calib' ? 'Calibration holdout' : split === 'val' ? 'Validation' : split}</Td>
                      <Td numeric>{num(mm.log_loss, 4)}</Td>
                      <Td numeric>{num(mm.log_loss_skill, 4)}</Td>
                      <Td numeric>{num(mm.ece, 4)}</Td>
                      <Td numeric>{num(mm.accuracy, 3)}</Td>
                      <Td className="pr-5">
                        <span className="flex gap-1.5">
                          {m.is_active && <Badge tone="accent">ACTIVE</Badge>}
                          <ReliabilityBadge reliable={m.is_reliable} />
                        </span>
                      </Td>
                    </Tr>
                  )
                })}
              </tbody>
            </Table>
          )}
      </Card>
    </Page>
  )
}

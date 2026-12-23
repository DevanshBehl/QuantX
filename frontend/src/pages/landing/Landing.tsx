import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'

import { Mark } from '../../components/layout/Sidebar'
import { Badge, CategoryBadge, DecisionBadge, StatusBadge } from '../../components/ui/Badges'
import { Icon, type IconName } from '../../components/ui/Icon'
import { ProbabilityBar } from '../../components/ui/ProbabilityBar'
import { APP, PAGES } from '../registry'

/**
 * Public landing page (design.md §5). Every number in the product preview is illustrative and
 * labelled so; nothing here claims performance, live data or execution.
 */

const NAV = [
  { id: 'platform', label: 'Platform' },
  { id: 'methodology', label: 'Methodology' },
  { id: 'research', label: 'Research' },
]

const CAPABILITIES: { icon: IconName; title: string; text: string }[] = [
  { icon: 'surveillance', title: 'Detect unusual activity',
    text: 'Identify statistically abnormal price-volume behaviour using robust rolling statistics, rule-based patterns and Isolation Forest. Explain the evidence behind each alert.' },
  { icon: 'predictions', title: 'Estimate market direction',
    text: 'Compare Logistic Regression and XGBoost to estimate UP, DOWN and SIDEWAYS probabilities over a defined prediction horizon.' },
  { icon: 'check', title: 'Evaluate probability quality',
    text: 'Inspect calibration, Brier score, log loss, ECE and reliability curves. Abstain when reliability or data quality is insufficient.' },
  { icon: 'backtesting', title: 'Evaluate decisions under risk',
    text: 'Translate estimates into cost-aware simulated decisions and evaluate them with a leakage-conscious, next-bar backtesting process.' },
]

const PIPELINE = [
  'Historical OHLCV', 'Data validation & snapshots', 'Feature engineering', 'Anomaly detection + prediction',
  'Probability calibration', 'Decision & risk controls', 'Historical backtesting',
]

const METHOD_POINTS = [
  'Features use only information available at the relevant historical time.',
  'Chronological train / validation / calibration / test separation.',
  'A purge and embargo gap between adjacent splits.',
  'Walk-forward out-of-sample predictions for backtesting.',
  'Next-bar execution and transaction costs.',
  'Model and data snapshot metadata for reproducibility.',
]

const PRINCIPLES = [
  { title: 'Calibrated probabilities', text: 'Evaluate whether predicted probabilities correspond to observed frequencies.' },
  { title: 'Explicit abstention', text: 'The system can return NO TRADE when signals are weak, model reliability fails or data quality is insufficient.' },
  { title: 'Leakage-conscious evaluation', text: 'Chronological splits, purging / embargo and next-bar execution reduce common backtesting errors.' },
  { title: 'Evidence-led anomaly alerts', text: 'An OHLCV anomaly is not proof of manipulation.' },
]

const LIMITATION =
  'QUANTX uses historical OHLCV data. Price-volume patterns can arise from legitimate events and cannot establish intent. ' +
  'The platform does not detect order-book or participant-level behaviours such as spoofing, layering or wash trading.'

function Eyebrow({ children }: { children: string }) {
  return <p className="text-[11px] font-semibold tracking-[0.14em] text-accent">{children}</p>
}

/** A static composition of real UI components with illustrative values (labelled). */
function Preview() {
  const rows = [
    { s: 'AAA', p: { up: 0.38, sideways: 0.41, down: 0.21 }, d: 'NO_TRADE' as const, c: 'LOW' as const, score: 12 },
    { s: 'BBB', p: { up: 0.29, sideways: 0.48, down: 0.23 }, d: 'NO_TRADE' as const, c: 'HIGH' as const, score: 71 },
    { s: 'CCC', p: { up: 0.33, sideways: 0.36, down: 0.31 }, d: 'HOLD' as const, c: 'MODERATE' as const, score: 44 },
  ]
  return (
    <figure className="relative min-w-0 rounded-xl border border-border bg-surface p-4 shadow-[0_30px_80px_-40px_rgba(0,0,0,0.9)]" aria-label="Illustrative preview of the research workspace">
      <div className="mb-3 flex items-center justify-between">
        <div className="flex items-center gap-2 text-xs text-text-muted"><Icon name="scanner" /> Market Scanner</div>
        <Badge tone="neutral">ILLUSTRATIVE</Badge>
      </div>
      <div className="overflow-x-auto">
      <table className="w-full min-w-[420px] text-[12px]">
        <thead className="text-left text-[10px] text-text-faint">
          <tr className="border-b border-border"><th className="py-1.5 font-medium">Asset</th><th className="py-1.5 font-medium">P(UP / SIDE / DOWN)</th><th className="py-1.5 font-medium">Decision</th><th className="py-1.5 font-medium">Anomaly</th></tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.s} className="border-b border-border/60">
              <td className="py-2 font-medium">{r.s}</td>
              <td className="py-2"><ProbabilityBar p={r.p} compact /></td>
              <td className="py-2"><DecisionBadge decision={r.d} /></td>
              <td className="py-2"><CategoryBadge category={r.c} /></td>
            </tr>
          ))}
        </tbody>
      </table>
      </div>
      <div className="mt-3 grid gap-3 sm:grid-cols-2">
        <div className="rounded-lg border border-border bg-bg/60 p-3">
          <p className="eyebrow">Anomaly evidence · BBB</p>
          <ul className="mt-2 space-y-1 text-[11px] text-text-muted">
            <li className="flex justify-between"><span>Volume z-score</span><span className="num text-warning">+4.1</span></li>
            <li className="flex justify-between"><span>Rules fired</span><span className="num">R2 R6</span></li>
            <li className="flex justify-between"><span>Isolation Forest percentile</span><span className="num">98.7%</span></li>
          </ul>
          <p className="mt-2 text-[10px] text-text-faint">Not proof of manipulation.</p>
        </div>
        <div className="rounded-lg border border-border bg-bg/60 p-3">
          <p className="eyebrow">Decision · AAA</p>
          <div className="mt-2 flex flex-wrap gap-1.5"><DecisionBadge decision="NO_TRADE" /><StatusBadge status="UNRELIABLE" /></div>
          <p className="mt-2 text-[11px] text-text-muted">The engine abstained: the model has not passed the reliability rule.</p>
        </div>
      </div>
      <figcaption className="mt-3 text-[10px] text-text-faint">Interface preview with illustrative values: not real data, results or recommendations.</figcaption>
    </figure>
  )
}

export function Landing() {
  const [menu, setMenu] = useState(false)
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === 'Escape' && setMenu(false)
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [])

  return (
    <div className="h-full overflow-y-auto overflow-x-hidden scroll-smooth bg-bg motion-reduce:scroll-auto">
      <header className="sticky top-0 z-20 border-b border-border bg-bg/90 backdrop-blur">
        <nav aria-label="Site" className="mx-auto flex h-14 max-w-6xl items-center justify-between px-5">
          <Link to="/" className="flex items-center gap-2.5" aria-label="QUANTX home">
            <Mark className="size-6 text-accent" />
            <span className="text-[15px] font-semibold tracking-[0.18em]">QUANTX</span>
          </Link>
          <div className="hidden items-center gap-6 md:flex">
            {NAV.map((n) => <a key={n.id} href={`#${n.id}`} className="text-[13px] text-text-muted hover:text-text">{n.label}</a>)}
            <Link to={APP} className="rounded-[6px] bg-accent px-3 py-1.5 text-[13px] font-medium text-bg hover:bg-accent/90">Open Research Terminal</Link>
          </div>
          <button type="button" className="text-text-muted md:hidden" aria-expanded={menu} aria-controls="mobile-menu" onClick={() => setMenu(!menu)}>
            <span className="sr-only">{menu ? 'Close menu' : 'Open menu'}</span>
            <Icon name={menu ? 'cross' : 'scanner'} className="size-5" />
          </button>
        </nav>
        {menu && (
          <div id="mobile-menu" className="border-t border-border px-5 py-3 md:hidden">
            {NAV.map((n) => <a key={n.id} href={`#${n.id}`} onClick={() => setMenu(false)} className="block py-2 text-sm text-text-muted">{n.label}</a>)}
            <Link to={APP} className="mt-2 block rounded-[6px] bg-accent px-3 py-2 text-center text-sm font-medium text-bg">Open Research Terminal</Link>
          </div>
        )}
      </header>

      <main>
        {/* hero */}
        <section className="relative overflow-hidden border-b border-border">
          <div aria-hidden="true" className="pointer-events-none absolute inset-0 bg-[linear-gradient(to_right,#283137_1px,transparent_1px),linear-gradient(to_bottom,#283137_1px,transparent_1px)] bg-[size:64px_64px] opacity-[0.18] [mask-image:radial-gradient(ellipse_at_top,black,transparent_70%)]" />
          <div className="relative mx-auto grid max-w-6xl grid-cols-[minmax(0,1fr)] items-center gap-12 px-5 py-20 lg:grid-cols-[1.05fr_1fr] lg:py-28">
            <div className="min-w-0">
              <Eyebrow>QUANTITATIVE RESEARCH & MARKET INTELLIGENCE</Eyebrow>
              <h1 className="mt-4 text-4xl font-semibold leading-[1.1] tracking-tight md:text-5xl">
                See the signals. Understand the probabilities. Test the strategy.
              </h1>
              <p className="mt-5 max-w-xl text-[15px] leading-relaxed text-text-muted">
                QUANTX brings market anomaly detection, calibrated price-direction probabilities, explainable trading decisions and
                rigorous historical backtesting into one research environment.
              </p>
              <div className="mt-8 flex flex-wrap gap-3">
                <Link to={APP} className="rounded-[6px] bg-accent px-4 py-2.5 text-sm font-medium text-bg hover:bg-accent/90">Explore the Research Platform</Link>
                <a href="#methodology" className="rounded-[6px] border border-border-strong px-4 py-2.5 text-sm text-text hover:bg-surface-2">Explore the Methodology</a>
              </div>
              <p className="mt-6 text-xs text-text-faint">Historical daily market data · Model estimates clearly identified · Simulated trading only</p>
            </div>
            <Preview />
          </div>
        </section>

        {/* capabilities */}
        <section id="platform" className="scroll-mt-14 border-b border-border">
          <div className="mx-auto max-w-6xl px-5 py-20">
            <Eyebrow>RESEARCH WORKFLOW</Eyebrow>
            <h2 className="mt-3 max-w-2xl text-3xl font-semibold tracking-tight">One connected workflow. Multiple layers of market analysis.</h2>
            <div className="mt-10 grid gap-px overflow-hidden rounded-lg border border-border bg-border sm:grid-cols-2 lg:grid-cols-4">
              {CAPABILITIES.map((c) => (
                <div key={c.title} className="bg-surface p-6">
                  <Icon name={c.icon} className="size-5 text-accent" />
                  <h3 className="mt-4 text-[15px] font-semibold">{c.title}</h3>
                  <p className="mt-2 text-[13px] leading-relaxed text-text-muted">{c.text}</p>
                </div>
              ))}
            </div>
          </div>
        </section>

        {/* workspaces */}
        <section className="border-b border-border">
          <div className="mx-auto max-w-6xl px-5 py-20">
            <h2 className="max-w-2xl text-3xl font-semibold tracking-tight">From market-wide screening to asset-level investigation.</h2>
            <p className="mt-3 max-w-2xl text-[15px] text-text-muted">Eight connected workspaces, each focused on one analytical question.</p>
            <ol className="mt-10 grid gap-x-10 gap-y-6 sm:grid-cols-2 lg:grid-cols-4">
              {PAGES.map((p, i) => (
                <li key={p.route} className="border-t border-border pt-4">
                  <p className="num text-[11px] text-text-faint">{String(i + 1).padStart(2, '0')}</p>
                  <Link to={p.path} className="mt-1 flex items-center gap-2 text-[15px] font-medium hover:text-accent"><Icon name={p.icon} className="text-text-faint" />{p.title}</Link>
                  <p className="mt-1.5 text-[13px] leading-relaxed text-text-muted">{p.subtitle}</p>
                </li>
              ))}
            </ol>
          </div>
        </section>

        {/* methodology */}
        <section id="methodology" className="scroll-mt-14 border-b border-border">
          <div className="mx-auto max-w-6xl px-5 py-20">
            <Eyebrow>METHODOLOGY</Eyebrow>
            <h2 className="mt-3 text-3xl font-semibold tracking-tight">A transparent analytical pipeline.</h2>
            <ol className="mt-10 flex flex-col gap-2 lg:flex-row lg:items-stretch" aria-label="Pipeline">
              {PIPELINE.map((step, i) => (
                <li key={step} className="flex items-center gap-2 lg:flex-1">
                  <span className="flex h-full w-full items-center rounded-md border border-border bg-surface px-3 py-3 text-[13px]">
                    <span className="num mr-2 text-[11px] text-text-faint">{i + 1}</span>{step}
                  </span>
                  {i < PIPELINE.length - 1 && <Icon name="expand" className="hidden size-3.5 shrink-0 text-text-faint lg:block" />}
                </li>
              ))}
            </ol>
            <div className="mt-10 grid gap-10 lg:grid-cols-2">
              <ul className="space-y-3">
                {METHOD_POINTS.map((m) => (
                  <li key={m} className="flex gap-2.5 text-[14px] text-text-muted"><Icon name="check" className="mt-0.5 text-accent" />{m}</li>
                ))}
              </ul>
              <p className="text-[15px] leading-relaxed text-text-muted">
                QUANTX does not assume that a model predicts the market. It measures how uncertain each estimate is, refuses to act
                when that uncertainty is too high, and tests on data the models never saw whether the estimates would have had any
                economic value after costs. A neutral or negative result is reported as a result.
              </p>
            </div>
          </div>
        </section>

        {/* integrity */}
        <section id="research" className="scroll-mt-14 border-b border-border bg-surface">
          <div className="mx-auto max-w-6xl px-5 py-20">
            <Eyebrow>RESEARCH INTEGRITY</Eyebrow>
            <h2 className="mt-3 text-3xl font-semibold tracking-tight">Designed to measure uncertainty—not hide it.</h2>
            <div className="mt-10 grid gap-6 sm:grid-cols-2 lg:grid-cols-4">
              {PRINCIPLES.map((p) => (
                <div key={p.title}>
                  <h3 className="text-[15px] font-semibold">{p.title}</h3>
                  <p className="mt-2 text-[13px] leading-relaxed text-text-muted">{p.text}</p>
                </div>
              ))}
            </div>
            <p role="note" className="mt-10 flex gap-3 rounded-lg border border-warning/30 bg-warning/5 p-4 text-[13px] leading-relaxed text-text-muted">
              <Icon name="info" className="mt-0.5 text-warning" />{LIMITATION}
            </p>
          </div>
        </section>

        {/* closing */}
        <section>
          <div className="mx-auto max-w-6xl px-5 py-24 text-center">
            <h2 className="text-3xl font-semibold tracking-tight">Research the signal. Validate the decision.</h2>
            <p className="mx-auto mt-4 max-w-xl text-[15px] text-text-muted">
              Explore a connected environment for market surveillance, probabilistic research and historical strategy evaluation.
            </p>
            <Link to={APP} className="mt-8 inline-block rounded-[6px] bg-accent px-5 py-2.5 text-sm font-medium text-bg hover:bg-accent/90">Open QUANTX</Link>
            <p className="mt-4 text-xs text-text-faint">Research environment · Historical data · No real-money execution</p>
          </div>
        </section>
      </main>

      <footer className="border-t border-border">
        <div className="mx-auto grid max-w-6xl gap-8 px-5 py-10 text-[13px] md:grid-cols-[1fr_auto_auto]">
          <div>
            <div className="flex items-center gap-2"><Mark className="size-5 text-accent" /><span className="font-semibold tracking-[0.18em]">QUANTX</span></div>
            <p className="mt-2 max-w-sm text-text-faint">AI-powered market intelligence and probabilistic trading research: anomaly detection, calibrated forecasts and historical backtesting.</p>
          </div>
          <div>
            <p className="eyebrow">Platform</p>
            <ul className="mt-2 space-y-1.5">
              {PAGES.slice(0, 4).map((p) => <li key={p.route}><Link to={p.path} className="text-text-muted hover:text-text">{p.title}</Link></li>)}
            </ul>
          </div>
          <div>
            <p className="eyebrow">Research</p>
            <ul className="mt-2 space-y-1.5">
              {PAGES.slice(4).map((p) => <li key={p.route}><Link to={p.path} className="text-text-muted hover:text-text">{p.title}</Link></li>)}
              <li><a href="#methodology" className="text-text-muted hover:text-text">Methodology</a></li>
            </ul>
          </div>
        </div>
        <p role="note" className="mx-auto max-w-6xl border-t border-border px-5 py-5 text-xs text-text-faint">
          QUANTX is an educational and research platform. It uses historical market data and simulated trading results. It does not
          provide investment advice, execute real-money trades or guarantee future performance.
        </p>
      </footer>
    </div>
  )
}

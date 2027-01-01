import { type ReactNode, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'

import { Mark } from '../../components/layout/Sidebar'
import { Badge, CategoryBadge, DecisionBadge, StatusBadge } from '../../components/ui/Badges'
import { Icon, type IconName } from '../../components/ui/Icon'
import { CountUp, Reveal } from '../../components/ui/Motion'
import { ProbabilityBar } from '../../components/ui/ProbabilityBar'
import { followPointer } from '../../lib/motion'
import { APP, PAGES } from '../registry'

/**
 * The public landing page (design.md §5): what QUANTX is, why it was built, how it works, what it
 * found, and its limits. Every number in the product preview is illustrative and labelled so;
 * the findings are the project's real, reported results.
 */

const NAV = [
  { id: 'motivation', label: 'Motivation' },
  { id: 'platform', label: 'Platform' },
  { id: 'methodology', label: 'Methodology' },
  { id: 'findings', label: 'Findings' },
  { id: 'research', label: 'Integrity' },
]

const PROBLEMS: { icon: IconName; title: string; text: string }[] = [
  { icon: 'predictions', title: 'Forecasts are shown as certainties',
    text: 'Most market tools show a prediction without saying how often predictions like it come true. A 60% that is really 45% is worse than no forecast at all.' },
  { icon: 'surveillance', title: 'Unusual trading is easy to miss, and easy to misread',
    text: 'Pump-and-dump schemes and retail frenzies leave traces in price and volume. So do earnings, index changes and market shocks. Telling them apart needs evidence, not a label.' },
  { icon: 'backtesting', title: 'Backtests flatter strategies',
    text: 'Look-ahead leaks, missing costs and hand-picked periods make strategies look better than they are. The usual result is a backtest nobody can reproduce.' },
]

const FACTS: { value: number; suffix?: string; label: string; thousands?: boolean }[] = [
  { value: 26, label: 'assets: index funds, US stocks and crypto' },
  { value: 108126, label: 'validated daily price bars', thousands: true },
  { value: 17, suffix: ' years', label: 'of daily history, 2010–2026' },
  { value: 32, label: 'model inputs built without look-ahead' },
  { value: 30, label: 'API endpoints behind 9 workspaces' },
  { value: 468, label: 'automated tests, plus real-browser checks' },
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

const MODULES = [
  { id: 'A', title: 'Market data', text: 'Daily prices from a free provider, cleaned, validated and frozen in hashed snapshots.' },
  { id: 'B', title: 'Anomaly detection', text: 'A 0–100 score from statistics, six pattern rules and an Isolation Forest, explained in words.' },
  { id: 'C', title: 'Direction prediction', text: 'Logistic regression and XGBoost estimate up / sideways / down over five trading days.' },
  { id: 'D', title: 'Calibration and abstention', text: 'Probabilities are calibrated, tested for reliability, and withheld when they cannot be trusted.' },
  { id: 'E', title: 'Decision engine', text: 'Buy, sell, hold or no trade, from probabilities, expected return after costs and risk.' },
  { id: 'F', title: 'Risk management', text: 'Stops, targets, position sizes and exposure limits, computed without the model.' },
  { id: 'G', title: 'Backtesting', text: 'Next-day execution, costs, walk-forward forecasts and statistics that check for luck.' },
  { id: 'H', title: 'Research dashboard', text: 'Nine workspaces that label every number as historical, estimated or simulated.' },
]

const PIPELINE: { step: string; text: string }[] = [
  { step: 'Historical OHLCV', text: 'Daily open, high, low, close and volume' },
  { step: 'Validation & snapshots', text: 'Cleaned, checked and frozen with a hash' },
  { step: 'Feature engineering', text: '32 inputs from data known at each close' },
  { step: 'Detection + prediction', text: 'Anomaly score and direction probabilities' },
  { step: 'Calibration', text: 'Probabilities tested against what happened' },
  { step: 'Decision & risk', text: 'Cost-aware decisions with stops and sizing' },
  { step: 'Backtesting', text: 'Out-of-sample simulation against buy-and-hold' },
]

const METHOD_POINTS = [
  'Features use only information available at the relevant historical time.',
  'Chronological train / validation / calibration / test separation.',
  'A purge and embargo gap between adjacent splits.',
  'Walk-forward out-of-sample predictions for backtesting.',
  'Next-bar execution and transaction costs.',
  'Model and data snapshot metadata for reproducibility.',
]

const FINDINGS: { metric: string; label: string; text: string }[] = [
  { metric: '94%', label: 'of injected pump-and-dumps detected', text: 'At only 0.47 false alerts per asset-year on real data. Its most extreme real alerts were the 2021 meme-stock episodes and genuine news, none with a finding of manipulation.' },
  { metric: '1.3%', label: 'better than the base rates', text: 'On the locked test years (2022–2026) the best model beats always forecasting the historical frequencies, with a calibration error of 0.013. A real edge, but a tiny one.' },
  { metric: '0', label: 'trades, by design', text: 'The models still fail the full reliability rule, so the system refuses to trade. With that safeguard switched off, the signals return +0.1% over 4.5 years, against +94% for buying and holding.' },
]

const PRINCIPLES = [
  { title: 'Calibrated probabilities', text: 'Evaluate whether predicted probabilities correspond to observed frequencies.' },
  { title: 'Explicit abstention', text: 'The system can return NO TRADE when signals are weak, model reliability fails or data quality is insufficient.' },
  { title: 'Leakage-conscious evaluation', text: 'Chronological splits, purging / embargo and next-bar execution reduce common backtesting errors.' },
  { title: 'Evidence-led anomaly alerts', text: 'An OHLCV anomaly is not proof of manipulation.' },
]

const STACK = ['Python', 'FastAPI', 'pandas', 'scikit-learn', 'XGBoost', 'SQLite', 'React', 'TypeScript', 'Tailwind CSS', 'Lightweight Charts', 'Recharts']

const LIMITATION =
  'QUANTX uses historical OHLCV data. Price-volume patterns can arise from legitimate events and cannot establish intent. ' +
  'The platform does not detect order-book or participant-level behaviours such as spoofing, layering or wash trading.'

function Section({ id, title, lead, children }: { id?: string; title: string; lead?: string; children: ReactNode }) {
  return (
    <section id={id} className="scroll-mt-16 border-t border-border">
      <div className="mx-auto max-w-6xl px-5 py-24 md:py-32">
        <Reveal>
          <h2 className="max-w-4xl text-4xl font-semibold leading-[1.08] tracking-[-0.03em] md:text-[3.25rem]">{title}</h2>
          {lead && <p className="mt-6 max-w-2xl text-base leading-relaxed text-text-muted">{lead}</p>}
        </Reveal>
        {children}
      </div>
    </section>
  )
}

/** Words that come into focus one after another (the heading carries the sentence as its label). */
function Words({ text }: { text: string }) {
  return text.split(' ').map((w, i) => (
    <span key={i} aria-hidden="true">{i > 0 && ' '}<span className="inline-block animate-word" style={{ animationDelay: `${i * 70}ms` }}>{w}</span></span>
  ))
}

/** A made-up run of candles, without prices or dates: behind the headline and in the preview. */
const CANDLES = Array.from({ length: 72 }, (_, i) => {
  const level = (x: number) => 150 - x * 1.1 + 34 * Math.sin(x / 7) + 16 * Math.sin(x / 2.3) + 8 * Math.sin(x * 1.9)
  const [open, close] = [level(i), level(i + 1)]
  return { x: i * 20 + 6, top: Math.min(open, close), h: Math.max(Math.abs(open - close), 3), wick: 8 + 7 * Math.abs(Math.sin(i * 2.7)), up: close < open }
})
function Candles() {
  return (
    <svg viewBox="0 0 1440 240" preserveAspectRatio="xMidYMax slice" aria-hidden="true"
      className="pointer-events-none absolute inset-x-0 top-24 h-[420px] w-full opacity-45 [mask-image:radial-gradient(ellipse_at_center,transparent_22%,#000_75%)]">
      {CANDLES.map((c, i) => (
        <g key={c.x} className="animate-grow-y" style={{ animationDelay: `${300 + i * 16}ms` }} stroke="#fff" fill={c.up ? '#fff' : '#000'}>
          <path d={`M${c.x + 4} ${c.top - c.wick}v${c.h + c.wick * 2}`} />
          <rect x={c.x} y={c.top} width="8" height={c.h} />
        </g>
      ))}
    </svg>
  )
}

/** A static composition of real UI components with illustrative values (labelled). */
function Preview() {
  const rows = [
    { s: 'AAA', p: { up: 0.38, sideways: 0.41, down: 0.21 }, d: 'NO_TRADE' as const, c: 'LOW' as const },
    { s: 'BBB', p: { up: 0.29, sideways: 0.48, down: 0.23 }, d: 'NO_TRADE' as const, c: 'HIGH' as const },
    { s: 'CCC', p: { up: 0.33, sideways: 0.36, down: 0.31 }, d: 'HOLD' as const, c: 'MODERATE' as const },
  ]
  return (
    <div>
      <figure onPointerMove={followPointer} className="panel relative min-w-0 rounded-xl p-5 shadow-[0_-40px_120px_-40px_rgb(255_255_255/0.14)] md:p-6" aria-label="Illustrative preview of the research workspace">
        <div className="mb-3 flex items-center justify-between">
          <div className="flex items-center gap-2 text-xs text-text-muted"><Icon name="scanner" /> Market Scanner</div>
          <Badge tone="outline">ILLUSTRATIVE</Badge>
        </div>
        <div className="grid gap-5 lg:grid-cols-[minmax(0,1.7fr)_minmax(0,1fr)]">
        <div className="overflow-x-auto">
          <table className="w-full min-w-[440px] text-[13px]">
            <thead className="text-left text-xs text-text-faint">
              <tr className="border-b border-border"><th className="py-1.5 font-medium">Asset</th><th className="py-1.5 font-medium">Direction probabilities</th><th className="py-1.5 font-medium">Decision</th><th className="py-1.5 font-medium">Anomaly</th></tr>
            </thead>
            <tbody>
              {rows.map((r) => (
                <tr key={r.s} className="border-b border-border/60">
                  <td className="py-3 font-medium">{r.s}</td>
                  <td className="py-2"><ProbabilityBar p={r.p} compact /></td>
                  <td className="py-2"><DecisionBadge decision={r.d} /></td>
                  <td className="py-2"><CategoryBadge category={r.c} /></td>
                </tr>
              ))}
            </tbody>
          </table>
          <svg viewBox="0 0 800 150" preserveAspectRatio="none" className="mt-5 h-28 w-full" role="img" aria-label="Illustrative price chart">
            {CANDLES.slice(0, 40).map((c, i) => (
              <g key={c.x} className={`animate-grow-y ${c.up ? 'fill-graph-up stroke-graph-up' : 'fill-graph-down stroke-graph-down'}`} style={{ animationDelay: `${1000 + i * 20}ms` }}>
                <path d={`M${c.x + 5} ${c.top - c.wick - 62}v${c.h + c.wick * 2}`} vectorEffect="non-scaling-stroke" />
                <rect x={c.x} y={c.top - 62} width="10" height={c.h} stroke="none" />
              </g>
            ))}
          </svg>
        </div>
        <div className="grid content-start gap-3 sm:grid-cols-2 lg:grid-cols-1">
          <div className="rounded-lg border border-border p-3">
            <p className="eyebrow">Anomaly evidence · BBB</p>
            <ul className="mt-2 space-y-1 text-[11px] text-text-muted">
              <li className="flex justify-between gap-2"><span>Volume (z-score)</span><span className="num font-semibold text-white">+4.1</span></li>
              <li className="flex justify-between gap-2"><span>Rules triggered</span><span>Volume spike</span></li>
              <li className="flex justify-between gap-2"><span>Isolation Forest rank</span><span className="num">98.7%</span></li>
            </ul>
            <p className="mt-2 text-[10px] text-text-faint">Not proof of manipulation.</p>
          </div>
          <div className="rounded-lg border border-border p-3">
            <p className="eyebrow">Decision · AAA</p>
            <div className="mt-2 flex flex-wrap gap-1.5"><DecisionBadge decision="NO_TRADE" /><StatusBadge status="UNRELIABLE" /></div>
            <p className="mt-2 text-[11px] text-text-muted">The engine abstained: the model has not passed the reliability rule.</p>
          </div>
        </div>
        </div>
        <figcaption className="mt-3 text-[10px] text-text-faint">Interface preview with illustrative values: not real data, results or recommendations.</figcaption>
      </figure>
    </div>
  )
}

/** The seven steps, lit one after another along a line. */
function Pipeline() {
  return (
    <ol aria-label="Pipeline" className="mt-16 grid gap-x-4 gap-y-8 sm:grid-cols-2 md:grid-cols-7">
      {PIPELINE.map((p, i) => (
        <li key={p.step}>
          <Reveal delay={i * 120}>
            <span aria-hidden="true" className="block h-px bg-white animate-grow-x" style={{ animationDelay: `${i * 120}ms` }} />
            <p className="num mt-4 text-2xl font-semibold text-text-faint">{i + 1}</p>
            <p className="mt-2 text-[14px] font-semibold">{p.step}</p>
            <p className="mt-1.5 text-xs leading-relaxed text-text-muted">{p.text}</p>
          </Reveal>
        </li>
      ))}
    </ol>
  )
}

const HEADLINE = 'See the signals. Understand the probabilities. Test the strategy.'
const PRIMARY = 'inline-flex items-center gap-2 rounded-full bg-white font-medium text-black hover:bg-white/85 active:scale-[0.97]'

export function Landing() {
  const [menu, setMenu] = useState(false)
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === 'Escape' && setMenu(false)
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [])

  return (
    <div className="h-full overflow-y-auto overflow-x-hidden scroll-smooth bg-bg motion-reduce:scroll-auto">
      <header className="sticky top-0 z-20 border-b border-border bg-black/75 backdrop-blur-md">
        <nav aria-label="Site" className="mx-auto flex h-16 max-w-6xl items-center justify-between px-5">
          <Link to="/" className="flex items-center gap-2.5" aria-label="QUANTX home">
            <Mark className="size-7" />
            <span className="text-base font-semibold tracking-[0.02em]">QUANTX</span>
          </Link>
          <div className="hidden items-center gap-1 md:flex">
            {NAV.map((n) => <a key={n.id} href={`#${n.id}`} className="rounded-full px-3.5 py-1.5 text-[13px] text-text-muted hover:bg-surface-2 hover:text-text">{n.label}</a>)}
            <Link to={APP} className={`${PRIMARY} ml-3 px-4 py-2 text-[13px]`}>Open Research Terminal</Link>
          </div>
          <button type="button" className="rounded-md p-1.5 text-text-muted hover:bg-surface-2 md:hidden" aria-expanded={menu} aria-controls="mobile-menu" onClick={() => setMenu(!menu)}>
            <span className="sr-only">{menu ? 'Close menu' : 'Open menu'}</span>
            <Icon name={menu ? 'cross' : 'scanner'} className="size-5" />
          </button>
        </nav>
        {menu && (
          <div id="mobile-menu" className="border-t border-border bg-black px-5 py-3 animate-pop md:hidden">
            {NAV.map((n) => <a key={n.id} href={`#${n.id}`} onClick={() => setMenu(false)} className="block py-2 text-sm text-text-muted">{n.label}</a>)}
            <Link to={APP} className={`${PRIMARY} mt-2 w-full justify-center px-3 py-2 text-sm`}>Open Research Terminal</Link>
          </div>
        )}
      </header>

      <main>
        {/* hero */}
        <section className="relative overflow-hidden">
          <Candles />
          <div className="relative mx-auto max-w-6xl px-5 pb-24 pt-20 text-center md:pt-28">
            <h1 aria-label={HEADLINE} className="mx-auto max-w-4xl text-[2.75rem] font-semibold leading-[1.02] tracking-[-0.04em] md:text-7xl">
              <Words text={HEADLINE} />
            </h1>
            <div className="animate-rise" style={{ animationDelay: '650ms' }}>
              <p className="mx-auto mt-7 max-w-2xl text-[17px] leading-relaxed text-text-muted">
                QUANTX brings market anomaly detection, calibrated price-direction probabilities, explainable trading decisions and
                rigorous historical backtesting into one research environment.
              </p>
              <div className="mt-9 flex flex-wrap justify-center gap-3">
                <Link to={APP} className={`${PRIMARY} group px-6 py-3 text-sm`}>
                  Explore the Research Platform
                  <Icon name="arrow" className="size-4 transition-transform duration-300 group-hover:translate-x-1" />
                </Link>
                <a href="#methodology" className="rounded-full border border-border-strong bg-black px-6 py-3 text-sm text-text hover:border-white">Explore the Methodology</a>
              </div>
              <p className="mt-7 text-xs text-text-faint">Historical daily market data · Model estimates clearly identified · Simulated trading only</p>
            </div>
            <div className="mt-16 text-left animate-rise" style={{ animationDelay: '850ms' }}><Preview /></div>
          </div>
        </section>

        {/* motivation */}
        <Section id="motivation" title="Market tools rarely say how much to trust them."
          lead="QUANTX started from a simple question: what would a market research tool look like if it were honest about uncertainty? Three problems shaped the answer.">
          <div className="mt-16 border-b border-border">
            {PROBLEMS.map((p) => (
              <Reveal key={p.title} className="grid gap-x-10 gap-y-3 border-t border-border py-8 md:grid-cols-2">
                <h3 className="flex items-start gap-4 text-xl font-semibold tracking-[-0.01em]"><Icon name={p.icon} className="mt-1 size-5 text-text-faint" />{p.title}</h3>
                <p className="text-[15px] leading-relaxed text-text-muted">{p.text}</p>
              </Reveal>
            ))}
          </div>
          <Reveal className="mt-16">
            <p className="max-w-4xl text-2xl leading-snug tracking-[-0.01em] text-text-faint md:text-[1.75rem]">
              A research environment that <strong className="font-semibold text-white">measures</strong> how reliable each estimate is, <strong className="font-semibold text-white">explains</strong> every
              alert and decision, and <strong className="font-semibold text-white">refuses to act</strong> when the evidence is weak, then tests all of it on data the models never saw.
            </p>
            <p className="mt-6 text-[13px] text-text-faint">Built as a university capstone over 14 weeks, following a written plan and design specification, with every departure recorded.</p>
          </Reveal>
        </Section>

        {/* project at a glance */}
        <Section title="Real data, real tests, nothing hidden.">
          <dl className="mt-16 grid gap-x-10 gap-y-14 sm:grid-cols-2 lg:grid-cols-3">
            {FACTS.map((f) => (
              <div key={f.label} className="flex flex-col-reverse justify-end">
                <dt className="mt-3 text-[14px] text-text-muted">{f.label}</dt>
                <dd className="num text-6xl font-semibold tracking-[-0.04em]">
                  <CountUp value={f.value} format={f.thousands ? undefined : (v) => String(Math.round(v))} />{f.suffix}
                </dd>
              </div>
            ))}
          </dl>
        </Section>

        {/* capabilities + modules */}
        <Section id="platform" title="One connected workflow. Multiple layers of market analysis.">
          <div className="mt-16 grid gap-4 sm:grid-cols-2">
            {CAPABILITIES.map((c, i) => (
              <Reveal key={c.title} delay={(i % 2) * 90}>
                <div onPointerMove={followPointer} className="panel relative flex h-full min-h-60 flex-col rounded-xl p-7">
                  <Icon name={c.icon} className="size-7" />
                  <h3 className="mt-auto pt-12 text-xl font-semibold tracking-[-0.01em]">{c.title}</h3>
                  <p className="mt-2 text-[14px] leading-relaxed text-text-muted">{c.text}</p>
                </div>
              </Reveal>
            ))}
          </div>
          <Reveal className="mt-24">
            <h3 className="text-2xl font-semibold tracking-[-0.02em]">Eight modules, one pipeline</h3>
            <p className="mt-2 text-[14px] text-text-muted">Each module has its own documentation, tests and recorded design decisions.</p>
          </Reveal>
          <div className="mt-8 grid gap-x-12 md:grid-cols-2">
            {MODULES.map((m) => (
              <Reveal key={m.id} className="flex gap-5 border-t border-border py-5">
                <span className="w-5 text-lg font-semibold text-text-faint">{m.id}</span>
                <div>
                  <p className="text-[15px] font-semibold">{m.title}</p>
                  <p className="mt-1 text-[13px] leading-relaxed text-text-muted">{m.text}</p>
                </div>
              </Reveal>
            ))}
          </div>
        </Section>

        {/* methodology */}
        <Section id="methodology" title="A transparent analytical pipeline.">
          <Pipeline />
          <div className="mt-20 grid gap-12 lg:grid-cols-2">
            <ul className="space-y-4">
              {METHOD_POINTS.map((m) => (
                <li key={m} className="flex gap-3.5 text-[15px] text-text">
                  <Icon name="check" className="mt-1 size-4 text-text-faint" />{m}
                </li>
              ))}
            </ul>
            <p className="text-[15px] leading-relaxed text-text-muted">
              QUANTX does not assume that a model predicts the market. It measures how uncertain each estimate is, refuses to act
              when that uncertainty is too high, and tests on data the models never saw whether the estimates would have had any
              economic value after costs. A neutral or negative result is reported as a result.
            </p>
          </div>
        </Section>

        {/* findings */}
        <Section id="findings" title="The detector works. The forecasts are honest about how little they know."
          lead="Results of the project's final evaluation on data the models never saw. These are research findings, not performance claims.">
          <div className="mt-16 grid gap-4 md:grid-cols-3">
            {FINDINGS.map((f, i) => (
              <Reveal key={f.label} delay={i * 90}>
                <div onPointerMove={followPointer} className="panel relative h-full rounded-xl p-7">
                  <p className="num text-7xl font-semibold tracking-[-0.05em]">{f.metric}</p>
                  <p className="mt-4 text-[15px] font-medium">{f.label}</p>
                  <p className="mt-3 text-[13px] leading-relaxed text-text-muted">{f.text}</p>
                </div>
              </Reveal>
            ))}
          </div>
        </Section>

        {/* integrity */}
        <Section id="research" title="Designed to measure uncertainty, not hide it.">
          <div className="mt-16 grid gap-x-12 gap-y-10 sm:grid-cols-2">
            {PRINCIPLES.map((p) => (
              <Reveal key={p.title}>
                <h3 className="text-xl font-semibold tracking-[-0.01em]">{p.title}</h3>
                <p className="mt-2 max-w-md text-[14px] leading-relaxed text-text-muted">{p.text}</p>
              </Reveal>
            ))}
          </div>
          <p role="note" className="mt-16 flex gap-3.5 rounded-xl border border-border-strong p-6 text-[14px] leading-relaxed text-text-muted">
            <Icon name="info" className="mt-1 size-4 text-white" />{LIMITATION}
          </p>
        </Section>

        {/* workspaces + stack */}
        <Section title="From market-wide screening to asset-level investigation." lead="Nine connected workspaces, each focused on one analytical question.">
          <ul className="mt-16 border-b border-border">
            {PAGES.map((p) => (
              <li key={p.route} className="border-t border-border">
                <Link to={p.path} className="group flex items-center gap-5 py-5 transition-[padding,background-color,color] duration-300 ease-out hover:bg-white hover:px-5 hover:text-black">
                  <Icon name={p.icon} className="size-5" />
                  <span className="w-60 shrink-0 text-lg font-semibold tracking-[-0.01em]">{p.title}</span>
                  <span className="hidden flex-1 text-[14px] text-text-muted group-hover:text-black/70 md:block">{p.subtitle}</span>
                  <Icon name="arrow" className="ml-auto size-5 opacity-40 transition-opacity group-hover:opacity-100" />
                </Link>
              </li>
            ))}
          </ul>
          <div className="mt-14 flex flex-wrap items-baseline gap-x-5 gap-y-2">
            <span className="text-[13px] text-text-faint">Built with</span>
            {STACK.map((t) => <span key={t} className="text-[13px] text-text">{t}</span>)}
          </div>
        </Section>

        {/* closing */}
        <section className="bg-white text-black">
          <Reveal className="mx-auto max-w-6xl px-5 py-28 text-center">
            <h2 className="text-4xl font-semibold leading-[1.05] tracking-[-0.035em] md:text-6xl">Research the signal. Validate the decision.</h2>
            <p className="mx-auto mt-6 max-w-xl text-base text-black/70">
              Explore a connected environment for market surveillance, probabilistic research and historical strategy evaluation.
            </p>
            <Link to={APP} className="group mt-10 inline-flex items-center gap-2 rounded-full bg-black px-7 py-3.5 text-sm font-medium text-white hover:bg-black/80 active:scale-[0.97]">
              Open QUANTX <Icon name="arrow" className="size-4 transition-transform duration-300 group-hover:translate-x-1" />
            </Link>
            <p className="mt-6 text-xs text-black/60">Research environment · Historical data · No real-money execution</p>
          </Reveal>
        </section>
      </main>

      <footer className="border-t border-border">
        <div className="mx-auto grid max-w-6xl gap-8 px-5 py-12 text-[13px] md:grid-cols-[1fr_auto_auto]">
          <div>
            <div className="flex items-center gap-2"><Mark className="size-5" /><span className="font-semibold tracking-[0.02em]">QUANTX</span></div>
            <p className="mt-3 max-w-sm leading-relaxed text-text-faint">Market intelligence and probabilistic trading research: anomaly detection, calibrated forecasts and historical backtesting.</p>
          </div>
          <div>
            <p className="eyebrow">Platform</p>
            <ul className="mt-3 space-y-2">
              {PAGES.slice(0, 5).map((p) => <li key={p.route}><Link to={p.path} className="text-text-muted hover:text-text">{p.title}</Link></li>)}
            </ul>
          </div>
          <div>
            <p className="eyebrow">Research</p>
            <ul className="mt-3 space-y-2">
              {PAGES.slice(5).map((p) => <li key={p.route}><Link to={p.path} className="text-text-muted hover:text-text">{p.title}</Link></li>)}
              <li><a href="#methodology" className="text-text-muted hover:text-text">Methodology</a></li>
            </ul>
          </div>
        </div>
        <p role="note" className="mx-auto max-w-6xl border-t border-border px-5 py-6 text-xs text-text-faint">
          QUANTX is an educational and research platform. It uses historical market data and simulated trading results. It does not
          provide investment advice, execute real-money trades or guarantee future performance.
        </p>
      </footer>
    </div>
  )
}

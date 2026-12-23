import { type ReactNode, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'

import { Mark } from '../../components/layout/Sidebar'
import { Badge, CategoryBadge, DecisionBadge, StatusBadge } from '../../components/ui/Badges'
import { Icon, type IconName } from '../../components/ui/Icon'
import { ProbabilityBar } from '../../components/ui/ProbabilityBar'
import { useCountUp, useInView } from '../../lib/motion'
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
  { value: 24, label: 'API endpoints behind 8 workspaces' },
  { value: 394, label: 'automated tests, plus real-browser checks' },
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
  { id: 'H', title: 'Research dashboard', text: 'Eight workspaces that label every number as historical, estimated or simulated.' },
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

const FINDINGS: { metric: string; label: string; text: string; tone: string }[] = [
  { metric: '94%', label: 'of injected pump-and-dumps detected', text: 'At only 0.47 false alerts per asset-year on real data. Its most extreme real alerts were the 2021 meme-stock episodes and genuine news, none with a finding of manipulation.', tone: 'text-positive' },
  { metric: '1.3%', label: 'better than the base rates', text: 'On the locked test years (2022–2026) the best model beats always forecasting the historical frequencies, with a calibration error of 0.013. A real edge, but a tiny one.', tone: 'text-info' },
  { metric: '0', label: 'trades, by design', text: 'The models still fail the full reliability rule, so the system refuses to trade. With that safeguard switched off, the signals return +0.1% over 4.5 years, against +94% for buying and holding.', tone: 'text-warning' },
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

function Eyebrow({ children }: { children: string }) {
  return <p className="text-[11px] font-semibold tracking-[0.16em] text-accent">{children}</p>
}

/** A block that fades up into place the first time it scrolls into view. */
function Reveal({ children, delay = 0, className = '' }: { children: ReactNode; delay?: number; className?: string }) {
  const [ref, seen] = useInView<HTMLDivElement>()
  return (
    <div ref={ref} className={`reveal ${seen ? 'is-visible' : ''} ${className}`} style={{ transitionDelay: `${delay}ms` }}>
      {children}
    </div>
  )
}

function Section({ id, children, tint = false }: { id?: string; children: ReactNode; tint?: boolean }) {
  return (
    <section id={id} className={`scroll-mt-16 border-b border-border ${tint ? 'bg-surface/60' : ''}`}>
      <div className="mx-auto max-w-6xl px-5 py-20 md:py-24">{children}</div>
    </section>
  )
}

function Fact({ value, suffix = '', label, thousands }: (typeof FACTS)[number]) {
  const [ref, seen] = useInView<HTMLDivElement>(0.4)
  const v = Math.round(useCountUp(value, seen))
  return (
    <div ref={ref} className="h-full rounded-lg border border-border bg-surface p-5 transition-colors duration-200 hover:border-border-strong">
      <p className="num text-3xl font-semibold tracking-tight text-text">{thousands ? v.toLocaleString() : v}{suffix}</p>
      <p className="mt-1.5 text-[13px] text-text-muted">{label}</p>
    </div>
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
    <div className="relative animate-float">
      <div aria-hidden="true" className="absolute -inset-6 -z-10 rounded-3xl bg-[radial-gradient(closest-side,rgb(16_185_129/0.18),transparent)] animate-glow" />
      <figure className="relative min-w-0 rounded-xl border border-border-strong bg-surface p-4 shadow-[0_30px_80px_-30px_rgba(0,0,0,0.9)]" aria-label="Illustrative preview of the research workspace">
        <div className="mb-3 flex items-center justify-between">
          <div className="flex items-center gap-2 text-xs text-text-muted"><Icon name="scanner" /> Market Scanner</div>
          <Badge tone="neutral">ILLUSTRATIVE</Badge>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full min-w-[440px] text-[12px]">
            <thead className="text-left text-[10px] uppercase tracking-wide text-text-faint">
              <tr className="border-b border-border"><th className="py-1.5 font-medium">Asset</th><th className="py-1.5 font-medium">Direction probabilities</th><th className="py-1.5 font-medium">Decision</th><th className="py-1.5 font-medium">Anomaly</th></tr>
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
              <li className="flex justify-between gap-2"><span>Volume (z-score)</span><span className="num text-warning">+4.1</span></li>
              <li className="flex justify-between gap-2"><span>Rules triggered</span><span>Volume spike</span></li>
              <li className="flex justify-between gap-2"><span>Isolation Forest rank</span><span className="num">98.7%</span></li>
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
    </div>
  )
}

function Pipeline() {
  const [ref, seen] = useInView<HTMLOListElement>(0.3)
  return (
    <ol ref={ref} aria-label="Pipeline" className="relative mt-12 grid gap-6 md:grid-cols-7 md:gap-3">
      <span aria-hidden="true" className={`absolute left-5 right-5 top-5 hidden h-px bg-gradient-to-r from-accent/70 via-accent/40 to-accent/10 md:block ${seen ? 'animate-draw' : 'scale-x-0'}`} />
      {PIPELINE.map((p, i) => (
        <li key={p.step} className={`reveal relative ${seen ? 'is-visible' : ''}`} style={{ transitionDelay: `${150 + i * 110}ms` }}>
          <span className="num relative z-10 flex size-10 items-center justify-center rounded-full border border-accent/50 bg-bg text-sm text-accent">{i + 1}</span>
          <p className="mt-3 text-[13px] font-medium">{p.step}</p>
          <p className="mt-1 text-xs leading-relaxed text-text-faint">{p.text}</p>
        </li>
      ))}
    </ol>
  )
}

export function Landing() {
  const [menu, setMenu] = useState(false)
  const [scrolled, setScrolled] = useState(false)
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === 'Escape' && setMenu(false)
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [])

  return (
    <div className="h-full overflow-y-auto overflow-x-hidden scroll-smooth bg-bg motion-reduce:scroll-auto" onScroll={(e) => setScrolled(e.currentTarget.scrollTop > 8)}>
      <header className={`sticky top-0 z-20 border-b transition-colors duration-300 ${scrolled ? 'border-border bg-bg/85 backdrop-blur' : 'border-transparent bg-transparent'}`}>
        <nav aria-label="Site" className="mx-auto flex h-16 max-w-6xl items-center justify-between px-5">
          <Link to="/" className="group flex items-center gap-2.5" aria-label="QUANTX home">
            <Mark className="size-7 text-accent transition-transform duration-300 group-hover:rotate-[-8deg]" />
            <span className="text-base font-semibold tracking-[0.2em]">QUANTX</span>
          </Link>
          <div className="hidden items-center gap-1 md:flex">
            {NAV.map((n) => <a key={n.id} href={`#${n.id}`} className="rounded-md px-3 py-1.5 text-[13px] text-text-muted hover:bg-surface-2 hover:text-text">{n.label}</a>)}
            <Link to={APP} className="ml-3 rounded-md bg-accent px-4 py-2 text-[13px] font-medium text-bg shadow-[0_0_0_1px_rgb(16_185_129/0.4)] hover:bg-positive hover:shadow-[0_6px_20px_-6px_rgb(16_185_129/0.6)]">Open Research Terminal</Link>
          </div>
          <button type="button" className="rounded-md p-1.5 text-text-muted hover:bg-surface-2 md:hidden" aria-expanded={menu} aria-controls="mobile-menu" onClick={() => setMenu(!menu)}>
            <span className="sr-only">{menu ? 'Close menu' : 'Open menu'}</span>
            <Icon name={menu ? 'cross' : 'scanner'} className="size-5" />
          </button>
        </nav>
        {menu && (
          <div id="mobile-menu" className="border-t border-border bg-bg px-5 py-3 animate-fade md:hidden">
            {NAV.map((n) => <a key={n.id} href={`#${n.id}`} onClick={() => setMenu(false)} className="block py-2 text-sm text-text-muted">{n.label}</a>)}
            <Link to={APP} className="mt-2 block rounded-md bg-accent px-3 py-2 text-center text-sm font-medium text-bg">Open Research Terminal</Link>
          </div>
        )}
      </header>

      <main className="-mt-16">
        {/* hero */}
        <section className="relative overflow-hidden border-b border-border pt-16">
          <div aria-hidden="true" className="pointer-events-none absolute inset-0 bg-[linear-gradient(to_right,#283137_1px,transparent_1px),linear-gradient(to_bottom,#283137_1px,transparent_1px)] bg-[size:64px_64px] opacity-[0.2] animate-drift [mask-image:radial-gradient(ellipse_at_top,black,transparent_72%)]" />
          <div aria-hidden="true" className="pointer-events-none absolute -top-40 left-1/2 h-96 w-[56rem] -translate-x-1/2 rounded-full bg-accent/10 blur-3xl" />
          <div className="relative mx-auto grid max-w-6xl grid-cols-[minmax(0,1fr)] items-center gap-14 px-5 py-20 lg:grid-cols-[1.05fr_1fr] lg:py-28">
            <div className="min-w-0">
              <div className="animate-enter"><Eyebrow>QUANTITATIVE RESEARCH & MARKET INTELLIGENCE</Eyebrow></div>
              <h1 className="mt-5 text-4xl font-semibold leading-[1.08] tracking-tight animate-enter md:text-[3.4rem]" style={{ animationDelay: '80ms' }}>
                See the signals. Understand the probabilities. <span className="bg-gradient-to-r from-accent to-info bg-clip-text text-transparent">Test the strategy.</span>
              </h1>
              <p className="mt-6 max-w-xl text-base leading-relaxed text-text-muted animate-enter" style={{ animationDelay: '160ms' }}>
                QUANTX brings market anomaly detection, calibrated price-direction probabilities, explainable trading decisions and
                rigorous historical backtesting into one research environment.
              </p>
              <div className="mt-9 flex flex-wrap gap-3 animate-enter" style={{ animationDelay: '240ms' }}>
                <Link to={APP} className="group inline-flex items-center gap-2 rounded-md bg-accent px-5 py-3 text-sm font-medium text-bg shadow-[0_0_0_1px_rgb(16_185_129/0.4)] hover:bg-positive hover:shadow-[0_10px_30px_-8px_rgb(16_185_129/0.6)]">
                  Explore the Research Platform
                  <Icon name="expand" className="size-3.5 transition-transform duration-200 group-hover:translate-x-1" />
                </Link>
                <a href="#methodology" className="rounded-md border border-border-strong px-5 py-3 text-sm text-text hover:border-text-faint hover:bg-surface-2">Explore the Methodology</a>
              </div>
              <p className="mt-7 text-xs text-text-faint animate-enter" style={{ animationDelay: '320ms' }}>Historical daily market data · Model estimates clearly identified · Simulated trading only</p>
            </div>
            <div className="min-w-0 animate-enter" style={{ animationDelay: '200ms' }}><Preview /></div>
          </div>
        </section>

        {/* motivation */}
        <Section id="motivation">
          <Reveal>
            <Eyebrow>WHY WE BUILT IT</Eyebrow>
            <h2 className="mt-3 max-w-3xl text-3xl font-semibold tracking-tight md:text-[2.2rem]">Market tools rarely say how much to trust them.</h2>
            <p className="mt-4 max-w-3xl text-[15px] leading-relaxed text-text-muted">
              QUANTX started from a simple question: what would a market research tool look like if it were honest about uncertainty?
              Three problems shaped the answer.
            </p>
          </Reveal>
          <div className="mt-12 grid gap-5 md:grid-cols-3">
            {PROBLEMS.map((p, i) => (
              <Reveal key={p.title} delay={i * 120}>
                <div className="group h-full rounded-xl border border-border bg-surface p-6 transition duration-300 hover:-translate-y-1 hover:border-border-strong hover:shadow-[0_20px_40px_-24px_rgb(0_0_0/0.9)]">
                  <span className="flex size-10 items-center justify-center rounded-lg border border-border bg-surface-2 text-accent transition-colors group-hover:border-accent/50"><Icon name={p.icon} className="size-5" /></span>
                  <h3 className="mt-5 text-[15px] font-semibold">{p.title}</h3>
                  <p className="mt-2 text-[13px] leading-relaxed text-text-muted">{p.text}</p>
                </div>
              </Reveal>
            ))}
          </div>
          <Reveal delay={200}>
            <div className="mt-10 rounded-xl border border-accent/30 bg-accent-soft/30 p-6 md:p-8">
              <p className="text-[11px] font-semibold tracking-[0.16em] text-accent">OUR AIM</p>
              <p className="mt-3 max-w-4xl text-lg leading-relaxed text-text">
                A research environment that <span className="text-accent">measures</span> how reliable each estimate is, <span className="text-accent">explains</span> every
                alert and decision, and <span className="text-accent">refuses to act</span> when the evidence is weak, then tests all of it on data the models never saw.
              </p>
              <p className="mt-4 text-[13px] text-text-muted">Built as a university capstone over 14 weeks, following a written plan and design specification, with every departure recorded.</p>
            </div>
          </Reveal>
        </Section>

        {/* project at a glance */}
        <Section tint>
          <Reveal>
            <Eyebrow>THE PROJECT AT A GLANCE</Eyebrow>
            <h2 className="mt-3 text-3xl font-semibold tracking-tight">Real data, real tests, nothing hidden.</h2>
          </Reveal>
          <div className="mt-10 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {FACTS.map((f, i) => <Reveal key={f.label} delay={i * 70}><Fact {...f} /></Reveal>)}
          </div>
        </Section>

        {/* capabilities + modules */}
        <Section id="platform">
          <Reveal>
            <Eyebrow>RESEARCH WORKFLOW</Eyebrow>
            <h2 className="mt-3 max-w-2xl text-3xl font-semibold tracking-tight">One connected workflow. Multiple layers of market analysis.</h2>
          </Reveal>
          <div className="mt-10 grid gap-px overflow-hidden rounded-xl border border-border bg-border sm:grid-cols-2 lg:grid-cols-4">
            {CAPABILITIES.map((c, i) => (
              <Reveal key={c.title} delay={i * 90} className="h-full">
                <div className="group h-full bg-surface p-6 transition-colors duration-300 hover:bg-surface-2">
                  <Icon name={c.icon} className="size-5 text-accent transition-transform duration-300 group-hover:scale-110" />
                  <h3 className="mt-4 text-[15px] font-semibold">{c.title}</h3>
                  <p className="mt-2 text-[13px] leading-relaxed text-text-muted">{c.text}</p>
                </div>
              </Reveal>
            ))}
          </div>
          <Reveal delay={100}>
            <h3 className="mt-16 text-lg font-semibold tracking-tight">Eight modules, one pipeline</h3>
            <p className="mt-1 text-[13px] text-text-muted">Each module has its own documentation, tests and recorded design decisions.</p>
          </Reveal>
          <div className="mt-6 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            {MODULES.map((m, i) => (
              <Reveal key={m.id} delay={i * 50}>
                <div className="h-full rounded-lg border border-border bg-surface p-4 transition duration-200 hover:border-accent/40">
                  <p className="flex items-center gap-2"><span className="num flex size-6 items-center justify-center rounded bg-accent-soft text-[11px] font-semibold text-accent">{m.id}</span><span className="text-[13px] font-semibold">{m.title}</span></p>
                  <p className="mt-2 text-xs leading-relaxed text-text-muted">{m.text}</p>
                </div>
              </Reveal>
            ))}
          </div>
        </Section>

        {/* methodology */}
        <Section id="methodology" tint>
          <Reveal>
            <Eyebrow>METHODOLOGY</Eyebrow>
            <h2 className="mt-3 text-3xl font-semibold tracking-tight">A transparent analytical pipeline.</h2>
          </Reveal>
          <Pipeline />
          <div className="mt-14 grid gap-10 lg:grid-cols-2">
            <Reveal>
              <ul className="space-y-3">
                {METHOD_POINTS.map((m) => (
                  <li key={m} className="flex gap-3 text-[14px] text-text-muted">
                    <span className="mt-0.5 flex size-5 shrink-0 items-center justify-center rounded-full bg-accent/15 text-accent"><Icon name="check" className="size-3" /></span>{m}
                  </li>
                ))}
              </ul>
            </Reveal>
            <Reveal delay={120}>
              <p className="text-[15px] leading-relaxed text-text-muted">
                QUANTX does not assume that a model predicts the market. It measures how uncertain each estimate is, refuses to act
                when that uncertainty is too high, and tests on data the models never saw whether the estimates would have had any
                economic value after costs. A neutral or negative result is reported as a result.
              </p>
            </Reveal>
          </div>
        </Section>

        {/* findings */}
        <Section id="findings">
          <Reveal>
            <Eyebrow>WHAT WE FOUND</Eyebrow>
            <h2 className="mt-3 max-w-3xl text-3xl font-semibold tracking-tight">The detector works. The forecasts are honest about how little they know.</h2>
            <p className="mt-4 max-w-3xl text-[15px] leading-relaxed text-text-muted">
              Results of the project's final evaluation on data the models never saw. These are research findings, not performance claims.
            </p>
          </Reveal>
          <div className="mt-10 grid gap-5 md:grid-cols-3">
            {FINDINGS.map((f, i) => (
              <Reveal key={f.label} delay={i * 120}>
                <div className="h-full rounded-xl border border-border bg-surface p-6 transition duration-300 hover:-translate-y-1 hover:border-border-strong">
                  <p className={`num text-4xl font-semibold tracking-tight ${f.tone}`}>{f.metric}</p>
                  <p className="mt-1 text-[13px] font-medium text-text">{f.label}</p>
                  <p className="mt-3 text-[13px] leading-relaxed text-text-muted">{f.text}</p>
                </div>
              </Reveal>
            ))}
          </div>
        </Section>

        {/* integrity */}
        <Section id="research" tint>
          <Reveal>
            <Eyebrow>RESEARCH INTEGRITY</Eyebrow>
            <h2 className="mt-3 text-3xl font-semibold tracking-tight">Designed to measure uncertainty—not hide it.</h2>
          </Reveal>
          <div className="mt-10 grid gap-8 sm:grid-cols-2 lg:grid-cols-4">
            {PRINCIPLES.map((p, i) => (
              <Reveal key={p.title} delay={i * 90}>
                <div className="border-l-2 border-accent/50 pl-4">
                  <h3 className="text-[15px] font-semibold">{p.title}</h3>
                  <p className="mt-2 text-[13px] leading-relaxed text-text-muted">{p.text}</p>
                </div>
              </Reveal>
            ))}
          </div>
          <Reveal delay={150}>
            <p role="note" className="mt-12 flex gap-3 rounded-xl border border-warning/30 bg-warning/5 p-5 text-[13px] leading-relaxed text-text-muted">
              <Icon name="info" className="mt-0.5 size-4 text-warning" />{LIMITATION}
            </p>
          </Reveal>
        </Section>

        {/* workspaces + stack */}
        <Section>
          <Reveal>
            <h2 className="max-w-2xl text-3xl font-semibold tracking-tight">From market-wide screening to asset-level investigation.</h2>
            <p className="mt-3 max-w-2xl text-[15px] text-text-muted">Eight connected workspaces, each focused on one analytical question.</p>
          </Reveal>
          <ol className="mt-10 grid gap-x-10 gap-y-7 sm:grid-cols-2 lg:grid-cols-4">
            {PAGES.map((p, i) => (
              <li key={p.route}>
                <Reveal delay={i * 50}>
                  <div className="group border-t border-border pt-4 transition-colors hover:border-accent/60">
                    <p className="num text-[11px] text-text-faint">{String(i + 1).padStart(2, '0')}</p>
                    <Link to={p.path} className="mt-1 flex items-center gap-2 text-[15px] font-medium group-hover:text-accent">
                      <Icon name={p.icon} className="text-text-faint group-hover:text-accent" />{p.title}
                    </Link>
                    <p className="mt-1.5 text-[13px] leading-relaxed text-text-muted">{p.subtitle}</p>
                  </div>
                </Reveal>
              </li>
            ))}
          </ol>
          <Reveal delay={100}>
            <div className="mt-16 flex flex-wrap items-center gap-2">
              <span className="mr-2 text-xs uppercase tracking-[0.14em] text-text-faint">Built with</span>
              {STACK.map((t) => <span key={t} className="rounded-full border border-border bg-surface px-3 py-1 text-xs text-text-muted transition-colors hover:border-border-strong hover:text-text">{t}</span>)}
            </div>
          </Reveal>
        </Section>

        {/* closing */}
        <section className="relative overflow-hidden">
          <div aria-hidden="true" className="pointer-events-none absolute left-1/2 top-1/2 h-72 w-[40rem] -translate-x-1/2 -translate-y-1/2 rounded-full bg-accent/10 blur-3xl animate-glow" />
          <Reveal>
            <div className="relative mx-auto max-w-6xl px-5 py-28 text-center">
              <h2 className="text-3xl font-semibold tracking-tight md:text-4xl">Research the signal. Validate the decision.</h2>
              <p className="mx-auto mt-4 max-w-xl text-[15px] text-text-muted">
                Explore a connected environment for market surveillance, probabilistic research and historical strategy evaluation.
              </p>
              <Link to={APP} className="group mt-9 inline-flex items-center gap-2 rounded-md bg-accent px-6 py-3 text-sm font-medium text-bg shadow-[0_0_0_1px_rgb(16_185_129/0.4)] hover:bg-positive hover:shadow-[0_10px_30px_-8px_rgb(16_185_129/0.6)]">
                Open QUANTX <Icon name="expand" className="size-3.5 transition-transform duration-200 group-hover:translate-x-1" />
              </Link>
              <p className="mt-5 text-xs text-text-faint">Research environment · Historical data · No real-money execution</p>
            </div>
          </Reveal>
        </section>
      </main>

      <footer className="border-t border-border">
        <div className="mx-auto grid max-w-6xl gap-8 px-5 py-12 text-[13px] md:grid-cols-[1fr_auto_auto]">
          <div>
            <div className="flex items-center gap-2"><Mark className="size-5 text-accent" /><span className="font-semibold tracking-[0.18em]">QUANTX</span></div>
            <p className="mt-3 max-w-sm leading-relaxed text-text-faint">AI-powered market intelligence and probabilistic trading research: anomaly detection, calibrated forecasts and historical backtesting.</p>
          </div>
          <div>
            <p className="eyebrow">Platform</p>
            <ul className="mt-3 space-y-2">
              {PAGES.slice(0, 4).map((p) => <li key={p.route}><Link to={p.path} className="text-text-muted hover:text-text">{p.title}</Link></li>)}
            </ul>
          </div>
          <div>
            <p className="eyebrow">Research</p>
            <ul className="mt-3 space-y-2">
              {PAGES.slice(4).map((p) => <li key={p.route}><Link to={p.path} className="text-text-muted hover:text-text">{p.title}</Link></li>)}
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

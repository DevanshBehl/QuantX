import { useHealth } from '../../hooks/useHealth'

export const DISCLAIMER =
  'QUANTX is an educational and research platform. It uses historical market data and simulated ' +
  'trading results. It is not investment advice, does not execute real-money trades and does not ' +
  'guarantee future performance. Anomaly alerts are not proof of manipulation.'

/** Persistent status footer (design.md §4): data nature, data date and the disclaimer. */
export function Disclaimer() {
  const { data } = useHealth()
  return (
    <footer role="note" className="flex flex-wrap items-center gap-x-4 gap-y-1 border-t border-border bg-surface px-5 py-2 text-[11px] text-text-faint">
      <span className="eyebrow text-text-muted">Historical data · Simulated research</span>
      {data?.data_as_of && <span className="num">Data as of {data.data_as_of}</span>}
      {data?.active_model_version && <span className="num">Model {data.active_model_version}</span>}
      <span className="min-w-0 flex-1 truncate" title={DISCLAIMER}>{DISCLAIMER}</span>
    </footer>
  )
}

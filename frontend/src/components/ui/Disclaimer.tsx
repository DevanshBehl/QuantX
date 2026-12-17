export const DISCLAIMER =
  'QUANTX is not investment advice. It does not trade real money or connect to any broker. ' +
  'Anomaly alerts are statistical signals, not proof of market manipulation. Model probabilities ' +
  'are estimates whose reliability is measured empirically, not guarantees.'

export function Disclaimer() {
  return (
    <p role="note" className="border-t border-border px-6 py-3 text-xs text-text-muted">
      {DISCLAIMER}
    </p>
  )
}

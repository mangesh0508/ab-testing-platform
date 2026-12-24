export function Tile({ label, value, note }: { label: string; value: string; note: string }) {
  return <div className="tile"><dt>{label}</dt><dd>{value}</dd><dd className="note">{note}</dd></div>
}

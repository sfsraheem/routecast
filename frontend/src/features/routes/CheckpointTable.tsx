import type { Route } from '../../api/types'
import { RiskBadge } from '../../components/RiskBadge'
import { formatShortTime } from '../../lib/format'

interface Props {
  route: Route
  selectedIndex: number | null
  onSelect: (index: number) => void
}

export function CheckpointTable({ route, selectedIndex, onSelect }: Props) {
  return (
    <div className="overflow-hidden rounded-xl border border-slate-200 bg-white">
      <div className="max-h-80 overflow-auto">
        <table className="w-full text-xs">
          <caption className="sr-only">Weather checkpoints along {route.label}</caption>
          <thead className="sticky top-0 bg-slate-50 text-left text-[10px] tracking-wide text-slate-500 uppercase">
            <tr>
              <th scope="col" className="px-3 py-2 font-medium">
                Mile
              </th>
              <th scope="col" className="px-2 py-2 font-medium">
                ETA
              </th>
              <th scope="col" className="px-2 py-2 font-medium">
                Risk
              </th>
              <th scope="col" className="px-2 py-2 text-right font-medium">
                Wind
              </th>
              <th scope="col" className="px-2 py-2 text-right font-medium">
                Rain
              </th>
              <th scope="col" className="px-3 py-2 text-right font-medium">
                Snow
              </th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {route.checkpoints.map((cp) => {
              const selected = cp.index === selectedIndex
              return (
                <tr
                  key={cp.index}
                  onClick={() => onSelect(cp.index)}
                  onKeyDown={(event) => {
                    if (event.key === 'Enter' || event.key === ' ') {
                      event.preventDefault()
                      onSelect(cp.index)
                    }
                  }}
                  tabIndex={0}
                  aria-selected={selected}
                  className={`cursor-pointer tabular-nums focus-visible:bg-blue-50 focus-visible:outline-none ${
                    selected ? 'bg-blue-50' : 'hover:bg-slate-50'
                  }`}
                >
                  <td className="px-3 py-1.5 font-medium text-slate-800">{Math.round(cp.mile)}</td>
                  <td className="px-2 py-1.5 whitespace-nowrap text-slate-600">
                    {formatShortTime(cp.eta)}
                  </td>
                  <td className="px-2 py-1.5">
                    <RiskBadge level={cp.level} />
                  </td>
                  <td className="px-2 py-1.5 text-right text-slate-700">
                    {cp.weather ? Math.round(cp.weather.wind_mph) : '—'}
                  </td>
                  <td className="px-2 py-1.5 text-right text-slate-700">
                    {cp.weather ? cp.weather.rain_in_hr.toFixed(2) : '—'}
                  </td>
                  <td className="px-3 py-1.5 text-right text-slate-700">
                    {cp.weather ? cp.weather.snow_in_hr.toFixed(2) : '—'}
                  </td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>
    </div>
  )
}

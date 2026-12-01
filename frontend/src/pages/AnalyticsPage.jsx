import { useEffect, useState } from 'react'
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import api from '../services/api'

export default function AnalyticsPage() {
  const [placements, setPlacements] = useState(null)
  const [companies, setCompanies] = useState(null)
  const [dashboard, setDashboard] = useState(null)

  useEffect(() => {
    api.get('/api/analytics/placements').then((r) => setPlacements(r.data))
    api.get('/api/analytics/companies').then((r) => setCompanies(r.data))
    api.get('/api/analytics/dashboard').then((r) => setDashboard(r.data)).catch(() => {})
  }, [])

  if (!placements || !companies) return <p className="text-slate-500">Loading analytics...</p>

  const kpis = [
    { label: 'Total students', value: dashboard?.total_students ?? '—' },
    { label: 'Approved students', value: dashboard?.approved_students ?? '—' },
    { label: 'Active companies', value: dashboard?.total_companies ?? companies.total_companies },
    { label: 'Active drives', value: dashboard?.active_drives ?? '—' },
    { label: 'Total applications', value: dashboard?.total_applications ?? '—' },
    { label: 'Selected / placed', value: dashboard?.selected_students ?? placements.total_placed },
    { label: 'Placement rate', value: dashboard ? `${dashboard.placement_percentage}%` : '—' },
    { label: 'Highest / Avg (LPA)', value: `${placements.highest_package_lpa.toFixed(1)} / ${placements.average_package_lpa.toFixed(2)}` },
  ]

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-2xl font-semibold text-slate-900">Placement analytics</h2>
        <p className="text-sm text-slate-500">Live metrics computed directly from portal records.</p>
      </div>
      <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-4">
        {kpis.map((k) => (
          <div key={k.label} className="hover-grow bg-white border rounded-xl p-4">
            <p className="text-xs font-medium uppercase tracking-wide text-slate-500">{k.label}</p>
            <p className="text-2xl font-semibold text-slate-900 mt-1">{k.value}</p>
          </div>
        ))}
      </div>
      <div className="grid lg:grid-cols-2 gap-4">
        <div className="bg-white border rounded-xl p-4 h-80">
          <p className="font-medium mb-2">Companies by visit year</p>
          <ResponsiveContainer width="100%" height="90%">
            <BarChart data={companies.companies_by_year}>
              <CartesianGrid strokeDasharray="3 3" />
              <XAxis dataKey="year" />
              <YAxis allowDecimals={false} />
              <Tooltip />
              <Bar dataKey="count" fill="#1e3a8a" radius={[4, 4, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </div>
        <div className="bg-white border rounded-xl p-4 h-80">
          <p className="font-medium mb-2">Placements by company</p>
          {placements.company_wise?.length > 0 ? (
            <ResponsiveContainer width="100%" height="90%">
              <BarChart data={placements.company_wise}>
                <CartesianGrid strokeDasharray="3 3" />
                <XAxis dataKey="company" />
                <YAxis allowDecimals={false} />
                <Tooltip />
                <Bar dataKey="count" fill="#6366f1" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          ) : (
            <div className="h-[85%] flex items-center justify-center text-sm text-slate-400">
              No placement records yet.
            </div>
          )}
        </div>
      </div>
    </div>
  )
}

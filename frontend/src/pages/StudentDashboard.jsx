import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import api from '../services/api'
import { useAuth } from '../context/AuthContext'
import StatsCards from '../components/StatsCards'

function formatDate(iso) {
  if (!iso) return '—'
  return new Date(iso).toLocaleDateString(undefined, { day: 'numeric', month: 'short', year: 'numeric' })
}

const APP_BADGE = {
  APPLIED: 'bg-slate-100 text-slate-700',
  SHORTLISTED: 'bg-indigo-100 text-indigo-800',
  INTERVIEW_SCHEDULED: 'bg-purple-100 text-purple-800',
  SELECTED: 'bg-emerald-100 text-emerald-800',
  REJECTED: 'bg-red-100 text-red-700',
}

export default function StudentDashboard() {
  const { user } = useAuth()
  const [feed, setFeed] = useState(null)
  const [apps, setApps] = useState([])
  const [offers, setOffers] = useState([])

  useEffect(() => {
    api.get('/api/dashboard/feed').then((r) => setFeed(r.data)).catch(() => setFeed({ error: true }))
    api.get('/api/registrations/my-applications').then((r) => setApps(r.data.items || [])).catch(() => {})
    api.get('/api/placements/me').then((r) => setOffers(r.data.items || [])).catch(() => {})
  }, [])

  if (!feed) return <p className="text-slate-500">Loading latest placement updates...</p>

  return (
    <div className="space-y-6">
      <div className="rounded-2xl bg-gradient-to-r from-slate-900 via-indigo-950 to-indigo-900 text-white p-6 flex flex-wrap items-center justify-between gap-4 shadow-sm">
        <div>
          <p className="text-xs uppercase tracking-wider text-purple-300 font-semibold">IIPS DAVV Placement Portal</p>
          <h2 className="text-2xl font-semibold mt-1">Welcome, {user?.full_name || 'Student'}</h2>
          <p className="text-indigo-200 text-sm mt-1">Track active drives, application status, and upcoming deadlines.</p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Link to="/profile" className="rounded-lg bg-white/10 hover:bg-white/20 px-3.5 py-2 text-sm font-medium">
            My Profile
          </Link>
          <Link to="/resume" className="rounded-lg bg-white/10 hover:bg-white/20 px-3.5 py-2 text-sm font-medium">
            Resume
          </Link>
          <Link to="/events" className="rounded-lg bg-purple-500 hover:bg-purple-600 px-3.5 py-2 text-sm font-medium">
            Browse Drives
          </Link>
        </div>
      </div>

      <StatsCards />

      {offers.length > 0 && (
        <section className="rounded-xl border border-emerald-200 bg-emerald-50/70 p-5 space-y-2">
          <h3 className="font-semibold text-emerald-900">Placement Offers</h3>
          <div className="grid sm:grid-cols-2 gap-3">
            {offers.map((o) => (
              <div key={o.id} className="bg-white rounded-lg border border-emerald-200 p-4 flex items-center justify-between gap-3">
                <div>
                  <p className="font-semibold text-slate-900">{o.company}</p>
                  <p className="text-xs text-slate-500">{[o.role, o.visit_year, o.package_lpa ? `${o.package_lpa} LPA` : null].filter(Boolean).join(' · ')}</p>
                </div>
                <span className="rounded-full bg-emerald-100 text-emerald-800 px-2.5 py-0.5 text-xs font-semibold">
                  {o.placement_status}
                </span>
              </div>
            ))}
          </div>
        </section>
      )}

      {apps.length > 0 && (
        <section className="bg-white rounded-xl border border-slate-200 p-5 space-y-3">
          <div className="flex items-center justify-between">
            <h3 className="font-semibold text-slate-900">My Applications</h3>
            <Link to="/events" className="text-sm text-indigo-600 hover:underline">View all</Link>
          </div>
          <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-3">
            {apps.slice(0, 6).map((a) => (
              <div key={a.id} className="rounded-lg border border-slate-200 p-3.5 space-y-1">
                <div className="flex items-start justify-between gap-2">
                  <p className="font-medium text-sm text-slate-900">{a.form_title}</p>
                  <span className={`px-2 py-0.5 rounded-full text-[11px] font-semibold shrink-0 ${APP_BADGE[a.status] || APP_BADGE.APPLIED}`}>
                    {a.status.replace('_', ' ')}
                  </span>
                </div>
                {a.company_name && <p className="text-xs text-slate-500">{a.company_name}{a.role_title ? ` · ${a.role_title}` : ''}</p>}
                {a.interview_at && <p className="text-xs text-purple-700 font-medium">Interview: {new Date(a.interview_at).toLocaleString()}</p>}
              </div>
            ))}
          </div>
        </section>
      )}

      <section className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
        {feed.registrations?.map((r) => (
          <article key={r.id} className="hover-grow-soft bg-white rounded-xl border border-slate-200 p-5 shadow-sm">
            <p className="text-xs uppercase tracking-wide text-indigo-600 font-medium">Registration</p>
            <h3 className="font-semibold text-lg mt-1">{r.title}</h3>
            <p className="text-sm text-slate-600 mt-2">
              Deadline: <span className="font-medium">{formatDate(r.deadline)}</span>
            </p>
            <p className="text-sm mt-1">
              Status:{' '}
              <span
                className={`font-semibold ${r.status === 'OPEN' ? 'text-emerald-600' : 'text-slate-500'}`}
              >
                {r.status}
              </span>
            </p>
            {r.status === 'OPEN' ? (
              <Link
                to={`/events#form-${r.id}`}
                className="inline-block mt-4 rounded-lg bg-indigo-600 text-white text-sm px-4 py-2 hover:bg-indigo-700"
              >
                Register now
              </Link>
            ) : (
              <span className="inline-block mt-4 text-sm text-slate-400">Registration closed</span>
            )}
          </article>
        ))}
      </section>

      <section className="grid md:grid-cols-2 gap-4">
        <div className="hover-grow-soft bg-white rounded-xl border p-5">
          <h3 className="font-semibold">Announcements & events</h3>
          <ul className="mt-3 space-y-2 text-sm">
            {feed.events?.map((e) => (
              <li key={e.id} className="flex justify-between gap-2 border-b border-slate-100 pb-2">
                <span>{e.title}</span>
                <span className="text-slate-500 shrink-0">{formatDate(e.deadline)}</span>
              </li>
            ))}
          </ul>
        </div>
        <div className="hover-grow-soft bg-white rounded-xl border p-5">
          <h3 className="font-semibold">Recently verified questions</h3>
          <ul className="mt-3 space-y-2 text-sm list-disc pl-5">
            {feed.recent_questions?.map((q) => (
              <li key={q.id}>{q.text}</li>
            ))}
          </ul>
          <Link to="/questions" className="text-indigo-600 text-sm mt-3 inline-block">
            Browse all questions
          </Link>
        </div>
      </section>
    </div>
  )
}

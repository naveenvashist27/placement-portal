import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import api from '../services/api'
import StatsCards from '../components/StatsCards'

export default function AdminDashboard() {
  const [pending, setPending] = useState(0)
  const [forms, setForms] = useState([])
  const [profile, setProfile] = useState(null)
  const [photoSrc, setPhotoSrc] = useState(null)

  useEffect(() => {
    api.get('/api/question-submissions', { params: { status: 'PENDING' } }).then((r) => setPending(r.data.total))
    api.get('/api/registrations/forms').then((r) => setForms(r.data.items.slice(0, 5)))
    api.get('/api/profile').then((r) => setProfile(r.data)).catch(() => setProfile(null))
  }, [])

  useEffect(() => {
    if (!profile?.has_profile_photo) {
      setPhotoSrc(profile?.avatar_url || null)
      return
    }
    let url = null
    api
      .get('/api/profile/photo', { responseType: 'blob' })
      .then((r) => {
        url = URL.createObjectURL(r.data)
        setPhotoSrc(url)
      })
      .catch(() => setPhotoSrc(profile?.avatar_url || null))
    return () => {
      if (url) URL.revokeObjectURL(url)
    }
  }, [profile?.has_profile_photo, profile?.avatar_url])

  return (
    <div className="space-y-6">
      <h2 className="text-2xl font-semibold">PCELL dashboard</h2>
      {profile?.role === 'PCELL_MEMBER' && profile?.enrollment_number && (
        <div className="bg-white border rounded-xl p-5 flex flex-wrap items-center gap-4">
          {photoSrc ? (
            <img src={photoSrc} alt={profile.full_name} className="h-14 w-14 rounded-full object-cover border" />
          ) : (
            <div className="h-14 w-14 rounded-full bg-indigo-100 text-indigo-700 flex items-center justify-center text-lg font-semibold">
              {(profile.full_name || '?')[0]?.toUpperCase()}
            </div>
          )}
          <div className="flex-1 min-w-[200px]">
            <p className="font-semibold text-slate-900">{profile.full_name}</p>
            <p className="text-xs text-slate-500">{profile.email}</p>
            <div className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-xs text-slate-600">
              <span>Enrollment: <strong>{profile.enrollment_number}</strong></span>
              <span>Course: <strong>{profile.course}</strong></span>
              <span>Branch: <strong>{profile.branch}</strong></span>
              <span>Year / Sem: <strong>{profile.year_semester}</strong></span>
              <span>Mobile: <strong>{profile.phone}</strong></span>
            </div>
          </div>
        </div>
      )}
      <StatsCards editable />
      <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="hover-grow bg-white border rounded-xl p-4">
          <p className="text-sm text-slate-500">Pending questions</p>
          <p className="text-3xl font-semibold">{pending}</p>
        </div>
      </div>
      <div className="flex flex-wrap gap-2">
        {[
          ['Add company', '/admin/companies'],
          ['Review questions', '/admin/questions'],
          ['Registration forms', '/admin/registrations'],
          ['Analytics', '/admin/analytics'],
        ].map(([label, to]) => (
          <Link key={to} to={to} className="rounded-lg bg-indigo-600 text-white text-sm px-4 py-2">
            {label}
          </Link>
        ))}
      </div>
      <div className="hover-grow-soft bg-white border rounded-xl p-5">
        <h3 className="font-semibold">Latest registrations</h3>
        <ul className="mt-3 text-sm space-y-2">
          {forms.map((f) => (
            <li key={f.id}>
              {f.title} — deadline {new Date(f.registration_deadline).toLocaleDateString()} ({f.status})
            </li>
          ))}
        </ul>
      </div>
    </div>
  )
}

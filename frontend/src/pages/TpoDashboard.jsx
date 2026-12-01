import { useEffect, useState } from 'react'
import api from '../services/api'
import { useToast } from '../components/Toast'
import StatsCards from '../components/StatsCards'

function MemberAvatar({ member }) {
  const [src, setSrc] = useState(member.avatar_url || null)

  useEffect(() => {
    if (!member.has_profile_photo) {
      setSrc(member.avatar_url || null)
      return
    }
    let url = null
    api
      .get(`/api/tpo/pcell-members/${member.id}/photo`, { responseType: 'blob' })
      .then((r) => {
        url = URL.createObjectURL(r.data)
        setSrc(url)
      })
      .catch(() => setSrc(member.avatar_url || null))
    return () => {
      if (url) URL.revokeObjectURL(url)
    }
  }, [member.id, member.has_profile_photo, member.avatar_url])

  if (src) {
    return <img src={src} alt={member.full_name} className="h-9 w-9 rounded-full object-cover border shrink-0" />
  }
  return (
    <div className="h-9 w-9 rounded-full bg-indigo-100 text-indigo-700 flex items-center justify-center text-xs font-semibold shrink-0">
      {(member.full_name || '?')[0]?.toUpperCase()}
    </div>
  )
}

export default function TpoDashboard() {
  const [members, setMembers] = useState([])
  const { push } = useToast()

  const load = () => api.get('/api/tpo/pcell-members').then((r) => setMembers(r.data.items))

  useEffect(() => {
    load()
  }, [])

  const act = async (id, action) => {
    await api.post(`/api/tpo/pcell-members/${id}/${action}`)
    push(`Member ${action}d`, 'success')
    load()
  }

  return (
    <div className="space-y-6">
      <h2 className="text-2xl font-semibold">TPO dashboard</h2>
      <StatsCards editable />
      <p className="text-sm text-slate-500">Manage PCELL member accounts and review submitted registration details.</p>
      <div className="bg-white border rounded-xl overflow-x-auto">
        <table className="w-full text-sm">
          <thead className="bg-slate-50 text-left">
            <tr>
              <th className="p-3">Member</th>
              <th className="p-3">Enrollment</th>
              <th className="p-3">Course &amp; Branch</th>
              <th className="p-3">Year / Sem</th>
              <th className="p-3">Mobile</th>
              <th className="p-3">Status</th>
              <th className="p-3">Actions</th>
            </tr>
          </thead>
          <tbody>
            {members.map((m) => (
              <tr key={m.id} className="border-t">
                <td className="p-3">
                  <div className="flex items-center gap-2.5">
                    <MemberAvatar member={m} />
                    <div>
                      <p className="font-medium">{m.full_name}</p>
                      <p className="text-xs text-slate-500">{m.email}</p>
                    </div>
                  </div>
                </td>
                <td className="p-3 whitespace-nowrap">{m.enrollment_number || '—'}</td>
                <td className="p-3">
                  {[m.course, m.branch].filter(Boolean).join(' · ') || '—'}
                </td>
                <td className="p-3 whitespace-nowrap">{m.year_semester || '—'}</td>
                <td className="p-3 whitespace-nowrap">{m.phone || '—'}</td>
                <td className="p-3">{m.status}</td>
                <td className="p-3 space-x-2 whitespace-nowrap">
                  {m.status === 'PENDING' && (
                    <>
                      <button type="button" className="text-emerald-600" onClick={() => act(m.id, 'approve')}>
                        Approve
                      </button>
                      <button type="button" className="text-red-600" onClick={() => act(m.id, 'reject')}>
                        Reject
                      </button>
                    </>
                  )}
                  {m.status === 'ACTIVE' && (
                    <button type="button" className="text-amber-600" onClick={() => act(m.id, 'suspend')}>
                      Suspend
                    </button>
                  )}
                  {m.status === 'SUSPENDED' && (
                    <button type="button" className="text-indigo-600" onClick={() => act(m.id, 'reactivate')}>
                      Reactivate
                    </button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  )
}

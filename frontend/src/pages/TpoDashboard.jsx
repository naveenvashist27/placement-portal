import { useEffect, useState } from 'react'
import api from '../services/api'
import { useToast } from '../components/Toast'
import StatsCards from '../components/StatsCards'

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

  const [showForm, setShowForm] = useState(false)
  const [saving, setSaving] = useState(false)
  const [form, setForm] = useState({ full_name: '', email: '', password: '' })
  const setField = (k) => (e) => setForm((f) => ({ ...f, [k]: e.target.value }))

  const create = async (e) => {
    e.preventDefault()
    setSaving(true)
    try {
      await api.post('/api/tpo/pcell-members', form)
      push('PCELL member created. Share the email and password with them.', 'success')
      setForm({ full_name: '', email: '', password: '' })
      setShowForm(false)
      load()
    } catch (err) {
      const d = err.response?.data?.detail
      push(typeof d === 'string' ? d : 'Could not create member. Check the details (password needs 8+ characters).', 'error')
    } finally {
      setSaving(false)
    }
  }

  return (
    <div className="space-y-6">
      <h2 className="text-2xl font-semibold">TPO dashboard</h2>
      <StatsCards editable />
      <div className="flex items-center justify-between gap-3">
        <p className="text-sm text-slate-500">Manage PCELL member accounts and review platform activity.</p>
        <button
          type="button"
          className="px-3 py-2 rounded-lg bg-indigo-700 text-white text-sm"
          onClick={() => setShowForm((v) => !v)}
        >
          {showForm ? 'Cancel' : '+ Add PCELL member'}
        </button>
      </div>
      {showForm && (
        <form onSubmit={create} className="bg-white border rounded-xl p-4 grid gap-3 md:grid-cols-4 items-end">
          <label className="text-sm">
            Full name
            <input required className="mt-1 w-full border rounded-lg p-2" value={form.full_name} onChange={setField('full_name')} />
          </label>
          <label className="text-sm">
            Email
            <input required type="email" className="mt-1 w-full border rounded-lg p-2" value={form.email} onChange={setField('email')} />
          </label>
          <label className="text-sm">
            Temporary password (min 8)
            <input
              required
              minLength={8}
              type="text"
              className="mt-1 w-full border rounded-lg p-2"
              value={form.password}
              onChange={setField('password')}
            />
          </label>
          <button type="submit" disabled={saving} className="px-3 py-2 rounded-lg bg-emerald-600 text-white text-sm disabled:opacity-60">
            {saving ? 'Creating...' : 'Create member'}
          </button>
        </form>
      )}
      <div className="bg-white border rounded-xl overflow-x-auto">
        <table className="w-full text-sm">
          <thead className="bg-slate-50 text-left">
            <tr>
              <th className="p-3">Name</th>
              <th className="p-3">Email</th>
              <th className="p-3">Status</th>
              <th className="p-3">Actions</th>
            </tr>
          </thead>
          <tbody>
            {members.map((m) => (
              <tr key={m.id} className="border-t">
                <td className="p-3">{m.full_name}</td>
                <td className="p-3">{m.email}</td>
                <td className="p-3">{m.status}</td>
                <td className="p-3 space-x-2">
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

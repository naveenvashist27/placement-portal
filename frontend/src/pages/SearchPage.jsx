import { useEffect, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import api from '../services/api'

export default function SearchPage() {
  const [params] = useSearchParams()
  const q = params.get('q') || ''
  const [data, setData] = useState(null)

  useEffect(() => {
    if (!q) return
    api.get('/api/search', { params: { q } }).then((r) => setData(r.data))
  }, [q])

  if (!q) return <p>Enter a search query from the top bar.</p>
  if (!data) return <p className="text-slate-500">Searching...</p>

  return (
    <div className="space-y-6">
      <h2 className="text-xl font-semibold">Results for “{q}”</h2>
      {[
        ['Companies', data.companies, (c) => `/companies/${c.id}`, 'name'],
        ['Questions', data.questions, (qn) => `/questions?q=${encodeURIComponent(qn.text.slice(0, 30))}`, 'text'],
        ['Experiences', data.experiences, (e) => `/companies/${e.company_id}`, (e) => `Interview experience (Company #${e.company_id})`],
        ['Topics', data.topics, () => '/topics', 'name'],
        ['Skills', data.skills, () => '/skills', 'name'],
        ['Events', data.events, () => '/events', 'title'],
      ].map(([label, items, linkFn, field]) =>
        items?.length ? (
          <section key={label} className="bg-white border rounded-xl p-4">
            <h3 className="font-semibold text-slate-900">{label}</h3>
            <ul className="mt-2 space-y-1.5 text-sm">
              {items.map((item) => {
                const text = typeof field === 'function' ? field(item) : item[field]
                return (
                  <li key={`${label}-${item.id}`}>
                    {linkFn ? (
                      <Link to={linkFn(item)} className="text-indigo-700 hover:underline">
                        {text}
                      </Link>
                    ) : (
                      text
                    )}
                  </li>
                )
              })}
            </ul>
          </section>
        ) : null,
      )}
    </div>
  )
}

import { useEffect, useState } from 'react'
import { errorMessage, usersApi } from '../services/api'
import { useAuth } from '../services/auth'
import type { User } from '../types'
import { useToast } from '../components/Toast'
import { ErrorBanner, Loading, PageHeader } from '../components/ui'

export default function Team() {
  const { user } = useAuth()
  const [users, setUsers] = useState<User[] | null>(null)
  const [err, setErr] = useState('')
  const notify = useToast()
  useEffect(() => { usersApi.list().then(setUsers).catch((e) => setErr(errorMessage(e))) }, [])
  async function change(u: User, role: string) {
    setErr('')
    try { const n = await usersApi.setRole(u.id, role); setUsers((l) => l!.map((x) => (x.id === n.id ? n : x))); notify('success', `${n.username} is now ${n.role}`) } catch (e) { setErr(errorMessage(e)) }
  }
  return (
    <>
      <PageHeader title="Team and roles" sub="Admins manage policies, calibration and roles. Reviewers act on decisions and record outcomes. Analysts upload and analyse." />
      {err && <div className="mb-4"><ErrorBanner message={err} /></div>}
      {!users ? <Loading /> : (
        <div className="overflow-x-auto rounded-lg border border-line bg-white"><table className="w-full text-left text-sm">
          <thead className="border-b border-line bg-slate-50 text-slate-600"><tr><th className="px-3 py-2 font-medium">User</th><th className="px-3 py-2 font-medium">Role</th></tr></thead>
          <tbody>{users.map((u) => (
            <tr key={u.id} className="border-b border-line last:border-0"><td className="px-3 py-2">{u.username}{u.id === user?.id ? ' (you)' : ''}</td>
              <td className="px-3 py-2"><label className="sr-only" htmlFor={`role-${u.id}`}>Role for {u.username}</label>
                <select id={`role-${u.id}`} value={u.role} onChange={(e) => change(u, e.target.value)} className="rounded-md border border-line bg-white px-2 py-1 text-sm"><option value="admin">admin</option><option value="reviewer">reviewer</option><option value="analyst">analyst</option></select></td></tr>))}</tbody></table></div>)}
    </>
  )
}

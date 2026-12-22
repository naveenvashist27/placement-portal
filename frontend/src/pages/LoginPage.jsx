import { useState } from 'react'
import { Link, Navigate, useNavigate } from 'react-router-dom'
import { useAuth } from '../context/AuthContext'
import { useToast } from '../components/Toast'
import GoogleSignInButton from '../components/GoogleSignInButton'
import api from '../services/api'
import campus from '../assets/iips-campus.png'

const logo = '/iips-logo.png' // served from public/, also used as the favicon

const inputCls = 'mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm'
const emptyDetails = { roll_number: '', course: '', batch: '', phone: '' }
const emptyPcellDetails = {
  full_name: '',
  enrollment_number: '',
  course: '',
  branch: '',
  year_semester: '',
  phone: '',
  profile_photo_data: null,
}
const detailFields = [
  ['roll_number', 'Roll number', true],
  ['course', 'Course (e.g. MBA Tech, MCA)', true],
  ['batch', 'Batch (e.g. 2023-2028)', true],
  ['phone', 'Phone (optional)', false],
]
const pcellFields = [
  ['full_name', 'Full Name', 'text', 'Your full name'],
  ['enrollment_number', 'Enrollment Number', 'text', 'e.g. DE2100123'],
  ['course', 'Course', 'text', 'e.g. MBA Tech / MCA'],
  ['branch', 'Branch / Department', 'text', 'e.g. Computer Science / IT'],
  ['year_semester', 'Current Year / Semester', 'text', 'e.g. 4th Year / 7th Sem'],
  ['phone', 'Mobile Number', 'tel', '10-digit mobile number'],
]

function homeFor(role) {
  if (role === 'TPO') return '/tpo'
  if (role === 'PCELL_MEMBER') return '/admin'
  return '/'
}

export default function LoginPage() {
  const { user, login, loginWithToken } = useAuth()
  const { push } = useToast()
  const navigate = useNavigate()
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [loading, setLoading] = useState(false)
  const [showStaff, setShowStaff] = useState(false)
  const [selectedRole, setSelectedRole] = useState('STUDENT')
  // step: 'login' | 'details' | 'pcell-details' | 'pending' | 'rejected'
  const [step, setStep] = useState('login')
  const [credential, setCredential] = useState(null)
  const [googleUser, setGoogleUser] = useState(null)
  const [statusMessage, setStatusMessage] = useState('')
  const [details, setDetails] = useState(emptyDetails)
  const [pcellDetails, setPcellDetails] = useState(emptyPcellDetails)

  if (user) return <Navigate to={homeFor(user.role)} replace />

  const googleSignIn = async (cred, extra, roleOverride, pcellExtra) => {
    const role = roleOverride || selectedRole
    setLoading(true)
    try {
      const { data } = await api.post('/api/auth/google', {
        credential: cred,
        requested_role: role,
        details: extra || null,
        pcell_details: pcellExtra || null,
      })
      if (data.status === 'OK') {
        const u = await loginWithToken(data.access_token)
        push('Welcome back', 'success')
        navigate(homeFor(u.role))
      } else if (data.status === 'DETAILS_REQUIRED') {
        setCredential(cred)
        setGoogleUser({ email: data.email, name: data.full_name, role: data.role || role })
        if ((data.role || role) === 'PCELL_MEMBER') {
          setPcellDetails({ ...emptyPcellDetails, full_name: data.full_name || '' })
          setStep('pcell-details')
        } else {
          setStep('details')
        }
      } else {
        setGoogleUser({ email: data.email, name: data.full_name, role: data.role || role })
        setStatusMessage(data.message || '')
        setStep('pending')
      }
    } catch (err) {
      const raw = err.response?.data?.detail
      const detail = Array.isArray(raw) ? raw[0]?.msg || 'Validation failed' : raw || 'Google sign-in failed'
      push(detail, 'error')
      if (err.response?.status === 403 && detail.toLowerCase().includes('rejected')) {
        setStatusMessage(detail)
        setStep('rejected')
      } else if (step !== 'pcell-details' && step !== 'details') {
        setStep('login')
      }
    } finally {
      setLoading(false)
    }
  }

  const submitDetails = (e) => {
    e.preventDefault()
    googleSignIn(credential, { ...details, phone: details.phone || null }, 'STUDENT')
  }

  const onPhotoChange = (e) => {
    const file = e.target.files?.[0]
    if (!file) return
    if (!['image/png', 'image/jpeg', 'image/webp'].includes(file.type)) {
      push('Profile photo must be PNG, JPEG, or WebP', 'error')
      return
    }
    if (file.size > 2 * 1024 * 1024) {
      push('Profile photo must be 2 MB or smaller', 'error')
      return
    }
    const reader = new FileReader()
    reader.onload = () => setPcellDetails((prev) => ({ ...prev, profile_photo_data: reader.result }))
    reader.readAsDataURL(file)
  }

  const submitPcellDetails = (e) => {
    e.preventDefault()
    const trimmed = {
      ...pcellDetails,
      full_name: pcellDetails.full_name.trim(),
      enrollment_number: pcellDetails.enrollment_number.trim(),
      course: pcellDetails.course.trim(),
      branch: pcellDetails.branch.trim(),
      year_semester: pcellDetails.year_semester.trim(),
      phone: pcellDetails.phone.trim(),
    }
    if (
      !trimmed.full_name ||
      !trimmed.enrollment_number ||
      !trimmed.course ||
      !trimmed.branch ||
      !trimmed.year_semester ||
      !trimmed.phone
    ) {
      push('Please fill in all required fields', 'error')
      return
    }
    const digits = trimmed.phone.replace(/\D/g, '')
    if (digits.length < 10 || digits.length > 15) {
      push('Enter a valid 10 to 15 digit mobile number', 'error')
      return
    }
    googleSignIn(credential, null, 'PCELL_MEMBER', trimmed)
  }

  const submit = async (e) => {
    e.preventDefault()
    setLoading(true)
    try {
      const u = await login(email, password)
      push('Welcome back', 'success')
      navigate(homeFor(u.role))
    } catch (err) {
      push(err.response?.data?.detail || 'Login failed', 'error')
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="min-h-screen flex">
      <div
        className="hidden lg:flex lg:w-1/2 relative text-white bg-cover bg-center"
        style={{ backgroundImage: `url(${campus})` }}
      >
        <div className="absolute inset-0 bg-gradient-to-t from-indigo-950 via-indigo-900/80 to-indigo-900/50" />
        <div className="relative z-10 flex flex-col justify-between p-12 w-full">
          <img src={logo} alt="IIPS DAVV logo" className="h-28 w-28 rounded-full bg-white p-2 object-contain shadow-lg" />
          <div>
            <p className="text-amber-300 uppercase tracking-widest text-xs font-medium">Training &amp; Placement Cell</p>
            <h1 className="text-4xl font-bold mt-2 leading-tight">International Institute of Professional Studies</h1>
            <p className="text-lg mt-2 text-indigo-100">Devi Ahilya Vishwavidyalaya, Indore</p>
            <p className="mt-6 text-indigo-200 italic">तमसो मा ज्योतिर्गमय</p>
          </div>
        </div>
      </div>

      <div className="flex-1 flex items-center justify-center bg-slate-50 px-4 py-10">
        <div className="w-full max-w-md">
          <div className="lg:hidden flex items-center gap-3 mb-6">
            <img src={logo} alt="IIPS DAVV logo" className="h-16 w-16 object-contain" />
            <div className="leading-tight">
              <p className="font-semibold text-indigo-900">IIPS, DAVV Indore</p>
              <p className="text-xs text-slate-500">Training &amp; Placement Portal</p>
            </div>
          </div>
          <div className="bg-white rounded-2xl shadow-xl border-t-4 border-amber-400 p-8">
            <h1 className="text-2xl font-semibold text-indigo-900">Placement Portal</h1>

            {step === 'login' && (
              <>
                <p className="text-sm text-slate-500 mt-1">Choose your role and sign in with Google</p>
                <div className="mt-4 grid grid-cols-2 gap-2" role="group" aria-label="Select sign-in role">
                  <button
                    type="button"
                    onClick={() => setSelectedRole('STUDENT')}
                    className={`rounded-lg border px-3 py-2.5 text-sm font-medium transition ${
                      selectedRole === 'STUDENT'
                        ? 'border-indigo-600 bg-indigo-50 text-indigo-900'
                        : 'border-slate-200 bg-white text-slate-600 hover:bg-slate-50'
                    }`}
                  >
                    Continue as Student
                  </button>
                  <button
                    type="button"
                    onClick={() => setSelectedRole('PCELL_MEMBER')}
                    className={`rounded-lg border px-3 py-2.5 text-sm font-medium transition ${
                      selectedRole === 'PCELL_MEMBER'
                        ? 'border-indigo-600 bg-indigo-50 text-indigo-900'
                        : 'border-slate-200 bg-white text-slate-600 hover:bg-slate-50'
                    }`}
                  >
                    Continue as PCELL Member
                  </button>
                </div>
                <div className="mt-5">
                  <GoogleSignInButton onCredential={(c) => googleSignIn(c)} onError={(m) => push(m, 'error')} />
                </div>
                <p className="mt-4 text-xs text-slate-500 text-center">
                  {selectedRole === 'PCELL_MEMBER'
                    ? 'First-time PCELL members will be placed in pending status until approved by the TPO.'
                    : 'First time? Sign in with Google and send your request. Once the placement cell approves it, you can sign in and use the portal.'}
                </p>

                <div className="mt-8 border-t pt-4">
                  <button type="button" onClick={() => setShowStaff((v) => !v)} className="text-sm text-indigo-600">
                    {showStaff ? 'Hide staff login' : 'TPO / PCELL staff login'}
                  </button>
                  {showStaff && (
                    <form onSubmit={submit} className="mt-4 space-y-4">
                      <div>
                        <label className="text-sm font-medium text-slate-700">Email</label>
                        <input type="email" value={email} onChange={(e) => setEmail(e.target.value)} className={inputCls} required />
                      </div>
                      <div>
                        <label className="text-sm font-medium text-slate-700">Password</label>
                        <input
                          type="password"
                          value={password}
                          onChange={(e) => setPassword(e.target.value)}
                          className={inputCls}
                          required
                        />
                      </div>
                      <button
                        type="submit"
                        disabled={loading}
                        className="w-full rounded-lg bg-indigo-600 text-white py-2.5 text-sm font-medium hover:bg-indigo-700 disabled:opacity-60"
                      >
                        {loading ? 'Signing in...' : 'Sign in'}
                      </button>
                      <Link to="/forgot-password" className="text-sm text-indigo-600 inline-block">
                        Forgot password?
                      </Link>
                    </form>
                  )}
                </div>
              </>
            )}

            {step === 'details' && (
              <form onSubmit={submitDetails} className="mt-2 space-y-4">
                <p className="text-sm text-slate-500">
                  Welcome, <span className="font-medium text-slate-700">{googleUser?.name}</span> ({googleUser?.email}). Tell
                  the placement cell who you are so they can approve your access.
                </p>
                {detailFields.map(([key, label, required]) => (
                  <div key={key}>
                    <label className="text-sm font-medium text-slate-700">{label}</label>
                    <input
                      value={details[key]}
                      onChange={(e) => setDetails({ ...details, [key]: e.target.value })}
                      className={inputCls}
                      required={required}
                    />
                  </div>
                ))}
                <button
                  type="submit"
                  disabled={loading}
                  className="w-full rounded-lg bg-indigo-600 text-white py-2.5 text-sm font-medium hover:bg-indigo-700 disabled:opacity-60"
                >
                  {loading ? 'Sending...' : 'Send request to PCELL'}
                </button>
                <button type="button" onClick={() => setStep('login')} className="text-sm text-slate-500">
                  Cancel
                </button>
              </form>
            )}

            {step === 'pcell-details' && (
              <form onSubmit={submitPcellDetails} className="mt-2 space-y-3">
                <p className="text-sm text-slate-500">
                  Complete your PCELL Member profile so the TPO can verify and approve your access.
                </p>
                <div>
                  <label className="text-sm font-medium text-slate-700">College Email</label>
                  <input
                    type="email"
                    value={googleUser?.email || ''}
                    readOnly
                    disabled
                    className={`${inputCls} bg-slate-100 text-slate-600 cursor-not-allowed`}
                  />
                </div>
                {pcellFields.map(([key, label, type, placeholder]) => (
                  <div key={key}>
                    <label className="text-sm font-medium text-slate-700">
                      {label} <span className="text-red-500">*</span>
                    </label>
                    <input
                      type={type}
                      placeholder={placeholder}
                      value={pcellDetails[key]}
                      onChange={(e) => setPcellDetails({ ...pcellDetails, [key]: e.target.value })}
                      className={inputCls}
                      required
                    />
                  </div>
                ))}
                <div>
                  <label className="text-sm font-medium text-slate-700">Profile Photo (optional)</label>
                  <input
                    type="file"
                    accept="image/png,image/jpeg,image/webp"
                    onChange={onPhotoChange}
                    className="mt-1 block w-full text-xs text-slate-600 file:mr-3 file:rounded-lg file:border-0 file:bg-indigo-50 file:px-3 file:py-1.5 file:text-xs file:font-medium file:text-indigo-700"
                  />
                  {pcellDetails.profile_photo_data && (
                    <div className="mt-2 flex items-center gap-3">
                      <img
                        src={pcellDetails.profile_photo_data}
                        alt="Profile preview"
                        className="h-12 w-12 rounded-full object-cover border"
                      />
                      <button
                        type="button"
                        onClick={() => setPcellDetails({ ...pcellDetails, profile_photo_data: null })}
                        className="text-xs text-red-600"
                      >
                        Remove photo
                      </button>
                    </div>
                  )}
                </div>
                <button
                  type="submit"
                  disabled={loading}
                  className="w-full rounded-lg bg-indigo-600 text-white py-2.5 text-sm font-medium hover:bg-indigo-700 disabled:opacity-60"
                >
                  {loading ? 'Submitting...' : 'Submit PCELL request to TPO'}
                </button>
                <button type="button" onClick={() => setStep('login')} className="text-sm text-slate-500">
                  Cancel
                </button>
              </form>
            )}

            {step === 'pending' && (
              <div className="mt-4 space-y-3">
                <p className="text-sm font-medium text-amber-700">Approval Pending</p>
                <p className="text-sm text-slate-700">
                  {statusMessage ||
                    (googleUser?.role === 'PCELL_MEMBER'
                      ? `Your PCELL Member access request for ${googleUser?.email} has been sent to the TPO.`
                      : `Your request for ${googleUser?.email} has been sent to the placement cell.`)}
                </p>
                <p className="text-sm text-slate-500">
                  {googleUser?.role === 'PCELL_MEMBER'
                    ? 'Come back and sign in with Google once the TPO approves your request.'
                    : 'Come back and sign in with Google once it is approved. You do not need to sign up again.'}
                </p>
                <button type="button" onClick={() => setStep('login')} className="text-sm text-indigo-600">
                  Back to sign in
                </button>
              </div>
            )}

            {step === 'rejected' && (
              <div className="mt-4 space-y-3">
                <p className="text-sm font-medium text-red-700">Access Request Rejected</p>
                <p className="text-sm text-slate-700">{statusMessage}</p>
                <button type="button" onClick={() => setStep('login')} className="text-sm text-indigo-600">
                  Back to sign in
                </button>
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  )
}

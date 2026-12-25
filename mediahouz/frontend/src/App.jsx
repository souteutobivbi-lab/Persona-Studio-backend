import { useEffect } from 'react'
import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom'
import { useAuth } from './store/auth'
import { useApp } from './store/app'

import Landing    from './pages/Landing'
import Login      from './pages/Login'
import Register   from './pages/Register'
import AppShell   from './components/AppShell'
import Dashboard  from './pages/Dashboard'
import Videos     from './pages/Videos'
import Scripts    from './pages/Scripts'
import Personas   from './pages/Personas'
import Templates  from './pages/Templates'
import Styles     from './pages/Styles'
import Voices     from './pages/Voices'
import Create     from './pages/Create'
import Account    from './pages/Account'

function RequireAuth({ children }) {
  const { user, loading } = useAuth()
  if (loading) return <div style={{ display:'flex', alignItems:'center', justifyContent:'center', height:'100vh' }}><div className="spinner" /></div>
  if (!user)   return <Navigate to="/login" replace />
  return children
}

export default function App() {
  const { hydrate } = useAuth()
  const { theme, setTheme } = useApp()

  // Hydrate auth on mount
  useEffect(() => { hydrate() }, [])

  // Apply saved theme on mount
  useEffect(() => { setTheme(theme) }, [])

  return (
    <BrowserRouter>
      <Routes>
        {/* Public */}
        <Route path="/"         element={<Landing />} />
        <Route path="/login"    element={<Login />} />
        <Route path="/register" element={<Register />} />

        {/* Protected — wrapped in the sidebar shell */}
        <Route path="/app" element={<RequireAuth><AppShell /></RequireAuth>}>
          <Route index                element={<Dashboard />} />
          <Route path="videos"        element={<Videos />} />
          <Route path="scripts"       element={<Scripts />} />
          <Route path="personas"      element={<Personas />} />
          <Route path="templates"     element={<Templates />} />
          <Route path="styles"        element={<Styles />} />
          <Route path="voices"        element={<Voices />} />
          <Route path="create"        element={<Create />} />
          <Route path="account"       element={<Account />} />
        </Route>

        {/* Fallback */}
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </BrowserRouter>
  )
}

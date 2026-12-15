import type { ReactNode } from 'react'
import { Navigate, RouterProvider, createBrowserRouter } from 'react-router'
import { AuthProvider, useAuth } from './lib/auth'
import Forgot from './pages/Forgot'
import GoalNew from './pages/GoalNew'
import Reset from './pages/Reset'
import Login from './pages/Login'
import Plan from './pages/Plan'
import Settings from './pages/Settings'
import SignUp from './pages/SignUp'
import Today from './pages/Today'
import Upgrade from './pages/Upgrade'
import Welcome from './pages/Welcome'

// Pages behind login. Logged-out visitors are sent to the login screen.
function Protected({ children }: { children: ReactNode }) {
  const { user, loading } = useAuth()
  if (loading) return <div className="min-h-dvh bg-bg" aria-busy="true" />
  return user ? children : <Navigate to="/login" replace />
}

function Public({ children }: { children: ReactNode }) {
  const { loading } = useAuth()
  return loading ? <div className="min-h-dvh bg-bg" aria-busy="true" /> : children
}

const router = createBrowserRouter([
  { path: '/', element: <Public><Welcome /></Public> },
  { path: '/signup', element: <Public><SignUp /></Public> },
  { path: '/login', element: <Public><Login /></Public> },
  { path: '/forgot', element: <Public><Forgot /></Public> },
  { path: '/reset', element: <Public><Reset /></Public> },
  { path: '/today', element: <Protected><Today /></Protected> },
  { path: '/goals/new', element: <Protected><GoalNew /></Protected> },
  { path: '/plan', element: <Protected><Plan /></Protected> },
  { path: '/settings', element: <Protected><Settings /></Protected> },
  { path: '/upgrade', element: <Protected><Upgrade /></Protected> },
  { path: '*', element: <Navigate to="/" replace /> },
])

export default function App() {
  return (
    <AuthProvider>
      <RouterProvider router={router} />
    </AuthProvider>
  )
}

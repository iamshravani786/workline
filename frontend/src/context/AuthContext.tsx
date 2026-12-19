import React, { createContext, useContext, useEffect, useState } from 'react'
import { apiFetch } from '../api'
import { Employee } from '../types'

interface AuthContextValue {
  users: Employee[]
  currentUser: Employee | null
  setCurrentUserId: (id: string) => void
  loading: boolean
}

const AuthContext = createContext<AuthContextValue>({
  users: [],
  currentUser: null,
  setCurrentUserId: () => {},
  loading: true,
})

export const AuthProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [users, setUsers] = useState<Employee[]>([])
  const [userId, setUserId] = useState<string>(() => localStorage.getItem('workline_demo_user_id') || 'E14')
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    apiFetch<{ items: Employee[] }>('/api/users')
      .then((res) => {
        setUsers(res.items)
        if (!res.items.some((u) => u.id === userId) && res.items.length > 0) {
          const fallback = res.items.find((u) => u.id === 'E14') || res.items[0]
          setUserId(fallback.id)
          localStorage.setItem('workline_demo_user_id', fallback.id)
        }
      })
      .catch(() => {})
      .finally(() => setLoading(false))
  }, [])

  const setCurrentUserId = (id: string) => {
    setUserId(id)
    localStorage.setItem('workline_demo_user_id', id)
  }

  const currentUser = users.find((u) => u.id === userId) || null

  return (
    <AuthContext.Provider value={{ users, currentUser, setCurrentUserId, loading }}>
      {children}
    </AuthContext.Provider>
  )
}

export const useAuth = () => useContext(AuthContext)

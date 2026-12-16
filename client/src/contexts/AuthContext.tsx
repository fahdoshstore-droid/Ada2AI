/**
 * AuthContext - React Context for Supabase Authentication
 * Simplified: no double-setLoading race, immediate auth state
 */
import React, { createContext, useContext, useEffect, useState, useRef } from 'react'
import { User, Session } from '@supabase/supabase-js'
import { supabase } from '@/lib/supabase'

interface AuthContextType {
  user: User | null
  session: Session | null
  loading: boolean
  signUp: (email: string, password: string, metadata?: Record<string, unknown>) => Promise<{ error: Error | null }>
  signIn: (email: string, password: string) => Promise<{ error: Error | null }>
  signOut: () => Promise<{ error: Error | null }>
}

const AuthContext = createContext<AuthContextType | undefined>(undefined)

const INITIAL_SESSION_TIMEOUT_MS = 8_000

export const AuthProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [user, setUser] = useState<User | null>(null)
  const [session, setSession] = useState<Session | null>(null)
  const [loading, setLoading] = useState(true)
  const resolved = useRef(false)
  const sessionGeneration = useRef(0)

  useEffect(() => {
    let cancelled = false
    let subscription: ReturnType<typeof supabase.auth.onAuthStateChange>['data']['subscription'] | undefined

    const applySession = (nextSession: Session | null) => {
      if (cancelled) return
      setSession(nextSession)
      setUser(nextSession?.user ?? null)
      resolved.current = true
      setLoading(false)
    }

    // A network/storage failure must not leave route guards loading forever.
    const initialSessionTimeout = window.setTimeout(() => {
      if (!resolved.current) applySession(null)
    }, INITIAL_SESSION_TIMEOUT_MS)

    const initialize = async () => {
      const initializationGeneration = sessionGeneration.current
      try {
        // Do not register the auth listener until initial storage restoration
        // completes. This avoids competing session reads during startup.
        const { data: { session: initialSession } } = await supabase.auth.getSession()
        if (cancelled) return
        if (sessionGeneration.current === initializationGeneration) {
          applySession(initialSession)
        }
      } catch {
        if (cancelled) return
        if (sessionGeneration.current === initializationGeneration) {
          applySession(null)
        }
      }

      if (cancelled) return
      const { data } = supabase.auth.onAuthStateChange((_event, nextSession) => {
        // Keep this callback synchronous: no Supabase calls or profile reads.
        // useProfile reacts to the committed user state after this returns.
        sessionGeneration.current += 1
        applySession(nextSession)
      })
      subscription = data.subscription
    }

    void initialize()

    return () => {
      cancelled = true
      window.clearTimeout(initialSessionTimeout)
      subscription?.unsubscribe()
    }
  }, [])

  const signUp = async (email: string, password: string, metadata?: Record<string, unknown>) => {
    const { error } = await supabase.auth.signUp({
      email,
      password,
      options: { data: metadata },
    })
    return { error }
  }

  const signIn = async (email: string, password: string) => {
    const { error } = await supabase.auth.signInWithPassword({ email, password })
    return { error }
  }

  const signOut = async () => {
    sessionGeneration.current += 1
    try {
      const { error } = await supabase.auth.signOut()
      // Supabase normally emits SIGNED_OUT. Keep the UI consistent if that
      // event is delayed or unavailable after a successful sign-out.
      if (!error) {
        setSession(null)
        setUser(null)
      }
      return { error }
    } finally {
      setLoading(false)
    }
  }

  return (
    <AuthContext.Provider value={{ user, session, loading, signUp, signIn, signOut }}>
      {children}
    </AuthContext.Provider>
  )
}

export const useAuth = () => {
  const context = useContext(AuthContext)
  if (context === undefined) {
    throw new Error('useAuth must be used within an AuthProvider')
  }
  return context
}

export default AuthContext

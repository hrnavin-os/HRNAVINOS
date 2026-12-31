import { Link } from 'react-router-dom'
import { Button } from '@/components/ui/Button'
import { useAuth } from '@/hooks/useAuth'

/** Out of an error page: home for somebody signed in, the login otherwise. */
export function WayBack() {
  const { user, isLoading } = useAuth()
  // Not known yet: a button that changes its mind is worse than one a beat late.
  if (isLoading) return null
  const label = !user ? 'Go to login' : user.role === 'Student' ? 'Back to home' : 'Back to dashboard'
  return (
    <Link to={user ? '/' : '/login'}>
      <Button className="mt-2">{label}</Button>
    </Link>
  )
}

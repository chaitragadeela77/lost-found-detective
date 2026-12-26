import { Link } from 'react-router'
import { Compass } from 'lucide-react'
import { Button, EmptyState } from '@/components/ui'

export function NotFoundPage() {
  return (
    <div className="mx-auto flex w-full max-w-2xl flex-1 items-center justify-center py-12">
      <EmptyState
        icon={<Compass className="h-6 w-6" />}
        title="Page not found"
        description="That link doesn't match a page on Lost & Found Detective."
        action={
          <Link to="/">
            <Button variant="primary">Back to Home</Button>
          </Link>
        }
        className="w-full"
      />
    </div>
  )
}

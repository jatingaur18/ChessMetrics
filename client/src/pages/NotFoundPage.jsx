import { Link } from 'react-router-dom'
import { Empty } from '../components/ui/States.jsx'

export default function NotFoundPage() {
  return (
    <Empty title="Page not found">
      <Link to="/" className="text-accent underline">
        Back to overview
      </Link>
    </Empty>
  )
}

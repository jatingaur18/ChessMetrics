// Move label metadata. Our own palette and lucide icons; deliberately not
// Chess.com's glyphs or colours.
import {
  BookOpen,
  Check,
  CircleHelp,
  Crosshair,
  Lock,
  OctagonX,
  Sparkles,
  Star,
  ThumbsUp,
  TriangleAlert,
  Zap,
} from 'lucide-react'

export const LABELS = {
  brilliant: { name: 'Brilliant', short: '!!', icon: Sparkles, bg: '#9333ea', fg: '#ffffff' },
  great: { name: 'Great', short: '!', icon: Zap, bg: '#0369a1', fg: '#ffffff' },
  best: { name: 'Best', short: '★', icon: Star, bg: '#047857', fg: '#ffffff' },
  excellent: { name: 'Excellent', short: '+', icon: ThumbsUp, bg: '#3f7d20', fg: '#ffffff' },
  good: { name: 'Good', short: '✓', icon: Check, bg: '#5b6b2e', fg: '#ffffff' },
  book: { name: 'Book', short: 'B', icon: BookOpen, bg: '#6d6358', fg: '#ffffff' },
  forced: { name: 'Forced', short: '→', icon: Lock, bg: '#56627a', fg: '#ffffff' },
  inaccuracy: { name: 'Inaccuracy', short: '?!', icon: CircleHelp, bg: '#a16207', fg: '#ffffff' },
  mistake: { name: 'Mistake', short: '?', icon: TriangleAlert, bg: '#d4500f', fg: '#ffffff' },
  miss: { name: 'Miss', short: '×', icon: Crosshair, bg: '#be185d', fg: '#ffffff' },
  blunder: { name: 'Blunder', short: '??', icon: OctagonX, bg: '#b91c1c', fg: '#ffffff' },
}

export const LABEL_ORDER = [
  'brilliant', 'great', 'best', 'excellent', 'good', 'book', 'forced', 'inaccuracy', 'mistake', 'miss', 'blunder',
]

export const BAD_LABELS = new Set(['inaccuracy', 'mistake', 'miss', 'blunder'])

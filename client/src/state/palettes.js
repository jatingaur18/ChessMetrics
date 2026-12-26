// The 8 selectable colour themes (colorhunt palettes, darkest colour first).
// scripts/gen-themes.mjs turns these into src/themes.generated.css; run it after editing.
export const PALETTES = [
  { id: 'midnight', name: 'Midnight', colors: ['#010736', '#0d1c42', '#22396f', '#fcf1d0'] },
  { id: 'forest', name: 'Forest', colors: ['#092328', '#12544f', '#2a835f', '#8bbb92'] },
  { id: 'clay', name: 'Clay', colors: ['#0f3040', '#464858', '#a56f63', '#d99b7f'] },
  { id: 'harbor', name: 'Harbor', colors: ['#1b3c53', '#234c6a', '#456882', '#d2c1b6'] },
  { id: 'moss', name: 'Moss', colors: ['#1a3636', '#40534c', '#677d6a', '#d6bd98'] },
  { id: 'charcoal', name: 'Charcoal', colors: ['#1e201e', '#3c3d37', '#697565', '#ecdfcc'] },
  { id: 'slate', name: 'Slate', colors: ['#35374b', '#344955', '#50727b', '#78a083'] },
  { id: 'lagoon', name: 'Lagoon', colors: ['#092635', '#1b4242', '#5c8374', '#9ec8b9'] },
]

export const DEFAULT_PALETTE = PALETTES[0].id

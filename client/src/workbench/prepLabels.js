import { Chess } from 'chess.js'
export { params } from './data.js'
export function playMoveLabel(fen, uci) {
  return new Chess(fen).move(uci).san
}

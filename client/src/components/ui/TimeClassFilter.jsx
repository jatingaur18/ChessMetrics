import Segmented from './Segmented.jsx'
import { TIME_CLASSES, titleCase } from '../../lib/format.js'

const OPTIONS = [{ value: '', label: 'All' }, ...TIME_CLASSES.map((t) => ({ value: t, label: titleCase(t) }))]

export default function TimeClassFilter({ value, onChange }) {
  return <Segmented label="Time class" value={value || ''} onChange={onChange} options={OPTIONS} />
}

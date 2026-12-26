import { useState } from 'react'
import { usePlan } from '../api/hooks.js'
import { adaptPlan } from '../adapters/plan.js'
import { usePlayerId } from '../state/player.js'
import { readStorage, writeStorage } from '../lib/storage.js'
import PageHeader from '../components/ui/PageHeader.jsx'
import Panel from '../components/ui/Panel.jsx'
import { Empty, QueryState } from '../components/ui/States.jsx'
import { DrillLink } from '../components/WeaknessCard.jsx'

export default function PlanPage() {
  const q = usePlan()
  const player = usePlayerId()
  return (
    <div>
      <PageHeader title="Weekly plan" description="Your top weaknesses this week, each with a daily drill. Tick tasks off as you go; ticks are saved on this device." />
      <QueryState query={q} isEmpty={(d) => !adaptPlan(d).items.length} empty={<Empty title="No plan yet">Your plan appears once enough games are analysed to rank weaknesses.</Empty>}>
        {(raw) => {
          const plan = adaptPlan(raw)
          return <PlanBody key={`${player}:${plan.week}`} plan={plan} storageKey={`cm.plan.${player}.${plan.week}`} />
        }}
      </QueryState>
    </div>
  )
}

function PlanBody({ plan, storageKey }) {
  const [checked, setChecked] = useState(() => {
    const saved = readStorage(storageKey, [])
    return new Set(Array.isArray(saved) ? saved : [])
  })
  const allTasks = plan.items.flatMap((i) => i.tasks)
  const doneCount = allTasks.filter((t) => checked.has(t.id)).length

  const toggle = (id) =>
    setChecked((prev) => {
      const next = new Set(prev)
      if (next.has(id)) next.delete(id)
      else next.add(id)
      writeStorage(storageKey, [...next])
      return next
    })

  return (
    <div className="space-y-4">
      <p className="text-sm text-fg3">
        Week {plan.week} · {doneCount} of {allTasks.length} tasks done
      </p>
      {plan.items.map((item, i) => (
        <Panel key={item.id} title={`Focus ${i + 1}`}>
          <h2 className="text-base font-semibold text-fg">{item.title}</h2>
          {item.why && <p className="text-sm text-fg2 mt-1">{item.why}</p>}
          <ul className="mt-3 space-y-2">
            {item.tasks.map((t) => {
              const id = `task-${t.id}`
              const isDone = checked.has(t.id)
              return (
                <li key={t.id} className="flex flex-wrap items-center gap-3 border border-line rounded-md px-3 py-2 bg-inset">
                  <input id={id} type="checkbox" className="w-4 h-4 accent-[var(--accent)]" checked={isDone} onChange={() => toggle(t.id)} />
                  <label htmlFor={id} className={`text-sm flex-1 min-w-40 ${isDone ? 'line-through text-fg3' : 'text-fg'}`}>
                    {t.label}
                    {t.quota ? <span className="text-fg3"> · {t.quota} a day</span> : null}
                  </label>
                  <DrillLink link={t.link} className="btn text-xs py-1" />
                </li>
              )
            })}
          </ul>
        </Panel>
      ))}
    </div>
  )
}

import { atom, read, update } from 'claude-code'
import type { Register } from 'claude-code'

import type { AgentRow, RunLine, TaskView } from '../types'   // the contract in types/index.d.ts

const PANE = 'shipwright-live'

// Change a tag when a row's fields change: it declines what an earlier
// version stored, which outlives a reload.
const tasks = atom({ plugin: 'shipwright', key: 'tasks' } as const, [], { shape: 'tasks-1' })
const agents = atom({ plugin: 'shipwright', key: 'agents' } as const, [], { shape: 'agents-1' })
const runs = atom({ plugin: 'shipwright', key: 'runs' } as const, [], { shape: 'runs-2' })
// Tasks whose pane was opened for the person already: a task opens it once, and closing it stays closed.
const opened = atom({ plugin: 'shipwright', key: 'opened' } as const, [], { shape: 'opened-1' })

const FRESH_S = 900   // a task touched in the last 15 minutes is one being worked on now

const LIVE = ['running', 'queued', 'awaiting_human']
const MARK = { done: '✔', now: '●', todo: '○' } as const
const RESULT = { pass: '✔', fail: '✖', unverified: '?', pending: '·' } as const

// `shipwright-driver list` prints one line per run: id, state, cost, then text.
const parseRuns = (out: string): RunLine[] =>
  out
    .split('\n')
    .map(line => line.trim())
    .filter(Boolean)
    .reverse()
    .slice(0, 4)
    .map(line => {
      const m = line.match(/^(\S+)\s+(\S+)\s+(.*)$/)
      return m ? { id: m[1], status: m[2], text: m[3] } : { id: '', status: '', text: line }
    })

const parseTasks = (out: string): TaskView[] => {
  try {
    const list = JSON.parse(out)
    return Array.isArray(list) ? list.slice(0, 3) : []
  } catch {
    return []
  }
}

const clip = (text: string, n: number) => (text.length > n ? `${text.slice(0, n - 1)}…` : text)

export const register: Register = on => {
  on('session.start', async ($, e, next) => {
    await $.command.register({
      name: 'shipwright-live',
      description: 'Show what the Shipwright delivery is doing, live',
    })

    const refresh = async () => {
      // the plugin's own folder, not PATH: a mod's process does not get the plugin's bin on PATH
      const bin = `${$.plugin.root}/bin`
      const status = await $.process.run([`${bin}/shipwright`, 'status', '--json'])
      const list = status.exitCode === 0 ? parseTasks(status.stdout) : []
      const driver = await $.process.run([`${bin}/shipwright-driver`, 'list'])
      const driven = driver.exitCode === 0 ? parseRuns(driver.stdout) : []
      const loops = await $.agent.list()
      const working: AgentRow[] = loops
        .filter(a => a.status === 'running' || a.status === 'waiting')
        .map(a => ({ id: a.id, type: a.type, description: a.description, status: a.status }))

      await update($, tasks, () => list)
      await update($, runs, () => driven)
      await update($, agents, () => working)

      const task = list.find(t => t.status === 'active') ?? list[0]
      // As soon as a task starts, show the pane (once per task, never again if the person closes it).
      const fresh = list.find(t => t.status === 'active' && t.age_s < FRESH_S)
      if (fresh && !(await read($, opened)).includes(fresh.ticket)) {
        await update($, opened, seen => [...seen, fresh.ticket].slice(-20))
        void $.ui.open({ id: PANE, title: 'Shipwright' })
      }
      const waiting = driven.find(r => r.status === 'awaiting_human')
      const done = task ? task.criteria.filter(c => c.result === 'pass').length : 0
      $.ui.status(
        waiting
          ? `ship ${waiting.id.slice(-4)} WAITING FOR YOU: ${clip(waiting.text, 50)}`
          : task && task.status === 'active'
            ? `ship ${task.ticket} · ${task.phase} · AC ${done}/${task.criteria.length}` +
              (working.length ? ` · ${working.length} agent${working.length > 1 ? 's' : ''}` : '')
            : working.length
              ? `ship · ${working.length} agent${working.length > 1 ? 's' : ''} working`
              : 'shipwright: idle',
      )
    }

    $.clock.every(4000, refresh)
    void refresh()

    return next(e)
  })

  on('command.run', { command: 'shipwright-live' }, async $ => {
    await $.ui.open({ id: PANE, title: 'Shipwright' })

    return { text: 'Shipwright pane opened.' }
  })

  on('ui.render', { component: 'Pane', requestId: PANE }, async ($, e) => {
    const { Box, Text } = $.ui.resolve(e)
    const list = await read($, tasks)
    const working = await read($, agents)
    const driven = await read($, runs)
    const wide = Math.max(20, (e.props?.bodyColumns ?? 60) - 2)
    const rows = e.viewport?.rows ?? 30
    const task = list.find(t => t.status === 'active') ?? list[0]

    return (
      <Box flexDirection="column" paddingX={1} gap={1}>
        {!task && <Text dimColor>No Shipwright task yet. Give a ticket to /shipwright:ship.</Text>}

        {task && (
          <Box flexDirection="column">
            <Text bold color="claude">
              ◆ {task.ticket}
              <Text dimColor>
                {'  '}
                {task.kind} · {task.route || 'route ?'}
                {task.status === 'done' ? ' · done' : ''}
              </Text>
            </Text>
            <Box flexDirection="row" flexWrap="wrap" columnGap={1}>
              {task.steps.map(s => (
                <Text
                  color={s.state === 'done' ? 'success' : s.state === 'now' ? 'warning' : 'inactive'}
                  bold={s.state === 'now'}
                >
                  {MARK[s.state]} {s.name}
                </Text>
              ))}
            </Box>
          </Box>
        )}

        {task && task.criteria.length > 0 && (
          <Box flexDirection="column">
            <Text bold>Criteria</Text>
            {task.criteria.map(c => (
              <Text
                color={c.result === 'pass' ? 'success' : c.result === 'fail' ? 'error' : undefined}
                dimColor={c.result === 'pending'}
              >
                {RESULT[c.result as keyof typeof RESULT] ?? '·'} AC{c.n} {clip(c.text, wide - 8)}
              </Text>
            ))}
          </Box>
        )}

        {task && (task.gates.length > 0 || Object.values(task.reviews).some(Boolean)) && (
          <Box flexDirection="column">
            {task.gates.length > 0 && (
              <Text>
                <Text bold>Gates </Text>
                {task.gates.map(g => (
                  <Text color={g.status === 'pass' ? 'success' : g.status === 'fail' ? 'error' : 'inactive'}>
                    {RESULT[g.status as keyof typeof RESULT]} {g.name}{'  '}
                  </Text>
                ))}
              </Text>
            )}
            <Text>
              <Text bold>Reviews </Text>
              {Object.entries(task.reviews).map(([k, v]) => (
                <Text color={v ? 'success' : 'inactive'}>
                  {v ? '✔' : '○'} {k}{'  '}
                </Text>
              ))}
            </Text>
          </Box>
        )}

        <Box flexDirection="column">
          <Text bold>Agents</Text>
          {working.length === 0 && <Text dimColor>none running</Text>}
          {working.slice(0, 6).map(a => (
            <Text color="warning">
              ● {a.type}
              <Text dimColor> {clip(a.description || a.status, wide - a.type.length - 4)}</Text>
            </Text>
          ))}
        </Box>

        {task && task.scratchpad.length > 0 && (
          <Box flexDirection="column">
            <Text bold>Decisions</Text>
            {task.scratchpad.slice(-Math.max(2, Math.min(5, rows - 24))).map(l => (
              <Text dimColor>· {clip(l.replace(/^\d{4}-\d{2}-\d{2} /, ''), wide - 2)}</Text>
            ))}
          </Box>
        )}

        {task && task.pr && <Text color="success">PR {task.pr}</Text>}
        {task && task.status === 'active' && task.next && (
          <Text dimColor>next: {clip(task.next, wide * 2)}</Text>
        )}

        {driven.some(r => LIVE.includes(r.status)) && (
          <Box flexDirection="column">
            <Text bold>Unattended runs</Text>
            {driven.filter(r => LIVE.includes(r.status)).map(r => (
              <Text color={r.status === 'awaiting_human' ? 'warning' : undefined}>
                {r.id.slice(-4)} {r.status === 'awaiting_human' ? 'WAITING FOR YOU' : r.status}
                <Text dimColor> {clip(r.text, wide - 24)}</Text>
              </Text>
            ))}
          </Box>
        )}
      </Box>
    )
  })
}

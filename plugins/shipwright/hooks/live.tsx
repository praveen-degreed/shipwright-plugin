import { atom, read, update } from 'claude-code'
import type { Register } from 'claude-code'

import type { RunLine } from '../types'                // the contract in types/index.d.ts

const PANE = 'shipwright-live'
// Change the tag when a line's fields change: it declines what an earlier
// version stored, which outlives a reload.
const runs = atom({ plugin: 'shipwright', key: 'runs' } as const, [], {
  shape: 'runs-1',
})

// What the focused run has said and done, newest last.
const story = atom({ plugin: 'shipwright', key: 'story' } as const, [], {
  shape: 'story-1',
})

const LIVE = ['running', 'queued', 'awaiting_human']

// `shipwright-driver list` prints one line per run: id, state, cost, then the
// last action or the checkpoint title.
const parse = (out: string): RunLine[] =>
  out
    .split('\n')
    .map(line => line.trim())
    .filter(Boolean)
    .reverse()                                           // the list is oldest first: newest on top
    .slice(0, 8)
    .map(line => {
      const m = line.match(/^(\S+)\s+(\S+)\s+(.*)$/)
      return m
        ? { id: m[1], status: m[2], text: m[3] }
        : { id: '', status: '', text: line }
    })

export const register: Register = on => {
  on('session.start', async ($, e, next) => {
    await $.command.register({
      name: 'shipwright-live',
      description: 'Show what the Shipwright driver runs are doing, live',
    })

    const refresh = async () => {
      // the plugin's own folder, not PATH: a mod's process does not get the plugin's bin on PATH
      const ran = await $.process.run([`${$.plugin.root}/bin/shipwright-driver`, 'list'])
      if (ran.exitCode !== 0) {
        $.ui.status(`shipwright-live: the driver did not run (exit ${ran.exitCode})`)
        return
      }
      const list = parse(ran.stdout)
      await update($, runs, () => list)
      const live = list.find(one => LIVE.includes(one.status))
      // the story of the live run, else of the newest one
      const focus = live ?? list[0]
      const told = focus?.id
        ? await $.process.run([`${$.plugin.root}/bin/shipwright-driver`, 'story', focus.id, '--n', '30'])
        : undefined
      await update($, story, () => [
        ...(focus?.id ? [`${focus.id} ${focus.status}`] : []),
        ...(told && told.exitCode === 0 ? told.stdout.split('\n').filter(Boolean) : []),
      ])
      const waiting = list.find(one => one.status === 'awaiting_human')
      $.ui.status(
        waiting
          ? `ship ${waiting.id.slice(-4)} WAITING FOR YOU: ${waiting.text.slice(0, 60)}`
          : live
            ? `ship ${live.id.slice(-4)} ${live.status} ${live.text.slice(0, 60)}`
            : 'shipwright: no run is live',
      )
    }

    $.clock.every(5000, refresh)
    void refresh()

    return next(e)
  })

  on('command.run', { command: 'shipwright-live' }, async $ => {
    await $.ui.open({ id: PANE, title: 'Shipwright runs' })

    return { text: 'Shipwright runs pane opened.' }
  })

  on('ui.render', { component: 'Pane', requestId: PANE }, async ($, e) => {
    const { Box, Text } = $.ui.resolve(e)
    const list = await read($, runs)
    const told = await read($, story)
    const rows = e.viewport?.rows ?? 24
    const room = Math.max(1, Math.min(list.length, 4))
    const storyRoom = Math.max(1, rows - room * 2 - 6)

    return (
      <Box flexDirection="column">
        {list.length === 0 && <Text dimColor>No driver runs yet.</Text>}
        {list.slice(0, room).map(one => (
          <Box flexDirection="column">
            <Text bold={LIVE.includes(one.status)}>
              {one.id} {one.status === 'awaiting_human' ? 'WAITING FOR YOU' : one.status}
            </Text>
            <Text dimColor>  {one.text}</Text>
            {one.status === 'awaiting_human' && (
              <Text>  read it: shipwright-driver show {one.id}</Text>
            )}
          </Box>
        ))}
        <Text bold>What it is doing, and what happened</Text>
        {told.length === 0 && <Text dimColor>Nothing yet.</Text>}
        {told.slice(-storyRoom).map(line => (
          <Text dimColor={!line.startsWith('CHIEF')}>{line}</Text>
        ))}
      </Box>
    )
  })
}

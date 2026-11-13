import { expect, test } from 'claude-code/testing'

const PANE = {
  plugin: 'shipwright',
  component: 'Pane',
  requestId: 'shipwright-live',
  props: {
    title: 'Shipwright',
    isFocused: false,
    bodyColumns: 80,
    placement: 'dock',
    scroll: { offset: 0, bodyRows: 30 },
    view: {},
  },
} as const

const TASK = {
  ticket: 'AIDATASCI-5116',
  kind: 'bug',
  status: 'active',
  phase: 'verify-ui',
  next: 'check each criterion in a browser',
  route: 'high-risk',
  steps: [
    { name: 'triage', state: 'done' },
    { name: 'plan', state: 'done' },
    { name: 'build', state: 'now' },
    { name: 'verify', state: 'todo' },
  ],
  criteria: [
    { n: 1, text: 'retake focus lands on the answer group', result: 'pass' },
    { n: 2, text: 'retake off is unchanged', result: 'pending' },
  ],
  gates: [{ name: 'build-lxp', status: 'pass' }],
  reviews: { plan: 'pass', code: '' },
  scratchpad: ['2026-11-12 decision: focus the fieldset, not the first radio'],
  pr: '',
  defaults: 2,
  human_stops: 2,
  needs_open: 1,
  needs: ['[schema] add a nullable column?'],
  unverified: 1,
  age_s: 5,
}

test('the pane shows the delivery: steps, criteria, gates, reviews, decisions', async ($, on) => {
  let opens = 0
  on('ui.open', () => {
    opens += 1
    return { value: { isPlaced: true } }
  })
  on('command.register', () => ({ value: { command: 'shipwright-live' } }))
  on('session.start', (_, e) => ({ cwd: e.cwd }))
  on('clock.every', () => ({ value: { id: 'tick' } }))
  on('ui.status', () => ({ value: {} }))
  on('process.run', (_, e) => ({
    value: {
      exitCode: 0,
      stderr: '',
      stdout: JSON.stringify([TASK]),
    },
  }))
  on('agent.list', () => ({
    value: [{ id: 'a1', type: 'dotnet-expert', description: 'fix the cap', status: 'running' }],
  }))

  await $.session.start({ cwd: '/', surface: 'terminal', isInteractive: true })
  for (let i = 0; i < 50; i++) await Promise.resolve()   // let the first refresh finish
  const ui = await $.ui.mount({ ...PANE, surface: 'terminal' })

  expect((await ui.find({ type: 'Text', text: /AIDATASCI-5116/ }))?.text).toContain('AIDATASCI-5116')
  expect(await ui.find({ type: 'Text', text: /AC1/ })).toBeTruthy()
  expect(await ui.find({ type: 'Text', text: /dotnet-expert/ })).toBeTruthy()
  expect(await ui.find({ type: 'Text', text: /focus the fieldset/ })).toBeTruthy()
  expect(await ui.find({ type: 'Text', text: /stops for a person 2 \(1 open\)/ })).toBeTruthy()
  expect(await ui.find({ type: 'Text', text: /needs you: \[schema\]/ })).toBeTruthy()
  await ui.unmount()
  expect(opens).toBe(1)   // the pane opened by itself when the task was seen, once
})

test('with no task the pane says how to start one', async ($, on) => {
  const ui = await $.ui.mount({ ...PANE, surface: 'terminal' })

  expect(await ui.find({ type: 'Text', text: /No Shipwright task yet/ })).toBeTruthy()
  await ui.unmount()
})

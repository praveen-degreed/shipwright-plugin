export type AgentRow = { id: string; type: string; description: string; status: string }

export type TaskView = {
  ticket: string
  kind: string
  status: string
  phase: string
  next: string
  route: string
  steps: { name: string; state: 'done' | 'now' | 'todo' }[]
  criteria: { n: number; text: string; result: string }[]
  gates: { name: string; status: string }[]
  reviews: Record<string, string>
  scratchpad: string[]
  pr: string
  defaults: number
  human_stops: number
  needs_open: number
  needs: string[]
  unverified: number
  age_s: number
  checklist?: { kind: string; closed: number; total: number; item: number; blocked: boolean; now: string }
  health?: { state: string; detail: string }   // the run's state from the heartbeat (0.21.0)
}

declare module 'claude-code' {
  interface PluginState {
    shipwright: {
      tasks: Shaped<TaskView[]>
      agents: Shaped<AgentRow[]>
      opened: Shaped<string[]>
    }
  }
}

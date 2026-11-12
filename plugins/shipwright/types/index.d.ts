export type RunLine = { id: string; status: string; text: string }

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
  age_s: number
}

declare module 'claude-code' {
  interface PluginState {
    shipwright: {
      tasks: Shaped<TaskView[]>
      agents: Shaped<AgentRow[]>
      runs: Shaped<RunLine[]>
      opened: Shaped<string[]>
    }
  }
}

export type RunLine = { id: string; status: string; text: string }

declare module 'claude-code' {
  interface PluginState {
    shipwright: { runs: Shaped<RunLine[]>; story: Shaped<string[]> }
  }
}

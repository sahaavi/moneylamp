import { Component, type ReactNode } from 'react'
import { Failed } from '@/components/states'

/** A mistake in one page shows a message there, and never leaves an empty window. */
export class Crash extends Component<{ children: ReactNode }, { failed: boolean }> {
  state = { failed: false }

  static getDerivedStateFromError() {
    return { failed: true }
  }

  render() {
    if (!this.state.failed) return this.props.children
    return (
      <div className="p-4 md:p-8">
        <Failed error={new Error('This page has a problem.')} retry={() => window.location.reload()} />
      </div>
    )
  }
}

import { Component, type ErrorInfo, type ReactNode } from 'react'

export class ErrorBoundary extends Component<{ children: ReactNode }, { error: Error | null }> {
  state = { error: null as Error | null }
  static getDerivedStateFromError(error: Error) { return { error } }
  componentDidCatch(error: Error, info: ErrorInfo) { console.error('UI error', error, info.componentStack) }
  render() {
    if (!this.state.error) return this.props.children
    return (
      <div role="alert" className="mx-auto mt-16 max-w-lg rounded-xl border border-red-200 bg-red-50 p-6 text-center">
        <h1 className="text-lg font-semibold text-red-900">Something went wrong on this page</h1>
        <p className="mt-2 text-sm text-red-800">The error was logged to the browser console. Your data is safe on the server.</p>
        <button onClick={() => { this.setState({ error: null }); location.reload() }} className="mt-4 rounded-md bg-red-700 px-4 py-2 text-sm font-medium text-white">Reload the page</button>
      </div>
    )
  }
}

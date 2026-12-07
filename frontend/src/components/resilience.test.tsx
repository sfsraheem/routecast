import { act, render, renderHook, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { useState } from 'react'
import { describe, expect, it, vi } from 'vitest'

import { usePrefersReducedMotion } from '../lib/hooks'
import { ErrorBoundary } from './ErrorBoundary'

function Bomb({ explode }: { explode: boolean }) {
  if (explode) throw new Error('WebGL unavailable')
  return <p>map ok</p>
}

describe('ErrorBoundary', () => {
  it('shows the fallback instead of crashing, and can recover', async () => {
    vi.spyOn(console, 'error').mockImplementation(() => {}) // React logs caught errors
    const user = userEvent.setup()

    function Harness() {
      const [explode, setExplode] = useState(true)
      return (
        <ErrorBoundary
          fallback={(error, reset) => (
            <button
              type="button"
              onClick={() => {
                setExplode(false)
                reset()
              }}
            >
              {error.message} — retry
            </button>
          )}
        >
          <Bomb explode={explode} />
        </ErrorBoundary>
      )
    }

    render(<Harness />)
    await user.click(screen.getByRole('button', { name: 'WebGL unavailable — retry' }))
    expect(screen.getByText('map ok')).toBeInTheDocument()
  })
})

describe('usePrefersReducedMotion', () => {
  it('follows the OS setting, including live changes', () => {
    let listener: (() => void) | null = null
    const query = {
      matches: true,
      addEventListener: (_: string, fn: () => void) => (listener = fn),
      removeEventListener: vi.fn(),
    }
    vi.stubGlobal(
      'matchMedia',
      vi.fn(() => query),
    )
    try {
      const { result, unmount } = renderHook(() => usePrefersReducedMotion())
      expect(result.current).toBe(true)
      query.matches = false
      act(() => listener?.())
      expect(result.current).toBe(false)
      unmount()
      expect(query.removeEventListener).toHaveBeenCalled()
    } finally {
      vi.unstubAllGlobals()
    }
  })

  it('assumes motion is fine where matchMedia is unavailable', () => {
    expect(renderHook(() => usePrefersReducedMotion()).result.current).toBe(false)
  })
})

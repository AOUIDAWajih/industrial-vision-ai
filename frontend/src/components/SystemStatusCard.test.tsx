import { screen } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import { renderWithProviders } from '../test/renderWithProviders'
import { SystemStatusCard } from './SystemStatusCard'

describe('SystemStatusCard', () => {
  it('shows the API as operational with the version reported by the backend', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue(
        Response.json({ status: 'ok', service: 'Industrial Vision AI', version: '9.9.9', environment: 'test' }),
      ),
    )

    renderWithProviders(<SystemStatusCard />)

    expect(await screen.findByText('Operational')).toBeInTheDocument()
    expect(screen.getByText('9.9.9')).toBeInTheDocument()
    expect(screen.getByText('test')).toBeInTheDocument()
  })

  it('shows an explicit error when the API cannot be reached', async () => {
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new TypeError('Failed to fetch')))

    renderWithProviders(<SystemStatusCard />)

    expect(await screen.findByText('Unreachable')).toBeInTheDocument()
    expect(screen.getByRole('alert')).toHaveTextContent('The inspection API is unreachable.')
  })
})

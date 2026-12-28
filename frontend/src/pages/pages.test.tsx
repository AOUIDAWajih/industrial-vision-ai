import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it } from 'vitest'
import {
  apiFailure,
  detail,
  fakeApi,
  fakeUploads,
  modelInfo,
  openApp,
  region,
  statistics,
  summary,
} from '../test/fakes'

const PICTURE = () => new Response(new Blob(['x'], { type: 'image/png' }))
const PICTURES = { 'GET /images/original': PICTURE, 'GET /images/heatmap': PICTURE, 'GET /images/mask': PICTURE }
const page = (items = [summary()], total = items.length) => ({ items, total, page: 1, page_size: 20 })
const photo = new File(['pixels'], 'nut.png', { type: 'image/png' })

describe('inspecting a part', () => {
  it('goes from an example to its result, without downloading the photo back', async () => {
    const user = userEvent.setup()
    fakeApi({ 'GET /samples/scratched.png': PICTURE })
    fakeUploads([{ status: 201, body: detail() }])
    const router = openApp('/')

    await user.click(screen.getByRole('button', { name: 'Scratches' }))
    expect(await screen.findByRole('img', { name: 'Chosen photo' })).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Inspect this part' }))

    expect(await screen.findByRole('heading', { level: 1, name: 'Non-conforming' })).toBeInTheDocument()
    expect(router.state.location.pathname).toBe('/inspections/a1')
    expect(screen.getByRole('img', { name: 'Photo of part INS-0001' })).toBeInTheDocument()
  })

  it('refuses a file that is not a photo, and lets another one be chosen', async () => {
    const user = userEvent.setup({ applyAccept: false })
    openApp('/inspect')
    const input = screen.getByLabelText('Choose a photo', { selector: 'input' })

    await user.upload(input, new File(['x'], 'notes.pdf', { type: 'application/pdf' }))
    expect(screen.getByRole('alert')).toHaveTextContent('Only JPEG and PNG photos can be analysed.')
    expect(screen.queryByRole('button', { name: 'Inspect this part' })).not.toBeInTheDocument()

    await user.upload(input, photo)
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Remove' }))
    expect(screen.getByText('Drop a photo here')).toBeInTheDocument()
  })

  it('explains a failure and keeps the photo for another try', async () => {
    const user = userEvent.setup()
    fakeUploads([
      { status: 422, body: { error: { code: 'CORRUPTED_IMAGE', message: '' } } },
      { status: 201, body: detail() },
    ])
    fakeApi(PICTURES)
    openApp('/inspect')
    await user.upload(screen.getByLabelText('Choose a photo', { selector: 'input' }), photo)
    await user.click(screen.getByRole('button', { name: 'Inspect this part' }))

    expect(await screen.findByRole('alert')).toHaveTextContent('This photo is damaged')
    await user.click(screen.getByRole('button', { name: 'Try again' }))
    expect(await screen.findByRole('heading', { name: 'Non-conforming' })).toBeInTheDocument()
  })
})

describe('result', () => {
  it('shows the score on the scale and links regions to the photo', async () => {
    const user = userEvent.setup()
    fakeApi({ 'GET /api/v1/inspections/a1': detail(), ...PICTURES })
    openApp('/inspections/a1')

    expect(await screen.findByRole('img', { name: /^Score 2\.50\. No anomaly below 1\.80/ })).toBeInTheDocument()
    const button = screen.getByRole('button', { name: /^Region 1, 0\.8% of the part 50\spx long$/ })
    await user.click(button)
    expect(button).toHaveAttribute('aria-pressed', 'true')
    expect(screen.getByRole('button', { name: 'Show the whole part' })).toBeEnabled()

    await user.click(screen.getByRole('radio', { name: 'Heat map' }))
    expect(await screen.findByRole('slider', { name: /Heat map strength/ })).toHaveValue('80')
    await user.click(screen.getByRole('radio', { name: 'Mask' }))
    expect(await screen.findByRole('img', { name: 'Mask of the anomalous areas' })).toBeInTheDocument()
  })

  it('gives millimetres and tolerance checks when they exist', async () => {
    fakeApi({
      'GET /api/v1/inspections/a1': detail({
        status: 'REVIEW_REQUIRED',
        reason: 'WITHIN_TOLERANCES',
        regions: [{ ...region, length_mm: 2.417 }],
        calibration: { status: 'APPLIED', mm_per_px: 0.0483, outer_diameter_mm: 30 },
        rule_checks: [
          { rule: 'max_region_count', limit: 2, observed: 1, passed: true },
          { rule: 'max_region_length_mm', limit: 2, observed: null, passed: false },
        ],
      }),
      ...PICTURES,
    })
    openApp('/inspections/a1')

    expect(await screen.findByRole('heading', { name: 'To review' })).toBeInTheDocument()
    expect(screen.getByText('2.4 mm long')).toBeInTheDocument()
    const checks = screen.getByRole('region', { name: 'Your tolerances' })
    expect(within(checks).getByRole('img', { name: 'Within the limit' })).toBeInTheDocument()
    expect(within(checks).getByRole('img', { name: 'Over the limit' })).toBeInTheDocument()
    expect(checks).toHaveTextContent('not measurable')
  })

  it('explains why a photo was refused, without any score', async () => {
    fakeApi({
      'GET /api/v1/inspections/a1': detail({
        status: 'UNSUPPORTED_IMAGE',
        reason: 'NOT_ANALYSED',
        score: null,
        regions: [],
        images: {},
        unsupported_reasons: ['PART_NOT_CENTRED'],
      }),
    })
    openApp('/inspections/a1')
    expect(await screen.findByText('The part is off-centre')).toBeInTheDocument()
    expect(screen.queryByRole('img', { name: /Score/ })).not.toBeInTheDocument()
  })

  it('is deleted only after a confirmation', async () => {
    const user = userEvent.setup()
    const fetchMock = fakeApi({
      'GET /api/v1/inspections/a1': detail(),
      'DELETE /api/v1/inspections/a1': undefined,
      'GET /api/v1/inspections': page([]),
      ...PICTURES,
    })
    const router = openApp('/inspections/a1')
    await user.click(await screen.findByRole('button', { name: 'Delete' }))
    const dialog = screen.getByRole('dialog', { name: 'Delete INS-0001?' })
    expect(fetchMock.mock.calls.some(([, init]) => init?.method === 'DELETE')).toBe(false)

    await user.click(within(dialog).getByRole('button', { name: 'Delete' }))
    expect(await screen.findByText('No inspection yet')).toBeInTheDocument()
    expect(router.state.location.pathname).toBe('/history')
  })

  it('says that an inspection of another browser does not exist', async () => {
    fakeApi({ 'GET /api/v1/inspections/zz': () => apiFailure(404, 'NOT_FOUND') })
    openApp('/inspections/zz')
    expect(await screen.findByRole('heading', { name: 'Inspection not found' })).toBeInTheDocument()
  })
})

describe('history', () => {
  it('keeps its filters in the address and in the request', async () => {
    const user = userEvent.setup()
    const fetchMock = fakeApi({ 'GET /api/v1/inspections': page([summary()], 45) })
    const router = openApp('/history?status=NON_CONFORMING&page=2')
    expect(await screen.findByRole('link', { name: 'INS-0001' })).toBeInTheDocument()
    expect(screen.getByRole('checkbox', { name: 'Non-conforming' })).toBeChecked()

    await user.click(screen.getByRole('checkbox', { name: 'To review' }))
    expect(router.state.location.search).toBe('?status=NON_CONFORMING&status=REVIEW_REQUIRED')

    await user.type(screen.getByRole('searchbox'), 'nut')
    await waitFor(() => expect(router.state.location.search).toContain('q=nut'))
    await waitFor(() => {
      const query = new URL(fetchMock.mock.lastCall?.[0] as string, 'http://site.test').searchParams
      expect(query.get('search')).toBe('nut')
      expect(query.getAll('status')).toEqual(expect.arrayContaining(['REVIEW_REQUIRED', 'NON_CONFORMING']))
      expect(query.get('page')).toBe('1')
    })
    expect(screen.getByRole('searchbox')).toHaveFocus()

    await user.click(screen.getByRole('button', { name: 'Clear the filters' }))
    expect(screen.getByRole('searchbox')).toHaveValue('')
  })
})

describe('overview', () => {
  beforeEach(() => localStorage.setItem('iva.used', 'yes'))

  it('counts what the API recorded, and shows it as a table on demand', async () => {
    const user = userEvent.setup()
    fakeApi({ 'GET /api/v1/statistics': statistics(), 'GET /api/v1/inspections': page() })
    openApp('/')
    expect(await screen.findByRole('heading', { name: '2 inspections in 30 days' })).toBeInTheDocument()
    expect(screen.getByRole('img', { name: /Scores of the 2 latest/ })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: /^1 Conforming/ })).toHaveAttribute('href', '/history?status=CONFORMING')

    await user.click(screen.getByRole('button', { name: 'Show as a table' }))
    expect(screen.getByRole('row', { name: '28 Dec 1 0 1 0' })).toBeInTheDocument()
  })

  it('reports a failure instead of empty figures', async () => {
    fakeApi({
      'GET /api/v1/statistics': () => apiFailure(503, 'DATABASE_UNAVAILABLE'),
    })
    openApp('/')
    expect(await screen.findByRole('alert')).toHaveTextContent('The database does not answer')
  })
})

describe('tolerances', () => {
  const EMPTY = { max_region_count: null, max_total_area_percent: null, max_region_length_mm: null }

  it('saves what was typed, after checking it', async () => {
    const user = userEvent.setup()
    let saved: unknown
    fakeApi({
      'GET /api/v1/quality-rules': EMPTY,
      'GET /api/v1/calibration': null,
      'PUT /api/v1/quality-rules': ({ init }: { init: RequestInit }) => {
        saved = JSON.parse(init.body as string)
        return saved
      },
    })
    openApp('/tolerances')
    const area = await screen.findByLabelText('Total area, share of the part')
    await user.type(area, 'lots')
    await user.click(screen.getByRole('button', { name: 'Save the tolerances' }))
    expect(area).toHaveAccessibleDescription(/Enter a number above 0, up to 100/)
    expect(saved).toBeUndefined()

    await user.clear(area)
    await user.type(area, '2,5')
    await user.click(screen.getByRole('button', { name: 'Save the tolerances' }))
    expect(await screen.findByText(/^Tolerances saved/)).toBeInTheDocument()
    expect(saved).toEqual({ ...EMPTY, max_total_area_percent: 2.5 })
  })

  it('calibrates from the example part', async () => {
    const user = userEvent.setup()
    fakeApi({ 'GET /api/v1/quality-rules': EMPTY, 'GET /api/v1/calibration': null, 'GET /samples/sound.png': PICTURE })
    const sent = fakeUploads([
      {
        status: 201,
        body: {
          mm_per_px: 0.0483,
          outer_diameter_mm: 30,
          reference_diameter_px: 621,
          upload_width: 700,
          upload_height: 700,
          created_at: '2026-12-28T10:00:00Z',
        },
      },
    ])
    openApp('/tolerances')
    await user.click(await screen.findByRole('button', { name: 'Use the example part' }))
    await user.type(screen.getByLabelText('Outer diameter of the part, in mm'), '30')
    await screen.findByRole('img', { name: 'Photo of the sound part' })
    await user.click(screen.getByRole('button', { name: 'Calibrate' }))

    expect(await screen.findByText('1 pixel is about 0.0483 mm')).toBeInTheDocument()
    expect(sent[0].form.get('outer_diameter_mm')).toBe('30')
  })
})

it('shows test results with their uncertainty', async () => {
  fakeApi({ 'GET /api/v1/model': modelInfo })
  openApp('/model')
  expect(await screen.findByText('0 of 48')).toBeInTheDocument()
  expect(screen.getByText('With so few photos, the real rate could still reach 7%.')).toBeInTheDocument()
  expect(screen.getByText('4 of 59')).toBeInTheDocument()
})

it('switches language everywhere and remembers it', async () => {
  const user = userEvent.setup()
  openApp('/unknown/page')
  expect(screen.getByRole('heading', { name: 'Page not found' })).toBeInTheDocument()
  await user.click(screen.getByRole('radio', { name: 'FR' }))
  expect(screen.getByRole('heading', { name: 'Page introuvable' })).toBeInTheDocument()
  expect(document.documentElement.lang).toBe('fr')
  expect(localStorage.getItem('iva.locale')).toBe('fr')
})

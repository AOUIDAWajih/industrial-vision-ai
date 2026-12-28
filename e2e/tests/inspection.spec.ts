import { readFile } from 'node:fs/promises'
import { ANALYSIS, expect, inspectSample, test, verdict } from './app'

test('a scratched part is rejected, located and reported @smoke', async ({ page }) => {
  test.setTimeout(300_000)
  await page.goto('/')
  await expect(verdict(page)).toHaveText('Find what is wrong with a metal nut')
  await page.getByRole('button', { name: 'Scratches', exact: true }).click()
  await page.getByRole('button', { name: 'Inspect this part' }).click()

  await expect(verdict(page)).toHaveText('Non-conforming', ANALYSIS)
  await expect(page.getByText('INS-0001', { exact: true })).toBeVisible()
  await expect(page.getByText('no tolerance is set')).toBeVisible()
  await expect(page.getByText('scratched.png')).toBeVisible()

  const photo = page.getByRole('img', { name: 'Photo of part INS-0001' })
  await expect(photo).toBeVisible()
  expect(await photo.evaluate((image: HTMLImageElement) => image.naturalWidth)).toBe(700)

  const region = page.getByRole('button', { name: /^Region 1, .*% of the part/ })
  await region.click()
  await expect(region).toHaveAttribute('aria-pressed', 'true')
  await expect(page.getByRole('button', { name: 'Zoom out' })).toBeEnabled()
  await page.getByRole('button', { name: 'Show the whole part' }).click()
  await expect(region).toHaveAttribute('aria-pressed', 'false')

  await page.getByText('Heat map', { exact: true }).click()
  await expect(page.getByRole('slider', { name: 'Heat map strength' })).toBeVisible()
  await page.getByText('Mask', { exact: true }).click()
  await expect(page.getByRole('img', { name: 'Mask of the anomalous areas' })).toBeVisible()

  const download = page.waitForEvent('download')
  await page.getByRole('button', { name: 'Download the PDF report' }).click()
  const report = await download
  expect(report.suggestedFilename()).toBe('INS-0001.pdf')
  const content = await readFile(await report.path())
  expect(content.subarray(0, 5).toString()).toBe('%PDF-')
  expect(content.length).toBeGreaterThan(20_000) // with its pictures
})

test('a sound part is conforming, without claiming more than that @smoke', async ({ page }) => {
  test.setTimeout(300_000)
  await inspectSample(page, 'Sound part')

  await expect(verdict(page)).toHaveText('Conforming')
  await expect(page.getByText('does not prove that the part is free of defects')).toBeVisible()
  await expect(page.getByRole('button', { name: /^Region/ })).toHaveCount(0)
})

test('a faint scratch is left to a person', async ({ page }) => {
  await inspectSample(page, 'Faint scratch')

  await expect(verdict(page)).toHaveText('To review')
  await expect(page.getByText('the model cannot conclude')).toBeVisible()
})

test('a badly framed photo is refused with advice, and is not kept', async ({ page }) => {
  await inspectSample(page, 'Badly framed')

  await expect(verdict(page)).toHaveText('Photo refused')
  await expect(page.getByText('The photo is not square')).toBeVisible()
  await expect(page.getByText('The part is off-centre')).toBeVisible()
  await expect(page.getByText('The photo itself was not kept.')).toBeVisible()
  await expect(page.getByRole('img', { name: /^Photo of part/ })).toHaveCount(0)
})

test('a photo chosen from the computer is analysed', async ({ page }) => {
  await page.goto('/inspect')
  const photo = await page.evaluate(async () =>
    Array.from(new Uint8Array(await (await fetch('/samples/stained.png')).arrayBuffer())),
  )
  await page
    .getByLabel('Choose a photo')
    .first()
    .setInputFiles({ name: 'my nut.png', mimeType: 'image/png', buffer: Buffer.from(photo) })
  await page.getByRole('button', { name: 'Inspect this part' }).click()

  await expect(verdict(page)).toHaveText('Non-conforming', ANALYSIS)
  await expect(page.getByText('my nut.png')).toBeVisible()
})

test.describe('with a file that is not a photo', () => {
  test.use({ allowedErrors: /status of 415/ })

  test('the reason is explained and another photo can be chosen', async ({ page }) => {
    await page.goto('/inspect')
    await page
      .getByLabel('Choose a photo')
      .first()
      .setInputFiles({ name: 'fake.png', mimeType: 'image/png', buffer: Buffer.from('not a picture') })
    await page.getByRole('button', { name: 'Inspect this part' }).click()

    await expect(page.getByRole('alert')).toContainText('Only JPEG and PNG photos can be analysed.')
    await page.getByRole('button', { name: 'Sound part', exact: true }).click()
    await expect(page.getByRole('alert')).toHaveCount(0)
    await expect(page.getByRole('button', { name: 'Inspect this part' })).toBeEnabled()
  })
})

test.describe('while the server sleeps', () => {
  test.use({ allowedErrors: /status of 503/ })

  test('the visitor is told, and the inspection starts by itself', async ({ page }) => {
    let answers = 0
    await page.route('**/ready', (route) =>
      ++answers <= 2
        ? route.fulfill({ status: 503, headers: { 'Access-Control-Allow-Origin': '*' }, body: '' })
        : route.continue(),
    )
    await page.goto('/inspect')
    await page.getByRole('button', { name: 'Sound part', exact: true }).click()
    await page.getByRole('button', { name: 'Inspect this part' }).click()

    await expect(page.getByText('Waiting for the server to start')).toBeVisible()
    await expect(page.getByText('The server is starting.')).toBeVisible()
    await expect(verdict(page)).toHaveText('Conforming', ANALYSIS)
    await expect(page.getByText('The server is starting.')).toHaveCount(0)
  })
})

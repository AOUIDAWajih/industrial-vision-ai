import { expect, inspectSample, test, verdict } from './app'

test('tolerances and calibration change how the next parts are judged', async ({ page }) => {
  await inspectSample(page, 'Scratches')
  const strict = page.url()

  await page.goto('/tolerances')
  await page.getByLabel('Total area, share of the part').fill('abc')
  await page.getByRole('button', { name: 'Save the tolerances' }).click()
  await expect(page.getByText('Enter a number above 0, up to 100.')).toBeVisible()
  await page.getByLabel('Total area, share of the part').fill('40')
  await page.getByLabel('Number of regions').fill('5')
  await page.getByRole('button', { name: 'Save the tolerances' }).click()
  await expect(page.getByText('Tolerances saved.')).toBeVisible()

  await page.getByRole('button', { name: 'Use the example part' }).click()
  await expect(page.getByRole('img', { name: 'Photo of the sound part' })).toBeVisible()
  await page.getByLabel('Outer diameter of the part, in mm').fill('30')
  await page.getByRole('button', { name: 'Calibrate', exact: true }).click()
  await expect(page.getByText('Calibration saved.')).toBeVisible()
  await expect(page.getByText(/1 pixel is about 0\.0\d+ mm/)).toBeVisible()

  await inspectSample(page, 'Scratches')
  await expect(verdict(page)).toHaveText('To review') // never conforming: a person confirms
  await expect(page.getByText('it stays within your tolerances')).toBeVisible()
  await expect(page.getByRole('img', { name: 'Within the limit' })).toHaveCount(2)
  await expect(page.getByRole('button', { name: /^Region 1, .* mm long/ })).toBeVisible()

  await page.goto('/tolerances')
  await page.getByLabel('Number of regions').fill('1')
  await page.getByRole('button', { name: 'Save the tolerances' }).click()
  await expect(page.getByText('Tolerances saved.')).toBeVisible()
  await inspectSample(page, 'Scratches')
  await expect(verdict(page)).toHaveText('Non-conforming')
  await expect(page.getByRole('img', { name: 'Over the limit' })).toHaveCount(1)

  await page.goto(strict)
  await expect(page.getByText('no tolerance is set')).toBeVisible() // past results do not move
})

test.describe('history', () => {
  test.use({ allowedErrors: /status of 404/ })

  test('results are found, private to the browser, and deleted for good', async ({ page, browser, baseURL }) => {
    await inspectSample(page, 'Sound part')
    await inspectSample(page, 'Bent arm')
    const address = page.url()

    await page.goto('/')
    await expect(verdict(page)).toHaveText('2 inspections in 30 days')

    await page.getByRole('link', { name: 'History', exact: true }).click()
    const rows = page.getByRole('main').getByRole('listitem')
    await expect(rows).toHaveCount(2)
    await page.getByText('Non-conforming', { exact: true }).first().click()
    await expect(rows).toHaveCount(1)
    await expect(rows).toContainText('bent.png')
    await page.getByRole('button', { name: 'Clear the filters' }).click()
    await expect(rows).toHaveCount(2)
    await page.getByLabel('Search a file name or a reference').fill('sound')
    await expect(rows).toHaveCount(1)
    await expect(rows).toContainText('INS-0001')
    await page.reload()
    await expect(rows).toHaveCount(1) // the filter is in the address

    const stranger = await browser.newContext({ baseURL })
    const elsewhere = await stranger.newPage()
    await elsewhere.goto(address)
    await expect(verdict(elsewhere)).toHaveText('Inspection not found')
    await stranger.close()

    await page.goto(address)
    await page.getByRole('button', { name: 'Delete', exact: true }).click()
    const dialog = page.getByRole('dialog', { name: 'Delete INS-0002?' })
    await dialog.getByRole('button', { name: 'Keep it' }).click()
    await expect(dialog).toBeHidden()
    await page.getByRole('button', { name: 'Delete', exact: true }).click()
    await dialog.getByRole('button', { name: 'Delete', exact: true }).click()
    await page.waitForURL('**/history')
    await expect(rows).toHaveCount(1)
    await page.goto(address)
    await expect(verdict(page)).toHaveText('Inspection not found')
  })
})

test.describe('when the site was updated behind an open tab', () => {
  test.use({ allowedErrors: /DailyChart|React Router caught/ })

  test('the page explains it and reloading repairs it', async ({ page }) => {
    await inspectSample(page, 'Sound part')
    await page.route(/DailyChart/, (route) => route.abort())
    await page.goto('/')
    await expect(verdict(page)).toHaveText('This page stopped working')
    await expect(page.getByRole('link', { name: 'History', exact: true })).toBeVisible()

    await page.unroute(/DailyChart/)
    await page.getByRole('button', { name: 'Reload the page' }).click()
    await expect(verdict(page)).toHaveText('1 inspection in 30 days')
    await expect(page.getByRole('heading', { name: 'Inspections per day' })).toBeVisible()
  })
})

test('the language is a choice that is remembered', async ({ page }) => {
  await page.goto('/model')
  await expect(page.locator('html')).toHaveAttribute('lang', 'en')
  await page.getByText('FR', { exact: true }).click()
  await expect(verdict(page)).toHaveText('Le modèle')
  await page.reload()
  await expect(verdict(page)).toHaveText('Le modèle')
  await expect(page.locator('html')).toHaveAttribute('lang', 'fr')
})

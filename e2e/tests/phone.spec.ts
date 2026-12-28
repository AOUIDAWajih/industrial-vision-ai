import { ANALYSIS, expect, test, verdict } from './app'

test('a part is inspected in French, with the thumb @smoke', async ({ page }) => {
  test.setTimeout(300_000)
  await page.goto('/model')
  await page.getByRole('link', { name: 'Contrôler', exact: true }).tap()
  await page.getByRole('button', { name: 'Branche tordue', exact: true }).tap()
  await page.getByRole('button', { name: 'Contrôler cette pièce' }).tap()

  await expect(verdict(page)).toHaveText('Non conforme', ANALYSIS)
  await expect(page.getByRole('img', { name: 'Photo de la pièce INS-0001' })).toBeVisible()
  await page.getByRole('link', { name: 'Historique', exact: true }).last().tap()
  await expect(page.getByRole('link', { name: 'INS-0001' })).toBeVisible()
})

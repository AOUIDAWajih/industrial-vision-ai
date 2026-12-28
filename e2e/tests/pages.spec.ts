import AxeBuilder from '@axe-core/playwright'
import type { Page } from '@playwright/test'
import { expect, inspectSample, test, verdict } from './app'

/** Runs on both screens, in English on the computer and in French on the phone. */
async function check(page: Page, name: string) {
  await expect(verdict(page)).toBeVisible()
  await expect(page.locator('main .animate-pulse')).toHaveCount(0)
  // Contrast is judged on the final colours, not on a shade in the middle of a transition.
  await page.waitForFunction(() => document.getAnimations().every((animation) => animation.playState !== 'running'))
  const { violations } = await new AxeBuilder({ page })
    .withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa'])
    .analyze()
  const found = violations.map(({ id, nodes }) => `${id}: ${nodes.map((node) => node.target).join(' | ')}`)
  expect.soft(found, `accessibility of ${name}`).toEqual([])
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)
  expect.soft(overflow, `horizontal overflow of ${name}`).toBeLessThanOrEqual(0)
}

test('every page is accessible and fits the screen', async ({ page, locale }) => {
  const french = locale?.startsWith('fr')
  const run = french ? 'Contrôler cette pièce' : 'Inspect this part'

  await page.goto('/')
  await check(page, 'first visit')
  await page.goto('/history')
  await check(page, 'empty history')

  await inspectSample(page, french ? 'Rayures' : 'Scratches', run)
  await check(page, 'result')
  await page.getByText(french ? 'Chaleur' : 'Heat map', { exact: true }).click()
  await check(page, 'heat map')
  await inspectSample(page, french ? 'Mal cadrée' : 'Badly framed', run)
  await check(page, 'refused photo')

  for (const path of ['/', '/inspect', '/history', '/history?q=nothing', '/tolerances', '/model', '/nowhere']) {
    await page.goto(path)
    await check(page, path)
  }
})

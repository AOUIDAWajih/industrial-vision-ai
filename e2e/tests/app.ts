import { expect, type Page, test as base } from '@playwright/test'

/** A sleeping free server needs a minute or two to start, then about ten seconds per photo. */
export const ANALYSIS = { timeout: 240_000 }

/** Every test also fails on a script error or a console error that it did not announce. */
export const test = base.extend<{ allowedErrors: RegExp; watchErrors: void }>({
  allowedErrors: [/^(?!)/, { option: true }],
  watchErrors: [
    async ({ page, allowedErrors }, use) => {
      const errors: string[] = []
      page.on('pageerror', (error) => errors.push(error.message))
      page.on('console', (message) => {
        if (message.type() === 'error') errors.push(`${message.text()} ${message.location().url}`)
      })
      await use()
      expect(errors.filter((text) => !allowedErrors.test(text))).toEqual([])
    },
    { auto: true },
  ],
})

export { expect }

/** Runs an analysis from the example photos, and waits for the page of its result. */
export async function inspectSample(page: Page, sample: string, run = 'Inspect this part') {
  await page.goto('/inspect')
  await page.getByRole('button', { name: sample, exact: true }).click()
  await page.getByRole('button', { name: run }).click()
  await page.waitForURL(/\/inspections\/[0-9a-f-]{36}$/, ANALYSIS)
}

export const verdict = (page: Page) => page.getByRole('heading', { level: 1 })

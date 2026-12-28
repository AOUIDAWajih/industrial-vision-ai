/** Example photos served with the site, made by ml/scripts/make_samples.py. Their names describe
 * the part, never the answer of the model. */
export const SAMPLES = ['scratched', 'sound', 'bent', 'stained', 'faint-scratch', 'badly-framed'] as const
export type Sample = (typeof SAMPLES)[number]

export const thumbnailOf = (sample: Sample) => `/samples/${sample}-thumb.webp`

export async function loadSample(sample: Sample): Promise<File> {
  const response = await fetch(`/samples/${sample}.png`)
  if (!response.ok) throw new Error(`Sample not available: HTTP ${response.status}`)
  return new File([await response.blob()], `${sample}.png`, { type: 'image/png' })
}

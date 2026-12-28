/** Highest true rate compatible with zero event in `total` trials: upper end of the exact
 * two-sided 95 % interval (Clopper-Pearson). Same method as docs/model.md. */
export function upperBoundForZero(total: number): number {
  return 1 - 0.025 ** (1 / total)
}

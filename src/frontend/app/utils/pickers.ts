/**
 * `ui` for the funnel's USelect pickers: the dropdown grows to its longest option (long names wrap instead
 * of being cut) and the chosen option is light green.
 */
// A picker button whose choice isn't the default: light green, so it shows without opening it.
export const PICKER_ACTIVE = 'bg-primary/10 text-primary ring-primary/30 hover:bg-primary/15'

export const PICKER_UI = {
  content: 'w-auto min-w-(--reka-select-trigger-width) max-w-[min(24rem,var(--reka-select-content-available-width))]',
  // `!`: the focused item's own colors would win otherwise, and the chosen one gets focus when it opens.
  item: 'data-[state=checked]:text-primary! data-[state=checked]:before:bg-primary/10!',
  itemLabel: 'whitespace-normal'
}

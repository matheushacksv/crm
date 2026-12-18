export default defineAppConfig({
  ui: {
    // Palettes defined in assets/css/main.css (Grupo Enriquecedor design system).
    colors: {
      primary: 'brand',
      success: 'brand',
      neutral: 'ink'
    },
    // Asimov look: pill buttons, cards slightly translucent over the page glow in dark mode.
    button: { slots: { base: 'rounded-full' } },
    card: { variants: { variant: { outline: { root: 'dark:bg-white/[0.025]' } } } }
  }
})

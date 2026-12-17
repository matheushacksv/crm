import { mountSuspended } from '@nuxt/test-utils/runtime'
import { describe, expect, it } from 'vitest'
import SidebarRow from '~/components/SidebarRow.vue'

describe('sidebar row', () => {
  it('marks the label as required for a stage', async () => {
    const wrapper = await mountSuspended(SidebarRow, { props: { label: 'Valor', requiredFor: 'Fechamento' } })

    const mark = wrapper.find('[data-testid="required-mark"]')
    expect(mark.text()).toBe('*')
    expect(mark.attributes('title')).toBe('Obrigatório para entrar em Fechamento')
  })

  it('has no mark by default', async () => {
    const wrapper = await mountSuspended(SidebarRow, { props: { label: 'Valor' } })

    expect(wrapper.find('[data-testid="required-mark"]').exists()).toBe(false)
  })

  it('shows the icon in place of the label, named on hover', async () => {
    const wrapper = await mountSuspended(SidebarRow, { props: { label: 'Valor', icon: 'i-lucide-banknote' } })

    expect(wrapper.find('[data-testid="row-icon"]').exists()).toBe(true)
    expect(wrapper.find('dt').attributes('title')).toBe('Valor')
    expect(wrapper.find('dt .sr-only').text()).toBe('Valor')
  })

  it('shows the text label while editing', async () => {
    const wrapper = await mountSuspended(SidebarRow, { props: { label: 'Valor', icon: 'i-lucide-banknote', editingOne: true } })

    expect(wrapper.find('[data-testid="row-icon"]').exists()).toBe(false)
    expect(wrapper.find('dt').text()).toBe('Valor')
  })
})

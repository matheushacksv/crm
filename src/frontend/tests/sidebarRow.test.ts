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
})

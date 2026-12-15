import { mountSuspended } from '@nuxt/test-utils/runtime'
import { describe, expect, it } from 'vitest'
import DealTooltip from '~/components/DealTooltip.vue'
import type { BoardDeal } from '~/utils/dealCard'

const DEAL: BoardDeal = {
  id: 1,
  name: 'Implantação CRM',
  value: '2500.75',
  stage_id: 1,
  person_id: 7,

  person_name: 'Ana Lima',
  corporation_id: 4,

  corporation_name: 'Acme SA',
  owner_name: 'Bia',
  tags: [{ id: 5, name: 'Quente', color: '#ef4444' }],
  stage_changed_at: null,
  created_at: '2026-12-01T12:00:00Z',
  updated_at: '2026-12-01T12:00:00Z'
}

describe('deal tooltip', () => {
  it('always shows the title, then the chosen fields', async () => {
    const wrapper = await mountSuspended(DealTooltip, {
      props: { deal: DEAL, fields: ['tags', 'value', 'contact', 'owner', 'stage_time', 'created_at', 'updated_at'] }
    })

    const text = wrapper.text()
    for (const part of ['Implantação CRM', 'Quente', 'R$\u00A02.500,75', 'Acme SA · Ana Lima', 'Bia', 'Nesta etapa há', 'Criado em 01/12/2026', 'Atualizado há']) {
      expect(text).toContain(part)
    }
  })

  it('links the value to the deal\'s editor', async () => {
    const wrapper = await mountSuspended(DealTooltip, { props: { deal: DEAL, fields: ['value'] } })
    expect(wrapper.find('[data-testid="deal-hover-value"]').attributes('href')).toBe('/deals/1?edit=value')
  })

  it('links the corporation and the person to their pages', async () => {
    const wrapper = await mountSuspended(DealTooltip, { props: { deal: DEAL, fields: ['contact'] } })
    const links = wrapper.findAll('[data-testid="deal-hover-contact"] a')
    expect(links.map(a => [a.text(), a.attributes('href')])).toEqual([['Acme SA', '/corporations/4'], ['Ana Lima', '/people/7']])

    const personOnly = await mountSuspended(DealTooltip, {
      props: { deal: { ...DEAL, corporation_id: null, corporation_name: null }, fields: ['contact'] }
    })
    expect(personOnly.find('[data-testid="deal-hover-contact"]').text()).toBe('Ana Lima')
  })

  it('shows only the title when no field is chosen', async () => {
    const wrapper = await mountSuspended(DealTooltip, { props: { deal: DEAL, fields: [] } })

    expect(wrapper.text()).toBe('Implantação CRM')
  })

  it('skips empty fields', async () => {
    const empty = { ...DEAL, tags: [], person_id: null, person_name: null, corporation_id: null, corporation_name: null, owner_name: null }
    const wrapper = await mountSuspended(DealTooltip, { props: { deal: empty, fields: ['tags', 'contact', 'owner'] } })

    expect(wrapper.text()).toBe('Implantação CRM')
  })
})

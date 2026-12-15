<!-- After login, users in several companies pick the one to work in (users with one skip this page). -->
<template>
  <main class="flex min-h-dvh items-center justify-center bg-[#050505] p-6">
    <div class="w-full max-w-sm space-y-6">
      <img
        src="/logo-grupo-enriquecedor.svg"
        alt="Grupo Enriquecedor"
        class="h-10 w-auto"
        width="128"
        height="41"
      >
      <div class="space-y-1">
        <h1 class="text-xl font-semibold text-white">
          Escolha a empresa
        </h1>
        <p class="text-sm text-neutral-400">
          Em qual empresa você quer entrar?
        </p>
      </div>
      <p v-if="!companies.length" class="text-sm text-neutral-400">
        Nenhuma empresa encontrada.
      </p>
      <ul v-else class="space-y-2">
        <li v-for="option in companies" :key="option.id">
          <button
            type="button"
            class="flex w-full items-center justify-between gap-3 rounded-lg border border-white/10 px-4 py-3 text-left transition-colors hover:border-primary hover:bg-white/5"
            data-testid="company-option"
            @click="enter(option.id)"
          >
            <span class="truncate font-medium text-white">{{ option.name }}</span>
            <span class="shrink-0 text-xs text-neutral-400">{{ ROLE_LABELS[option.role] }}</span>
          </button>
        </li>
      </ul>
    </div>
  </main>
</template>

<script setup lang="ts">
import type { Role } from '~/composables/useCompany'

definePageMeta({ layout: false })

useHead({ title: 'Escolha a empresa | CRM', bodyAttrs: { class: 'bg-[#050505]' } })

const ROLE_LABELS: Record<Role, string> = { owner: 'Proprietário', admin: 'Administrador', member: 'Membro' }

const route = useRoute()
const { companies, switchCompany } = useCompany()

async function enter(id: string) {
  switchCompany(id)
  await navigateTo(safeRedirect(route.query.redirect))
}
</script>

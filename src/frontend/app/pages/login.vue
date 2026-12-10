<template>
  <main class="flex min-h-screen items-center justify-center p-4">
    <UCard class="w-full max-w-sm">
      <template #header>
        <h1 class="text-center text-2xl font-semibold">
          CRM
        </h1>
        <p class="mt-1 text-center text-sm text-muted">
          Entre na sua conta para continuar
        </p>
      </template>

      <UForm
        :state="state"
        :validate="validate"
        class="space-y-4"
        @submit="onSubmit"
      >
        <UAlert
          v-if="errorMessage"
          color="error"
          variant="subtle"
          icon="i-lucide-circle-alert"
          :description="errorMessage"
          data-testid="login-error"
        />

        <UFormField label="E-mail" name="email">
          <UInput
            v-model="state.email"
            type="email"
            autocomplete="username"
            placeholder="voce@empresa.com"
            autofocus
            class="w-full"
          />
        </UFormField>

        <UFormField label="Senha" name="password">
          <UInput
            v-model="state.password"
            type="password"
            autocomplete="current-password"
            class="w-full"
          />
        </UFormField>

        <UButton
          type="submit"
          block
          label="Entrar"
          :loading="loading"
          :disabled="loading"
        />
      </UForm>
    </UCard>
  </main>
</template>

<script setup lang="ts">
import type { FormError } from '@nuxt/ui'

definePageMeta({ layout: false })
useHead({ title: 'Entrar | CRM' })

const route = useRoute()
const { login } = useAuth()

const state = reactive({ email: '', password: '' })
const loading = ref(false)
const errorMessage = ref('')

const EMAIL_PATTERN = /^[^\s@]+@[^\s@]+\.[^\s@]+$/

function validate(values: Partial<typeof state>): FormError[] {
  const errors: FormError[] = []
  const email = values.email?.trim() ?? ''
  if (!email) errors.push({ name: 'email', message: 'Informe o e-mail.' })
  else if (!EMAIL_PATTERN.test(email)) errors.push({ name: 'email', message: 'Informe um e-mail válido.' })
  if (!values.password) errors.push({ name: 'password', message: 'Informe a senha.' })
  return errors
}

async function onSubmit() {
  if (loading.value) return
  loading.value = true
  errorMessage.value = ''
  try {
    await login(state.email.trim(), state.password)
    await navigateTo(safeRedirect(route.query.redirect))
  }
  catch (error) {
    errorMessage.value = apiErrorStatus(error) === 401
      ? 'E-mail ou senha inválidos.'
      : apiErrorMessage(error)
  }
  finally {
    loading.value = false
  }
}
</script>

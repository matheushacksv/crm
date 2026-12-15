<template>
  <main class="login">
    <div class="login-inner">
      <img
        src="/logo-grupo-enriquecedor.svg"
        alt="Grupo Enriquecedor"
        class="login-logo"
        width="128"
        height="41"
      >

      <section class="form-panel" aria-labelledby="login-title">
        <span class="form-kicker">CRM Grupo Enriquecedor</span>
        <h1 id="login-title">
          Entre na sua conta
        </h1>
        <p class="form-help">
          Use o e-mail e a senha cadastrados para continuar.
        </p>

        <UForm
          :state="state"
          :validate="validate"
          class="form-fields"
          @submit="onSubmit"
        >
          <p
            v-if="errorMessage"
            class="form-erro"
            role="alert"
            data-testid="login-error"
          >
            {{ errorMessage }}
          </p>

          <UFormField label="E-mail" name="email" :ui="fieldUi">
            <UInput
              v-model="state.email"
              type="email"
              autocomplete="username"
              placeholder="voce@empresa.com"
              autofocus
              class="w-full"
              :ui="inputUi"
            />
          </UFormField>

          <UFormField label="Senha" name="password" :ui="fieldUi">
            <UInput
              v-model="state.password"
              type="password"
              autocomplete="current-password"
              placeholder="Sua senha"
              class="w-full"
              :ui="inputUi"
            />
          </UFormField>

          <button
            type="submit"
            class="btn"
            :disabled="loading"
            :aria-busy="loading"
          >
            {{ loading ? 'Entrando…' : 'Entrar' }}
            <span class="arrow" aria-hidden="true">↗</span>
          </button>
        </UForm>
      </section>
    </div>
  </main>
</template>

<script setup lang="ts">
import type { FormError } from '@nuxt/ui'

definePageMeta({ layout: false })
// The page itself never scrolls (`.login` does, when the window is too short),
// so overlays such as the dev-only Nuxt DevTools can't add a strip below it.
useHead({ title: 'Entrar | CRM', bodyAttrs: { class: 'bg-[#050505] overflow-hidden' } })

const route = useRoute()
const { login } = useAuth()
const { companies, loadCompany } = useCompany()

const state = reactive({ email: '', password: '' })
const loading = ref(false)
const errorMessage = ref('')

// Hooks for the scoped styles below (Grupo Enriquecedor design system, FormPanel).
const fieldUi = { label: 'field-label', error: 'field-error' }
const inputUi = { base: 'field-input' }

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
    const target = safeRedirect(route.query.redirect)
    // On failure the auth middleware retries, and pages show their own state.
    await loadCompany().catch(() => null)
    // Users in several companies pick one first; with a single one they go straight in.
    await navigateTo(companies.value.length > 1 ? { path: '/select-company', query: { redirect: target } } : target)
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

<style scoped>
/* Values from the Grupo Enriquecedor design system (tokens + FormPanel, Button, Hero). */
.login {
  --green: #17b867;
  --green-hover: #12a45c;
  --erro: #fca5a5;

  height: 100vh;
  height: 100dvh;
  overflow-y: auto;
  display: grid;
  place-items: center;
  padding: 40px 18px;
  color: #fff;
  font-family: "Poppins", "Segoe UI", Arial, sans-serif;
  letter-spacing: -0.008em;
  line-height: 1.55;
  -webkit-font-smoothing: antialiased;
  background:
    radial-gradient(ellipse at 84% 34%, rgba(23, 184, 103, 0.14), transparent 35%),
    radial-gradient(ellipse at 15% 78%, rgba(40, 97, 54, 0.14), transparent 38%),
    #050505;
}

.login-inner {
  width: 100%;
  max-width: 440px;
}

.login-logo {
  display: block;
  width: 128px;
  height: auto;
  margin: 0 auto 28px;
}

.form-panel {
  color-scheme: dark;
  padding: 39px;
  background: #141614;
  border: 1px solid #354039;
  border-radius: 17px;
  box-shadow: 0 20px 48px rgba(0, 0, 0, 0.14);
}

.form-kicker {
  color: #91e9b7;
  text-transform: uppercase;
  font-weight: 700;
  font-size: 11px;
  letter-spacing: 0.12em;
}

.form-panel h1 {
  font-size: 30px;
  font-weight: 600;
  line-height: 1.12;
  letter-spacing: -0.036em;
  margin: 13px 0 10px;
}

.form-help {
  font-size: 13px;
  color: #b9c7bd;
  margin-bottom: 9px;
}

.form-erro {
  margin-top: 16px;
  font-size: 13px;
  color: var(--erro);
  background: rgba(248, 113, 113, 0.1);
  border: 1px solid rgba(248, 113, 113, 0.35);
  border-radius: 10px;
  padding: 10px 13px;
}

.form-fields :deep(.field-label) {
  display: block;
  margin: 15px 0 6px;
  font-size: 12px;
  font-weight: 600;
  color: #f0f5f1;
}

.form-fields :deep(.field-input) {
  min-height: 48px;
  padding: 12px 13px;
  border-radius: 10px;
  border: 1px solid #526155;
  background: #202520;
  color: #fff;
  box-shadow: none;
  /* 16px: below this, iPhone Safari zooms in when the field gets focus. */
  font-size: 16px;
  transition: border-color 0.2s, box-shadow 0.2s;
}

.form-fields :deep(.field-input::placeholder) {
  color: #9aa69c;
}

.form-fields :deep(.field-input:focus) {
  outline: none;
  border-color: var(--green);
  box-shadow: 0 0 0 3px rgba(23, 184, 103, 0.22);
}

.form-fields :deep(.field-input[aria-invalid="true"]) {
  border-color: rgba(248, 113, 113, 0.35);
}

.form-fields :deep(.field-error) {
  margin-top: 6px;
  font-size: 13px;
  color: var(--erro);
}

/* White on green is 2.6:1 (below AA): a design system decision kept on purpose. */
.btn {
  display: flex;
  width: 100%;
  align-items: center;
  justify-content: center;
  gap: 14px;
  min-height: 53px;
  margin-top: 25px;
  padding: 14px 25px;
  border: 0;
  border-radius: 10px;
  background: var(--green);
  color: #fff;
  font-size: 15px;
  font-weight: 700;
  cursor: pointer;
  box-shadow: 0 7px 18px rgba(23, 184, 103, 0.1);
  transition: background 0.2s, transform 0.2s, box-shadow 0.2s;
}

.btn:hover:not(:disabled) {
  background: var(--green-hover);
  transform: translateY(-2px);
  box-shadow: 0 10px 28px rgba(23, 184, 103, 0.22);
}

.btn:disabled {
  opacity: 0.6;
  cursor: wait;
}

.btn:focus-visible {
  outline: 3px solid var(--green);
  outline-offset: 3px;
}

.btn .arrow {
  font-size: 19px;
  font-weight: 400;
  line-height: 1;
}

@media (max-width: 760px) {
  .form-panel { padding: 24px; }
  .form-panel h1 { font-size: 26px; }
}

@media (prefers-reduced-motion: reduce) {
  .btn,
  .form-fields :deep(.field-input) { transition: none; }
  .btn:hover:not(:disabled) { transform: none; }
}
</style>

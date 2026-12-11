<template>
  <UModal v-model:open="open" title="Novo negócio" :ui="{ content: 'max-w-lg' }">
    <template #body>
      <UForm
        id="deal-create-form"
        ref="form"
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
          data-testid="deal-create-error"
        />

        <UFormField label="Título" name="name" required>
          <UInput v-model="state.name" placeholder="Ex.: Implantação CRM" autofocus class="w-full" />
        </UFormField>

        <UFormField label="Valor (R$)" name="value">
          <UInput
            v-model="state.value"
            inputmode="decimal"
            placeholder="0,00"
            class="w-full"
          />
        </UFormField>

        <UFormField label="Pessoa" name="person" description="Pessoa e/ou empresa: informe ao menos uma.">
          <ContactPicker v-model="state.person" resource="people" placeholder="Buscar ou criar pessoa" />
        </UFormField>

        <UFormField label="Empresa" name="corporation">
          <ContactPicker v-model="state.corporation" resource="corporations" placeholder="Buscar ou criar empresa" />
        </UFormField>

        <div class="grid gap-4 sm:grid-cols-2">
          <UFormField label="Funil" name="pipeline_id" required>
            <USelect
              v-model="state.pipeline_id"
              :items="pipelineItems"
              class="w-full"
              @update:model-value="onPipelineChange"
            />
          </UFormField>

          <UFormField label="Etapa" name="stage_id" required>
            <USelect v-model="state.stage_id" :items="stageItems" class="w-full" />
          </UFormField>
        </div>

        <UFormField label="Proprietário" name="owner_id">
          <USelect v-model="state.owner_id" :items="ownerItems" class="w-full" />
        </UFormField>

        <UFormField label="Etiquetas" name="tag_ids">
          <USelectMenu
            v-model="state.tag_ids"
            :items="tagItems"
            value-key="value"
            multiple
            placeholder="Nenhuma"
            class="w-full"
          />
        </UFormField>
      </UForm>
    </template>

    <template #footer>
      <div class="flex w-full justify-end gap-2">
        <UButton label="Cancelar" color="neutral" variant="ghost" @click="open = false" />
        <UButton
          type="submit"
          form="deal-create-form"
          label="Salvar"
          :loading="saving"
          :disabled="saving"
        />
      </div>
    </template>
  </UModal>
</template>

<script setup lang="ts">
import type { FormError } from '@nuxt/ui'
import type { ContactPick } from './ContactPicker.vue'

interface Stage {
  id: number
  name: string
}

interface Pipeline {
  id: number
  name: string
  stages: Stage[]
}

interface Member {
  user_id: number
  email: string
  name: string | null
}

interface Tag {
  id: number
  name: string
}

const props = defineProps<{ pipelineId: number, stageId: number }>()
const emit = defineEmits<{ created: [] }>()
const open = defineModel<boolean>('open', { default: false })

const api = useApi()
const toast = useToast()
const { user } = useAuth()
const { company } = useCompany()


function blankState() {
  return {
    name: '',
    value: '',
    person: undefined as ContactPick | undefined,
    corporation: undefined as ContactPick | undefined,
    pipeline_id: props.pipelineId,
    stage_id: props.stageId,
    owner_id: user.value?.id,
    tag_ids: [] as number[]
  }
}

const state = reactive(blankState())
const saving = ref(false)
const form = useTemplateRef("form")
const errorMessage = ref('')

const pipelines = ref<Pipeline[]>([])
const members = ref<Member[]>([])
const tags = ref<Tag[]>([])

const pipelineItems = computed(() => pipelines.value.map(p => ({ label: p.name, value: p.id })))
const stageItems = computed(() =>
  (pipelines.value.find(p => p.id === state.pipeline_id)?.stages ?? []).map(s => ({ label: s.name, value: s.id }))
)
const ownerItems = computed(() => members.value.map(m => ({ label: m.name || m.email, value: m.user_id })))
const tagItems = computed(() => tags.value.map(t => ({ label: t.name, value: t.id })))

// Every open starts clean, preset with the clicked column; options are (re)loaded too.
watch(open, async (isOpen) => {
  if (!isOpen || !company.value) return
  Object.assign(state, blankState())
  errorMessage.value = ''
  const base = `/companies/${company.value.id}`
  const query = { page_size: 100 }
  try {
    const [p, m, t] = await Promise.all([
      api.request<Page<Pipeline>>(`${base}/pipelines`, { query }),
      api.request<Page<Member>>(`${base}/members`, { query }),
      api.request<Page<Tag>>(`${base}/tags`, { query: { ...query, entity: 'deal' } })
    ])
    pipelines.value = p.results
    members.value = m.results
    tags.value = t.results
  }
  catch (error) {
    errorMessage.value = apiErrorMessage(error)
  }
}, { immediate: true })

// Picking a person or corporation (also by "create") clears the "one of the two" error.
watch(() => [state.person, state.corporation], () => {
  form.value?.validate({ name: 'person', silent: true })
})

function onPipelineChange(pipelineId: number) {
  state.stage_id = pipelines.value.find(p => p.id === pipelineId)?.stages[0]?.id ?? state.stage_id
}

function validate(values: Partial<typeof state>): FormError[] {
  const errors: FormError[] = []
  if (!values.name?.trim()) errors.push({ name: 'name', message: 'Informe o título.' })
  if (parseMoney(values.value ?? '') === null) {
    errors.push({ name: 'value', message: 'Informe um valor válido, ex.: 2.500,75.' })
  }
  if (!values.person && !values.corporation) {
    errors.push({ name: 'person', message: 'Informe uma pessoa ou uma empresa.' })
  }
  return errors
}

/** An existing pick keeps its id; a new one is created first (name only). */
async function resolveId(pick: ContactPick | undefined, resource: 'people' | 'corporations'): Promise<number | null> {
  if (!pick) return null
  if (pick.id !== null) return pick.id
  const created = await api.request<{ id: number }>(`/companies/${company.value!.id}/${resource}`, {
    method: 'POST',
    body: { name: pick.name }
  })
  pick.id = created.id // a retry after a failed deal save won't create it twice
  return created.id
}

async function onSubmit() {
  if (saving.value || !company.value) return
  saving.value = true
  errorMessage.value = ''
  try {
    const body = {
      name: state.name.trim(),
      value: parseMoney(state.value),
      pipeline_id: state.pipeline_id,
      stage_id: state.stage_id,
      owner_id: state.owner_id ?? null,
      tag_ids: state.tag_ids,
      person_id: await resolveId(state.person, 'people'),
      corporation_id: await resolveId(state.corporation, 'corporations')
    }
    await api.request(`/companies/${company.value.id}/deals`, { method: 'POST', body })
    open.value = false
    toast.add({ title: 'Negócio criado', color: 'success' })
    emit('created')
  }
  catch (error) {
    errorMessage.value = apiErrorMessage(error)
  }
  finally {
    saving.value = false
  }
}
</script>

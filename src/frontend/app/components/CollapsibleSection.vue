<!-- A titled list that folds as a whole by clicking its title. -->
<template>
  <section>
    <button
      type="button"
      class="mb-2 flex w-full items-center gap-1 text-start text-sm font-semibold text-highlighted"
      :aria-expanded="open"
      data-testid="section-toggle"
      @click="open = !open"
    >
      <UIcon name="i-lucide-chevron-down" class="size-4 shrink-0 text-muted transition-transform" :class="open ? '' : '-rotate-90'" />
      {{ title }}
      <span class="font-normal text-muted">{{ count }}</span>
    </button>
    <div v-show="open">
      <slot />
    </div>
  </section>
</template>

<script setup lang="ts">
defineProps<{ title: string, count: number | string }>()

const open = ref(true)
</script>

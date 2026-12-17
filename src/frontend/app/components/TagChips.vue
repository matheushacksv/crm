<!-- A deal's/person's/corporation's tags as colored chips. -->
<template>
  <span class="flex min-w-0 flex-wrap gap-1 text-xs">
    <span v-for="tag in tags" :key="tag.id" class="inline-flex min-w-0 max-w-full items-center gap-1 rounded-sm bg-elevated px-1.5 py-0.5 text-default" :title="tag.name">
      <span class="size-2 shrink-0 rounded-full" :style="{ backgroundColor: tag.color }" />
      <span class="truncate">{{ tag.name }}</span>
    </span>
  </span>
</template>

<script setup lang="ts">
defineProps<{ tags: { id: number, name: string, color: string }[] }>()
</script>

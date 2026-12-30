<!-- Derived from jxxghp/MoviePilot-Plugins BrushFlow 6.1.12 (GPL-3.0). Modified by zwjtano, 2026-12-30: isolated MTeamFlow workbench. -->
<script setup>
import { onMounted } from 'vue'
import MTeamFlowWorkbench from './MTeamFlowWorkbench.vue'

defineProps({
  initialConfig: { type: Object, default: () => ({}) },
  api: { type: Object, default: () => ({}) },
})

const emit = defineEmits(['layout', 'close'])

onMounted(() => {
  emit('layout', { maxWidth: '80rem' })
})
</script>

<template>
  <MTeamFlowWorkbench
    :api="api"
    plugin-id="MTeamFlow"
    initial-tab="config"
    show-close
    compact
    @close="$emit('close')"
  />
</template>

<!-- Derived from jxxghp/MoviePilot-Plugins BrushFlow 6.1.12 (GPL-3.0). Modified by zwjtano, 2026-12-30: isolated MTeamFlow workbench. -->
<script setup>
import MTeamFlowWorkbench from './MTeamFlowWorkbench.vue'

defineProps({
  api: { type: Object, default: () => ({}) },
})

defineEmits(['action', 'close'])
</script>

<template>
  <MTeamFlowWorkbench
    :api="api"
    plugin-id="MTeamFlow"
    show-close
    compact
    @action="$emit('action')"
    @close="$emit('close')"
  />
</template>

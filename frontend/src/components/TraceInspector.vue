<script setup>
import { ref } from 'vue'
import { ChevronDown, ChevronRight, Wrench, Clock, AlertTriangle } from 'lucide-vue-next'

defineProps({
  traces: { type: Array, default: () => [] },
})

const expanded = ref({})
function toggle(idx) {
  expanded.value[idx] = !expanded.value[idx]
}

function statusBadgeClass(status) {
  if (status === 'success') return 'bg-emerald-500/15 text-emerald-300 border-emerald-500/30'
  if (status === 'retried') return 'bg-amber-500/15 text-amber-300 border-amber-500/30'
  if (status === 'rejected') return 'bg-slate-700 text-slate-300 border-slate-600'
  return 'bg-rose-500/15 text-rose-300 border-rose-500/30'
}
</script>

<template>
  <div class="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
    <div class="flex items-center justify-between mb-3">
      <h3 class="text-sm font-semibold text-slate-200 uppercase tracking-wider flex items-center gap-2">
        <Wrench class="h-4 w-4 text-emerald-400" />
        Execution Trace ({{ traces.length }})
      </h3>
    </div>

    <div v-if="!traces.length" class="text-xs text-slate-500 italic">
      Tool calls, arguments, latencies, and recovery events will appear here live.
    </div>

    <div class="space-y-2 max-h-96 overflow-y-auto pr-1">
      <div
        v-for="(trace, idx) in traces"
        :key="idx"
        class="rounded-lg border border-slate-800 bg-slate-950/60 overflow-hidden"
      >
        <button
          type="button"
          class="w-full flex items-center justify-between gap-2 px-3 py-2 text-left hover:bg-slate-900/80 transition"
          @click="toggle(idx)"
        >
          <div class="flex items-center gap-2 min-w-0">
            <ChevronDown v-if="expanded[idx]" class="h-3.5 w-3.5 text-slate-400 shrink-0" />
            <ChevronRight v-else class="h-3.5 w-3.5 text-slate-400 shrink-0" />
            <span class="text-xs font-mono font-semibold text-sky-300 truncate">
              {{ trace.tool_name }}
            </span>
            <span
              class="text-[10px] px-1.5 py-0.5 rounded border uppercase font-medium"
              :class="statusBadgeClass(trace.status)"
            >
              {{ trace.status }}
            </span>
          </div>

          <span class="text-[11px] text-slate-400 flex items-center gap-1 shrink-0">
            <Clock class="h-3 w-3" />
            {{ trace.latency_ms }}ms
          </span>
        </button>

        <div v-if="expanded[idx]" class="border-t border-slate-800 p-3 space-y-2 text-xs">
          <div>
            <div class="text-[11px] uppercase text-slate-500 mb-1">Arguments</div>
            <pre class="bg-slate-900 rounded p-2 text-slate-300 overflow-x-auto font-mono text-[11px]">{{ JSON.stringify(trace.arguments, null, 2) }}</pre>
          </div>
          <div v-if="trace.error" class="flex items-start gap-1.5 text-rose-300 bg-rose-500/10 p-2 rounded">
            <AlertTriangle class="h-3.5 w-3.5 shrink-0 mt-0.5" />
            <span>{{ trace.error }}</span>
          </div>
          <div>
            <div class="text-[11px] uppercase text-slate-500 mb-1">Output Preview</div>
            <pre class="bg-slate-900 rounded p-2 text-slate-300 whitespace-pre-wrap break-words font-mono text-[11px]">{{ trace.output_preview }}</pre>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

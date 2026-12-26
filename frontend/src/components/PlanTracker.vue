<script setup>
import { CheckCircle2, Circle, Loader2, XCircle } from 'lucide-vue-next'

defineProps({
  goalSummary: { type: String, default: '' },
  plan: { type: Array, default: () => [] },
  verification: { type: Object, default: null },
})
</script>

<template>
  <div class="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
    <div class="flex items-center justify-between gap-2 mb-3">
      <h3 class="text-sm font-semibold text-slate-200 uppercase tracking-wider">
        Execution Plan
      </h3>
      <span
        v-if="verification"
        class="text-xs px-2 py-0.5 rounded-full font-medium"
        :class="
          verification.passed
            ? 'bg-emerald-500/15 text-emerald-300 border border-emerald-500/30'
            : 'bg-amber-500/15 text-amber-300 border border-amber-500/30'
        "
      >
        Verifier: {{ Math.round((verification.confidence_score || 0) * 100) }}% confidence
      </span>
    </div>

    <p v-if="goalSummary" class="text-xs text-slate-400 mb-3">
      {{ goalSummary }}
    </p>

    <div v-if="!plan.length" class="text-xs text-slate-500 italic">
      Waiting for Planner node to decompose the task...
    </div>

    <ol class="space-y-2.5">
      <li
        v-for="step in plan"
        :key="step.id"
        class="flex items-start gap-2.5 rounded-lg border border-slate-800/80 bg-slate-950/50 p-2.5"
      >
        <CheckCircle2
          v-if="step.status === 'done'"
          class="h-4 w-4 text-emerald-400 mt-0.5 shrink-0"
        />
        <Loader2
          v-else-if="step.status === 'in_progress'"
          class="h-4 w-4 text-sky-400 animate-spin mt-0.5 shrink-0"
        />
        <XCircle
          v-else-if="step.status === 'failed'"
          class="h-4 w-4 text-rose-400 mt-0.5 shrink-0"
        />
        <Circle v-else class="h-4 w-4 text-slate-600 mt-0.5 shrink-0" />

        <div class="min-w-0 flex-1">
          <div class="flex items-center justify-between gap-2">
            <span class="text-xs font-medium text-slate-200">{{ step.title }}</span>
            <span class="text-[10px] font-mono px-1.5 py-0.5 rounded bg-slate-800 text-slate-400">
              {{ step.suggested_tool }}
            </span>
          </div>
          <p class="text-xs text-slate-400 mt-0.5">{{ step.description }}</p>
        </div>
      </li>
    </ol>
  </div>
</template>

<script setup>
import { BarChart3, CheckCircle2, XCircle } from 'lucide-vue-next'

defineProps({
  evalData: {
    type: Object,
    default: () => ({ summary: null, records: [] }),
  },
})
</script>

<template>
  <div class="space-y-4">
    <div class="flex items-center justify-between">
      <div>
        <h2 class="text-lg font-bold text-slate-100 flex items-center gap-2">
          <BarChart3 class="h-5 w-5 text-emerald-400" />
          Agent Evaluation &amp; Telemetry
        </h2>
        <p class="text-xs text-slate-400 mt-0.5">
          Run <code class="bg-slate-800 px-1.5 py-0.5 rounded text-emerald-300">python -m scout_ai.evals.run_evals</code> in backend to append benchmark runs.
        </p>
      </div>
    </div>

    <div v-if="evalData.summary" class="grid grid-cols-2 md:grid-cols-4 gap-3">
      <div class="rounded-xl border border-slate-800 bg-slate-900/70 p-4">
        <div class="text-xs text-slate-400">Task Success Rate</div>
        <div class="text-2xl font-bold text-emerald-400 mt-1">
          {{ Math.round((evalData.summary.pass_rate || 0) * 100) }}%
        </div>
      </div>
      <div class="rounded-xl border border-slate-800 bg-slate-900/70 p-4">
        <div class="text-xs text-slate-400">Tool Selection Accuracy</div>
        <div class="text-2xl font-bold text-sky-400 mt-1">
          {{ Math.round((evalData.summary.avg_tool_accuracy || 0) * 100) }}%
        </div>
      </div>
      <div class="rounded-xl border border-slate-800 bg-slate-900/70 p-4">
        <div class="text-xs text-slate-400">Citation Validity</div>
        <div class="text-2xl font-bold text-purple-400 mt-1">
          {{ Math.round((evalData.summary.citation_validity_rate || 0) * 100) }}%
        </div>
      </div>
      <div class="rounded-xl border border-slate-800 bg-slate-900/70 p-4">
        <div class="text-xs text-slate-400">Avg Latency</div>
        <div class="text-2xl font-bold text-slate-200 mt-1">
          {{ evalData.summary.avg_latency_ms || 0 }}ms
        </div>
      </div>
    </div>

    <div class="rounded-xl border border-slate-800 bg-slate-900/60 overflow-hidden">
      <div v-if="!evalData.records?.length" class="p-8 text-center text-xs text-slate-500">
        No evaluation records logged yet. Run the automated eval suite to populate benchmarks.
      </div>
      <table v-else class="w-full text-left text-xs">
        <thead class="bg-slate-950/70 text-slate-400 border-b border-slate-800">
          <tr>
            <th class="px-4 py-2.5">Task</th>
            <th class="px-4 py-2.5">Status</th>
            <th class="px-4 py-2.5">Tool Acc</th>
            <th class="px-4 py-2.5">Citations</th>
            <th class="px-4 py-2.5">Latency</th>
            <th class="px-4 py-2.5">Tokens</th>
          </tr>
        </thead>
        <tbody class="divide-y divide-slate-800/70">
          <tr v-for="rec in evalData.records" :key="rec.id" class="hover:bg-slate-900/80">
            <td class="px-4 py-2.5 text-slate-200 max-w-md truncate">{{ rec.task }}</td>
            <td class="px-4 py-2.5">
              <span v-if="rec.passed" class="inline-flex items-center gap-1 text-emerald-400">
                <CheckCircle2 class="h-3.5 w-3.5" /> Pass
              </span>
              <span v-else class="inline-flex items-center gap-1 text-rose-400">
                <XCircle class="h-3.5 w-3.5" /> Fail
              </span>
            </td>
            <td class="px-4 py-2.5 text-slate-300">{{ Math.round(rec.tool_accuracy * 100) }}%</td>
            <td class="px-4 py-2.5 text-slate-300">{{ rec.citation_valid ? 'Valid' : 'Invalid' }}</td>
            <td class="px-4 py-2.5 text-slate-400">{{ rec.latency_ms }}ms</td>
            <td class="px-4 py-2.5 text-slate-400">{{ rec.total_tokens }}</td>
          </tr>
        </tbody>
      </table>
    </div>
  </div>
</template>

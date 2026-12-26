<script setup>
import { ref } from 'vue'
import { ShieldAlert, Check, X } from 'lucide-vue-next'

defineProps({
  pendingApproval: { type: Object, required: true },
})

const emit = defineEmits(['decide'])
const comment = ref('')
</script>

<template>
  <div class="rounded-xl border border-amber-500/40 bg-amber-500/10 p-4 space-y-3">
    <div class="flex items-start gap-3">
      <div class="p-2 rounded-lg bg-amber-500/20 text-amber-300 shrink-0">
        <ShieldAlert class="h-5 w-5" />
      </div>
      <div class="min-w-0 flex-1">
        <h3 class="text-sm font-semibold text-amber-200">
          Human Approval Required (LangGraph Interrupt)
        </h3>
        <p class="text-xs text-amber-100/80 mt-0.5">
          {{ pendingApproval.reason }}
        </p>
      </div>
    </div>

    <div class="bg-slate-950/80 border border-slate-800 rounded-lg p-3 text-xs">
      <div class="text-slate-400 mb-1">
        Tool: <span class="font-mono text-sky-300 font-semibold">{{ pendingApproval.tool_name }}</span>
      </div>
      <pre class="text-slate-300 font-mono text-[11px] overflow-x-auto max-h-40">{{ JSON.stringify(pendingApproval.arguments, null, 2) }}</pre>
    </div>

    <div class="flex flex-wrap items-center gap-2">
      <input
        v-model="comment"
        type="text"
        placeholder="Optional note or rejection reason..."
        class="flex-1 min-w-[200px] rounded-lg border border-slate-700 bg-slate-900 px-3 py-1.5 text-xs text-slate-100 placeholder-slate-500 focus:border-amber-400 focus:outline-none"
      />
      <button
        type="button"
        class="inline-flex items-center gap-1.5 rounded-lg bg-emerald-500 hover:bg-emerald-400 px-3.5 py-1.5 text-xs font-semibold text-slate-950 transition cursor-pointer"
        @click="emit('decide', true, comment)"
      >
        <Check class="h-3.5 w-3.5" />
        Approve &amp; Execute
      </button>
      <button
        type="button"
        class="inline-flex items-center gap-1.5 rounded-lg bg-rose-500/20 hover:bg-rose-500/30 border border-rose-500/40 px-3.5 py-1.5 text-xs font-semibold text-rose-200 transition cursor-pointer"
        @click="emit('decide', false, comment)"
      >
        <X class="h-3.5 w-3.5" />
        Reject
      </button>
    </div>
  </div>
</template>

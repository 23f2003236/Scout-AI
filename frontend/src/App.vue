<script setup>
import { onMounted, ref } from 'vue'
import {
  Activity,
  BarChart3,
  Compass,
  Cpu,
  History,
  Play,
  Plus,
  Sparkles,
} from 'lucide-vue-next'
import ApprovalBanner from './components/ApprovalBanner.vue'
import EvalDashboard from './components/EvalDashboard.vue'
import PlanTracker from './components/PlanTracker.vue'
import ReportPanel from './components/ReportPanel.vue'
import TraceInspector from './components/TraceInspector.vue'
import { useScoutRuns } from './composables/useScoutRuns'

const {
  runs,
  activeRun,
  health,
  evalData,
  isSubmitting,
  errorMessage,
  fetchHealth,
  fetchRuns,
  fetchEvals,
  selectRun,
  startRun,
  submitApproval,
} = useScoutRuns()

const activeTab = ref('workspace') // 'workspace' | 'evals'
const taskInput = ref('')
const requireApproval = ref(true)

const demoPrompts = [
  'Research the best three platforms to deploy a FastAPI application. Compare their free plans, limitations, and deployment process, and save a summary CSV.',
  'Inspect the langchain-ai/langgraph GitHub repository (stars, primary language, recent issues) and summarize what makes it suited for stateful agents.',
  'Calculate the annual cost of 3 cloud instances at $24.50/month each with a 15% discount, and report today’s UTC date alongside a 30-day renewal deadline.',
]

onMounted(async () => {
  await Promise.all([fetchHealth(), fetchRuns(), fetchEvals()])
  if (runs.value.length && !activeRun.value) {
    await selectRun(runs.value[0].id)
  }
})

function startNewTask() {
  activeTab.value = 'workspace'
  activeRun.value = null
}

async function handleSubmit() {
  const prompt = taskInput.value.trim()
  if (!prompt || isSubmitting.value) return
  activeTab.value = 'workspace'
  await startRun(prompt, requireApproval.value)
  taskInput.value = ''
}

function statusPillClass(status) {
  if (status === 'completed') return 'bg-emerald-500/15 text-emerald-300 border-emerald-500/30'
  if (status === 'waiting_approval') return 'bg-amber-500/15 text-amber-300 border-amber-500/30'
  if (status === 'failed') return 'bg-rose-500/15 text-rose-300 border-rose-500/30'
  return 'bg-sky-500/15 text-sky-300 border-sky-500/30'
}
</script>

<template>
  <div class="min-h-screen bg-slate-950 text-slate-100 flex flex-col md:flex-row">
    <!-- Left Sidebar: Navigation & Persistent Run History -->
    <aside class="w-full md:w-72 border-b md:border-b-0 md:border-r border-slate-800 bg-slate-900/50 flex flex-col shrink-0">
      <div class="p-4 border-b border-slate-800 flex items-center justify-between">
        <div class="flex items-center gap-2.5">
          <div class="h-8 w-8 rounded-lg bg-emerald-500/15 text-emerald-400 flex items-center justify-center">
            <Compass class="h-5 w-5" />
          </div>
          <div>
            <div class="text-sm font-bold tracking-tight">Scout AI</div>
            <div class="text-[11px] text-slate-400">Autonomous Agent</div>
          </div>
        </div>
        <button
          type="button"
          class="inline-flex items-center gap-1 rounded-lg bg-emerald-500 hover:bg-emerald-400 px-2.5 py-1.5 text-xs font-semibold text-slate-950 transition cursor-pointer"
          @click="startNewTask"
        >
          <Plus class="h-3.5 w-3.5" />
          New
        </button>
      </div>

      <!-- Mode Tabs -->
      <div class="p-2 grid grid-cols-2 gap-1.5 border-b border-slate-800">
        <button
          type="button"
          class="flex items-center justify-center gap-1.5 rounded-lg py-1.5 text-xs font-medium transition cursor-pointer"
          :class="
            activeTab === 'workspace'
              ? 'bg-slate-800 text-slate-100'
              : 'text-slate-400 hover:text-slate-200'
          "
          @click="activeTab = 'workspace'"
        >
          <Activity class="h-3.5 w-3.5" />
          Workspace
        </button>
        <button
          type="button"
          class="flex items-center justify-center gap-1.5 rounded-lg py-1.5 text-xs font-medium transition cursor-pointer"
          :class="
            activeTab === 'evals'
              ? 'bg-slate-800 text-slate-100'
              : 'text-slate-400 hover:text-slate-200'
          "
          @click="activeTab = 'evals'; fetchEvals()"
        >
          <BarChart3 class="h-3.5 w-3.5" />
          Evals
        </button>
      </div>

      <!-- Run History List -->
      <div class="flex-1 overflow-y-auto p-2 space-y-1">
        <div class="px-2 py-1 text-[11px] font-semibold uppercase tracking-wider text-slate-500 flex items-center gap-1.5">
          <History class="h-3 w-3" />
          Recent Runs
        </div>
        <div v-if="!runs.length" class="px-2 py-4 text-xs text-slate-500 italic">
          No runs recorded yet.
        </div>
        <button
          v-for="run in runs"
          :key="run.id"
          type="button"
          class="w-full text-left rounded-lg px-2.5 py-2 transition cursor-pointer border"
          :class="
            activeRun?.id === run.id && activeTab === 'workspace'
              ? 'bg-slate-800/90 border-slate-700'
              : 'border-transparent hover:bg-slate-800/40'
          "
          @click="activeTab = 'workspace'; selectRun(run.id)"
        >
          <div class="text-xs font-medium text-slate-200 line-clamp-1">{{ run.task }}</div>
          <div class="flex items-center justify-between mt-1">
            <span
              class="text-[10px] px-1.5 py-0.5 rounded border uppercase"
              :class="statusPillClass(run.status)"
            >
              {{ run.status }}
            </span>
            <span class="text-[10px] text-slate-500">{{ run.latency_ms }}ms</span>
          </div>
        </button>
      </div>

      <!-- System Footer -->
      <div v-if="health" class="p-3 border-t border-slate-800 text-[11px] text-slate-400 space-y-1">
        <div class="flex items-center gap-1.5 text-slate-300 font-medium">
          <Cpu class="h-3.5 w-3.5 text-emerald-400" />
          NIM Dual-Model Routing
        </div>
        <div class="truncate font-mono text-[10px]">R: {{ health.reasoning_model }}</div>
        <div class="truncate font-mono text-[10px]">F: {{ health.fast_model }}</div>
        <div class="text-[10px] text-slate-500">DB: {{ health.database }}</div>
      </div>
    </aside>

    <!-- Main Mission Control Canvas -->
    <main class="flex-1 overflow-y-auto p-5 md:p-8 max-w-6xl mx-auto w-full space-y-6">
      <div
        v-if="errorMessage"
        class="rounded-xl border border-rose-500/40 bg-rose-500/10 px-4 py-3 text-xs text-rose-200"
      >
        {{ errorMessage }}
      </div>

      <!-- Eval Suite Dashboard -->
      <EvalDashboard v-if="activeTab === 'evals'" :eval-data="evalData" />

      <!-- Workspace View -->
      <template v-else>
        <!-- New Task Composer -->
        <section
          v-if="!activeRun"
          class="rounded-2xl border border-slate-800 bg-slate-900/60 p-6 space-y-4"
        >
          <div>
            <h1 class="text-xl font-bold tracking-tight flex items-center gap-2">
              <Sparkles class="h-5 w-5 text-emerald-400" />
              Launch Autonomous Research or Workflow Task
            </h1>
            <p class="text-xs text-slate-400 mt-1">
              Scout AI decomposes your task into a LangGraph plan, invokes real tools with retry
              recovery, verifies citations, and streams live telemetry.
            </p>
          </div>

          <form class="space-y-3" @submit.prevent="handleSubmit">
            <textarea
              v-model="taskInput"
              rows="4"
              placeholder="e.g. Research the best three platforms to deploy a FastAPI application. Compare their free plans, limitations, and deployment process."
              class="w-full rounded-xl border border-slate-700 bg-slate-950 p-3.5 text-sm text-slate-100 placeholder-slate-500 focus:border-emerald-400 focus:outline-none"
            />
            <div class="flex flex-wrap items-center justify-between gap-3">
              <label class="inline-flex items-center gap-2 text-xs text-slate-300 cursor-pointer">
                <input
                  v-model="requireApproval"
                  type="checkbox"
                  class="rounded border-slate-700 bg-slate-900 text-emerald-500 focus:ring-emerald-500"
                />
                Require Human Approval before saving files (HITL interrupt)
              </label>

              <button
                type="submit"
                :disabled="isSubmitting || taskInput.trim().length < 3"
                class="inline-flex items-center gap-2 rounded-xl bg-emerald-500 hover:bg-emerald-400 disabled:opacity-50 px-5 py-2 text-sm font-semibold text-slate-950 transition cursor-pointer"
              >
                <Play class="h-4 w-4" />
                {{ isSubmitting ? 'Starting...' : 'Run Scout AI' }}
              </button>
            </div>
          </form>

          <div class="pt-2 border-t border-slate-800 space-y-2">
            <div class="text-[11px] uppercase tracking-wider text-slate-500 font-semibold">
              Quick Demo Presets
            </div>
            <div class="grid gap-2 md:grid-cols-3">
              <button
                v-for="(preset, idx) in demoPrompts"
                :key="idx"
                type="button"
                class="text-left rounded-lg border border-slate-800 bg-slate-950/60 hover:border-emerald-500/40 p-2.5 text-xs text-slate-300 transition cursor-pointer line-clamp-3"
                @click="taskInput = preset"
              >
                {{ preset }}
              </button>
            </div>
          </div>
        </section>

        <!-- Active Run View -->
        <section v-else class="space-y-5">
          <div class="rounded-xl border border-slate-800 bg-slate-900/60 p-4 flex flex-wrap items-center justify-between gap-3">
            <div class="min-w-0 flex-1">
              <div class="flex items-center gap-2 mb-1">
                <span
                  class="text-[11px] px-2 py-0.5 rounded-full border uppercase font-semibold"
                  :class="statusPillClass(activeRun.status)"
                >
                  {{ activeRun.status }}
                </span>
                <span class="text-xs font-mono text-slate-500">#{{ activeRun.id }}</span>
              </div>
              <h2 class="text-base font-semibold text-slate-100">{{ activeRun.task }}</h2>
            </div>

            <div class="flex items-center gap-4 text-xs text-slate-400">
              <div>
                <div class="text-[10px] uppercase text-slate-500">Latency</div>
                <div class="font-mono text-slate-200">{{ activeRun.latency_ms }}ms</div>
              </div>
              <div>
                <div class="text-[10px] uppercase text-slate-500">Tokens</div>
                <div class="font-mono text-slate-200">
                  {{ activeRun.token_usage?.total_tokens || 0 }}
                </div>
              </div>
            </div>
          </div>

          <ApprovalBanner
            v-if="activeRun.status === 'waiting_approval' && activeRun.pending_approval"
            :pending-approval="activeRun.pending_approval"
            @decide="submitApproval"
          />

          <div
            v-if="activeRun.error_message"
            class="rounded-xl border border-rose-500/40 bg-rose-500/10 p-3 text-xs text-rose-200"
          >
            {{ activeRun.error_message }}
          </div>

          <div class="grid gap-5 lg:grid-cols-12">
            <div class="lg:col-span-5 space-y-5">
              <PlanTracker
                :goal-summary="activeRun.goal_summary"
                :plan="activeRun.plan"
                :verification="activeRun.verification"
              />
              <TraceInspector :traces="activeRun.tool_traces" />
            </div>

            <div class="lg:col-span-7">
              <ReportPanel
                :report="activeRun.final_report"
                :sources="activeRun.sources"
                :files="activeRun.generated_files"
                :status="activeRun.status"
              />
            </div>
          </div>
        </section>
      </template>
    </main>
  </div>
</template>

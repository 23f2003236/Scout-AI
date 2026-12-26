/**
 * Vue 3 composable managing Scout AI runs, real-time SSE streaming,
 * Human-in-the-Loop approvals, and evaluation metrics.
 */
import { ref, onUnmounted } from 'vue'

export function useScoutRuns() {
  const runs = ref([])
  const activeRun = ref(null)
  const health = ref(null)
  const evalData = ref({ summary: null, records: [] })
  const isSubmitting = ref(false)
  const errorMessage = ref('')

  let activeSource = null

  function closeStream() {
    if (activeSource) {
      activeSource.close()
      activeSource = null
    }
  }

  async function fetchHealth() {
    try {
      const res = await fetch('/api/health')
      if (res.ok) health.value = await res.json()
    } catch {
      // Backend might still be starting up
    }
  }

  async function fetchRuns() {
    try {
      const res = await fetch('/api/runs')
      if (res.ok) {
        const data = await res.json()
        runs.value = data.runs || []
      }
    } catch (err) {
      errorMessage.value = `Failed to load run history: ${err.message}`
    }
  }

  async function fetchEvals() {
    try {
      const res = await fetch('/api/evals')
      if (res.ok) {
        evalData.value = await res.json()
      }
    } catch {
      // Non-critical if no evals have been run yet
    }
  }

  async function selectRun(runId) {
    closeStream()
    errorMessage.value = ''
    try {
      const res = await fetch(`/api/runs/${runId}`)
      if (!res.ok) throw new Error('Run not found')
      const data = await res.json()
      activeRun.value = data

      if (data.status === 'running' || data.status === 'waiting_approval') {
        subscribeToStream(runId)
      }
    } catch (err) {
      errorMessage.value = err.message
    }
  }

  function applyPatchToActiveRun(patch) {
    if (!activeRun.value) return
    activeRun.value = {
      ...activeRun.value,
      ...patch,
    }
  }

  function subscribeToStream(runId) {
    closeStream()
    const source = new EventSource(`/api/runs/${runId}/stream`)
    activeSource = source

    source.addEventListener('snapshot', (evt) => {
      activeRun.value = JSON.parse(evt.data)
    })

    source.addEventListener('node_update', (evt) => {
      const payload = JSON.parse(evt.data)
      applyPatchToActiveRun(payload)
    })

    source.addEventListener('approval_required', (evt) => {
      const payload = JSON.parse(evt.data)
      applyPatchToActiveRun({
        status: 'waiting_approval',
        pending_approval: payload.pending_approval,
      })
      fetchRuns()
    })

    source.addEventListener('run_completed', async () => {
      closeStream()
      await selectRun(runId)
      await fetchRuns()
    })

    source.addEventListener('run_failed', async (evt) => {
      const payload = JSON.parse(evt.data)
      applyPatchToActiveRun({
        status: 'failed',
        error_message: payload.error || 'Run failed',
      })
      closeStream()
      await fetchRuns()
    })

    source.onerror = () => {
      // Keep UI state intact; user can refresh or reopen if backend restarts
    }
  }

  async function startRun(task, requireApproval = true) {
    errorMessage.value = ''
    isSubmitting.value = true
    try {
      const res = await fetch('/api/runs', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ task, require_approval: requireApproval }),
      })
      if (!res.ok) {
        const err = await res.json().catch(() => ({}))
        throw new Error(err.detail || 'Failed to launch Scout AI run')
      }
      const { run_id } = await res.json()
      await fetchRuns()
      await selectRun(run_id)
    } catch (err) {
      errorMessage.value = err.message
    } finally {
      isSubmitting.value = false
    }
  }

  async function submitApproval(approved, comment = '') {
    if (!activeRun.value) return
    errorMessage.value = ''
    const runId = activeRun.value.id
    try {
      const res = await fetch(`/api/runs/${runId}/approve`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ approved, comment }),
      })
      if (!res.ok) {
        const err = await res.json().catch(() => ({}))
        throw new Error(err.detail || 'Approval request failed')
      }
      applyPatchToActiveRun({ status: 'running', pending_approval: null })
      subscribeToStream(runId)
    } catch (err) {
      errorMessage.value = err.message
    }
  }

  onUnmounted(closeStream)

  return {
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
  }
}

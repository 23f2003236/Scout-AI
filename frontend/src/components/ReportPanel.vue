<script setup>
import { computed } from 'vue'
import { marked } from 'marked'
import { Download, ExternalLink, FileText, Link2 } from 'lucide-vue-next'

const props = defineProps({
  report: { type: String, default: '' },
  sources: { type: Array, default: () => [] },
  files: { type: Array, default: () => [] },
  status: { type: String, default: 'running' },
})

// Strip raw HTML tags before Markdown parsing to guard against untrusted web snippets
function sanitizeMarkdown(md) {
  return (md || '').replace(/</g, '&lt;').replace(/>/g, '&gt;')
}

const renderedHtml = computed(() => {
  if (!props.report) return ''
  return marked.parse(sanitizeMarkdown(props.report), { breaks: true, gfm: true })
})
</script>

<template>
  <div class="space-y-4">
    <!-- Final Report Card -->
    <div class="rounded-xl border border-slate-800 bg-slate-900/60 p-5">
      <div class="flex flex-wrap items-center justify-between gap-3 mb-4 pb-3 border-b border-slate-800">
        <h3 class="text-sm font-semibold text-slate-200 uppercase tracking-wider flex items-center gap-2">
          <FileText class="h-4 w-4 text-emerald-400" />
          Research Report
        </h3>

        <div v-if="files.length" class="flex flex-wrap gap-2">
          <a
            v-for="file in files"
            :key="file.filename"
            :href="file.download_url"
            target="_blank"
            rel="noopener noreferrer"
            class="inline-flex items-center gap-1.5 rounded-lg border border-emerald-500/30 bg-emerald-500/10 hover:bg-emerald-500/20 px-2.5 py-1 text-xs font-medium text-emerald-300 transition"
          >
            <Download class="h-3.5 w-3.5" />
            {{ file.filename }}
          </a>
        </div>
      </div>

      <div v-if="renderedHtml" class="prose-scout text-sm" v-html="renderedHtml" />
      <div v-else class="text-xs text-slate-500 italic py-6 text-center">
        {{
          status === 'failed'
            ? 'Run stopped before generating a final report.'
            : 'Final cited Markdown report will appear once synthesis completes...'
        }}
      </div>
    </div>

    <!-- Verified Sources Panel -->
    <div class="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
      <h3 class="text-sm font-semibold text-slate-200 uppercase tracking-wider flex items-center gap-2 mb-3">
        <Link2 class="h-4 w-4 text-sky-400" />
        Verified Sources ({{ sources.length }})
      </h3>

      <div v-if="!sources.length" class="text-xs text-slate-500 italic">
        No external URLs collected yet.
      </div>

      <div class="grid gap-2 sm:grid-cols-2">
        <a
          v-for="src in sources"
          :key="src.id"
          :href="src.url"
          target="_blank"
          rel="noopener noreferrer"
          class="group rounded-lg border border-slate-800 bg-slate-950/60 p-2.5 hover:border-sky-500/40 transition block"
        >
          <div class="flex items-start justify-between gap-2">
            <span class="text-xs font-medium text-slate-200 group-hover:text-sky-300 line-clamp-1">
              [{{ src.id }}] {{ src.title }}
            </span>
            <ExternalLink class="h-3 w-3 text-slate-500 group-hover:text-sky-400 shrink-0 mt-0.5" />
          </div>
          <div class="text-[11px] text-slate-500 truncate mt-0.5">{{ src.url }}</div>
        </a>
      </div>
    </div>
  </div>
</template>

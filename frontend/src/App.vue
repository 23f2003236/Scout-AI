<script setup>
import { Compass } from 'lucide-vue-next'
</script>

<template>
  <div class="min-h-screen bg-slate-950 text-slate-100 flex items-center justify-center p-6">
    <div class="max-w-lg w-full rounded-2xl border border-slate-800 bg-slate-900/70 p-8 text-center">
      <div class="mx-auto mb-4 flex h-12 w-12 items-center justify-center rounded-xl bg-emerald-500/15 text-emerald-400">
        <Compass class="h-6 w-6" />
      </div>
      <h1 class="text-2xl font-bold tracking-tight">Scout AI</h1>
      <p class="mt-2 text-sm text-slate-400">
        Autonomous Research & Workflow Agent — Mission Control initializing.
      </p>
    </div>
  </div>
</template>

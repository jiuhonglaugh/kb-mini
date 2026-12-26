<template>
  <div ref="host" class="code-editor"></div>
</template>

<script setup>
import { ref, onMounted, onBeforeUnmount, watch } from 'vue'
import { EditorView, keymap, lineNumbers, highlightActiveLine, highlightActiveLineGutter, drawSelection } from '@codemirror/view'
import { EditorState } from '@codemirror/state'
import { defaultKeymap, history, historyKeymap, indentWithTab } from '@codemirror/commands'
import { syntaxHighlighting, HighlightStyle, bracketMatching, indentOnInput } from '@codemirror/language'
import { python } from '@codemirror/lang-python'
import { tags } from '@lezer/highlight'

const props = defineProps({
  modelValue: { type: String, default: '' },
  readonly: { type: Boolean, default: false },
})
const emit = defineEmits(['update:modelValue'])

const host = ref(null)
let view = null
let applyingExternal = false

// 与界面配色协调的浅色高亮主题
const highlight = HighlightStyle.define([
  { tag: tags.keyword, color: '#7c3aed', fontWeight: '600' },
  { tag: [tags.string, tags.special(tags.string)], color: '#0a8a5f' },
  { tag: tags.comment, color: '#94a3b8', fontStyle: 'italic' },
  { tag: tags.number, color: '#d97706' },
  { tag: [tags.function(tags.variableName), tags.function(tags.propertyName)], color: '#2563eb' },
  { tag: tags.definition(tags.variableName), color: '#1e40af' },
  { tag: tags.operator, color: '#64748b' },
  { tag: [tags.bracket, tags.paren, tags.squareBracket, tags.brace], color: '#475569' },
  { tag: tags.bool, color: '#d97706' },
  { tag: tags.className, color: '#0891b2' },
])

const editorTheme = EditorView.theme({
  '&': { fontSize: '13px', height: '100%', backgroundColor: '#fbfcfe', color: '#1e2433' },
  '.cm-scroller': { fontFamily: 'ui-monospace, SFMono-Regular, Menlo, Consolas, monospace', lineHeight: '1.6' },
  '.cm-content': { padding: '12px 0', caretColor: '#4f46e5' },
  '.cm-gutters': { backgroundColor: '#f4f6fb', color: '#a8b0c2', border: 'none', paddingRight: '6px' },
  '.cm-activeLine': { backgroundColor: 'rgba(79,70,229,.06)' },
  '.cm-activeLineGutter': { backgroundColor: 'rgba(79,70,229,.08)', color: '#4f46e5' },
  '.cm-selectionBackground, &.cm-focused .cm-selectionBackground': { backgroundColor: 'rgba(79,70,229,.18)' },
  '.cm-cursor': { borderLeftColor: '#4f46e5', borderLeftWidth: '2px' },
  '&.cm-focused': { outline: 'none' },
}, { dark: false })

function buildExtensions() {
  return [
    lineNumbers(),
    highlightActiveLineGutter(),
    highlightActiveLine(),
    drawSelection(),
    history(),
    indentOnInput(),
    bracketMatching(),
    syntaxHighlighting(highlight),
    python(),
    editorTheme,
    keymap.of([...defaultKeymap, ...historyKeymap, indentWithTab]),
    EditorView.lineWrapping,
    EditorView.editable.of(!props.readonly),
    EditorView.updateListener.of((u) => {
      if (u.docChanged && !applyingExternal) {
        emit('update:modelValue', u.state.doc.toString())
      }
    }),
  ]
}

onMounted(() => {
  view = new EditorView({
    state: EditorState.create({ doc: props.modelValue || '', extensions: buildExtensions() }),
    parent: host.value,
  })
})

watch(() => props.modelValue, (val) => {
  if (!view || applyingExternal) return
  const cur = view.state.doc.toString()
  if (val === cur) return
  applyingExternal = true
  view.dispatch({ changes: { from: 0, to: cur.length, insert: val ?? '' } })
  applyingExternal = false
})

onBeforeUnmount(() => { view?.destroy(); view = null })
</script>

<style scoped>
.code-editor { width: 100%; height: 100%; overflow: hidden; border-radius: 10px; }
.code-editor :deep(.cm-editor) { height: 100%; }
</style>

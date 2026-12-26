import { ref, reactive } from 'vue'
import { post, put, del, toast, askConfirm } from '../../api'

// 测试用例管理：批量导入、新增 / 编辑弹窗、删除
export function useEvalCases(ds) {
  const { currentDs, pickableDocs, selectDataset } = ds

  const bulkOpen = ref(false)
  const bulkText = ref('')
  const caseModal = ref(false)
  const caseForm = reactive({ id: null, query: '', doc_ids: [], expected_kw: '', note: '' })

  function openCaseModal(c = null) {
    Object.assign(caseForm, {
      id: c ? c.id : null,
      query: c ? c.query : '',
      doc_ids: c ? c.expected_docs.map(d => d.doc_id) : [],
      expected_kw: c ? (c.expected_kw || '') : '',
      note: c ? (c.note || '') : '',
    })
    caseModal.value = true
  }

  async function saveCase() {
    const body = {
      query: caseForm.query,
      expected_docs: caseForm.doc_ids.map(id => {
        const d = pickableDocs.value.find(x => x.id === id)
        return { doc_id: id, name: d ? d.filename : '' }
      }),
      expected_kw: caseForm.expected_kw,
      note: caseForm.note,
    }
    try {
      if (caseForm.id) await put(`/api/eval/cases/${caseForm.id}`, body)
      else await post(`/api/eval/datasets/${currentDs.value.id}/cases`, body)
      toast('用例已保存', 'success')
      caseModal.value = false
      await selectDataset(currentDs.value.id)
    } catch { /* api 已弹提示 */ }
  }

  async function removeCase(c) {
    if (!await askConfirm(`删除用例「${c.query}」？`, '删除用例')) return
    await del(`/api/eval/cases/${c.id}`)
    toast('已删除', 'success')
    await selectDataset(currentDs.value.id)
  }

  async function importBulk() {
    try {
      const added = await post(`/api/eval/datasets/${currentDs.value.id}/cases/bulk`, { text: bulkText.value })
      toast(`成功导入 ${added.length} 条用例`, 'success')
      bulkText.value = ''
      bulkOpen.value = false
      await selectDataset(currentDs.value.id)
    } catch { /* api 已弹提示 */ }
  }

  return { bulkOpen, bulkText, caseModal, caseForm, openCaseModal, saveCase, removeCase, importBulk }
}

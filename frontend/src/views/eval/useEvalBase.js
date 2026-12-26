import { ref, computed } from 'vue'
import { get } from '../../api'

// 评测页基础字典：知识库、向量化 / 重排接口（含各团队重排接口）、各库文档树
export function useEvalBase() {
  const kbs = ref([])
  const embProfiles = ref([])
  const rerankProfiles = ref([])
  const teamRerankGroups = ref([])
  const docTree = ref([])

  const kbById = computed(() => {
    const m = new Map()
    kbs.value.forEach(k => m.set(k.id, k))
    return m
  })

  function kbName(id) {
    if (!id) return '所有知识库'
    const k = kbs.value.find(x => x.id === id)
    return k ? k.name : `知识库 #${id}`
  }

  async function loadBase() {
    try { kbs.value = await get('/api/kbs') } catch { kbs.value = [] }
    try { embProfiles.value = await get('/api/profiles/embedding') } catch { embProfiles.value = [] }
    try { rerankProfiles.value = await get('/api/profiles/rerank') } catch { rerankProfiles.value = [] }
    try {
      const ts = await get('/api/teams')
      const items = Array.isArray(ts) ? ts : (ts?.items || [])
      const groups = await Promise.all(items.map(async t => {
        try { return { teamId: t.id, teamName: t.name, profiles: await get(`/api/teams/${t.id}/profiles/rerank`) || [] } }
        catch { return null }
      }))
      teamRerankGroups.value = groups.filter(g => g && g.profiles.length)
    } catch { teamRerankGroups.value = [] }
    try {
      const trees = await Promise.all(kbs.value.map(async k => {
        let docs = []
        try { docs = await get(`/api/kbs/${k.id}/document-list`) || [] } catch {}
        return { id: k.id, name: k.name, team_id: k.team_id || null, team_name: k.team_name || '', docs }
      }))
      docTree.value = trees
    } catch { docTree.value = [] }
  }

  return { kbs, embProfiles, rerankProfiles, teamRerankGroups, docTree, kbById, kbName, loadBase }
}

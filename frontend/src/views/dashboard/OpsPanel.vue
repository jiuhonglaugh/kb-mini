<template>
  <div class="ops-pane">
      <div class="ops-nav">
        <button v-for="s in opsSections" :key="s.key" class="ops-nav-btn" :class="{ on: opsSection === s.key }" @click="opsSection = s.key">{{ s.label }}</button>
      </div>
      <div v-if="!ops" class="loading-state"><div class="spinner"></div> 正在加载服务与任务状态…</div>
      <template v-else>
        <div class="ops-scope-tip">
          <span class="ost-dot"></span>当前统计范围：<b>{{ ops.scope_label }}</b> · 仅统计你有权限访问的 <b>{{ ops.kb_count }}</b> 个知识库<template v-if="!ops.caps.infra"> · 调度器 / 备份 / 存储等系统级信息仅系统管理员可见</template>
        </div>
        <!-- ===== 系统状态 ===== -->
        <template v-if="opsSection === 'status'">
        <div class="card health-card ops-health">
          <div class="card-title">
            <div><h3>系统状态</h3><span class="t2">你的默认接口与配置概览<template v-if="healthAt"> · 更新于 {{ healthAt }}</template></span></div>
            <button class="ghost health-refresh" :disabled="refreshing" @click="refreshHealth">
              <span class="ico" :class="{ spin: refreshing }">⟳</span> {{ refreshing ? '刷新中…' : '刷新状态' }}
            </button>
          </div>
          <div class="health-grid">
            <div class="health-item">
              <span class="dot" :class="data.health.embedding_ok ? 'on' : 'off'"></span>
              <div>
                <b>默认向量化接口</b>
                <span class="t2">{{ embDesc }}</span>
              </div>
            </div>
            <div class="health-item">
              <span class="dot" :class="data.health.qa_enabled ? 'on' : 'off'"></span>
              <div>
                <b>默认问答接口</b>
                <span class="t2">{{ qaDesc }}</span>
              </div>
            </div>
            <div class="health-item">
              <span class="dot" :class="data.health.needs_reindex_count ? 'warn' : 'on'"></span>
              <div><b>索引状态</b><span class="t2">{{ data.health.needs_reindex_count ? `${data.health.needs_reindex_count} 个库待重建` : '全部正常' }}</span></div>
            </div>
            <div class="health-item">
              <span class="dot on"></span>
              <div><b>已配置接口</b><span class="t2">向量化 {{ data.overview.embed_profile_count }} · 问答 {{ data.overview.qa_profile_count }}</span></div>
            </div>
          </div>
        </div>
        <div class="quality-tip ops-health-tip">💡 以上为当前账号的默认接口与索引状态；下方各分类的数据均按当前空间与知识库权限过滤。</div>
        <div v-if="ops.storage" class="card ops-card storage-card">
          <div class="card-title">
            <div>
              <h3>存储与容量</h3>
              <span class="t2">数据目录与磁盘占用<template v-if="ops.generated_at"> · 采集于 {{ fmtTime(ops.generated_at, 'HH:mm:ss') }}</template></span>
            </div>
          </div>
          <div class="storage-grid">
            <div class="st-item">
              <span><i class="st-dot db"></i>SQLite 数据库</span>
              <b>{{ bytesFmt(ops.storage.db_bytes) }}</b>
              <em><template v-if="ops.storage.wal_bytes">WAL {{ bytesFmt(ops.storage.wal_bytes) }}</template><template v-else>WAL 已合并</template></em>
            </div>
            <div class="st-item">
              <span><i class="st-dot up"></i>上传文件</span>
              <b>{{ bytesFmt(ops.storage.uploads_bytes) }}</b>
              <em>{{ ops.storage.uploads_files }} 个文件</em>
            </div>
            <div class="st-item">
              <span><i class="st-dot bk"></i>备份目录</span>
              <b>{{ bytesFmt(ops.storage.backups_bytes) }}</b>
              <em>{{ ops.storage.backups_files }} 个文件</em>
            </div>
            <div class="st-item">
              <span><i class="st-dot other"></i>其他</span>
              <b>{{ bytesFmt(ops.storage.other_bytes) }}</b>
              <em>系统、程序及其他文件</em>
            </div>
            <div class="st-item">
              <span><i class="st-dot free"></i>磁盘剩余</span>
              <b :class="{ bad: ops.storage.disk_used_pct >= 90 }">{{ bytesFmt(ops.storage.disk_free) }}</b>
              <em>总 {{ bytesFmt(ops.storage.disk_total) }} · 已用 {{ ops.storage.disk_used_pct }}%</em>
            </div>
          </div>
          <div class="ops-chart-row">
            <div class="ops-chart-col">
              <div class="ops-sub">容量趋势 <span class="ops-sub-hint">每日自动快照 · 最近 {{ capDays.length }} 天</span></div>
              <div ref="capLineEl" class="ops-chart"></div>
            </div>
            <div class="ops-chart-col">
              <div class="ops-sub">磁盘占用构成 <span class="ops-sub-hint">已用 {{ ops.storage.disk_used_pct }}%</span></div>
              <div class="ops-donut">
                <div ref="capPieEl" class="ops-chart"></div>
                <div v-if="ops.storage.disk_total" class="ops-donut-c"><b>{{ ops.storage.disk_used_pct }}%</b><span>磁盘已用</span></div>
              </div>
            </div>
          </div>
          <div v-if="capGrowth" class="cap-growth">
            <span class="t2">近 {{ capGrowth.days }} 天变化：</span>
            <em>数据库 <b>{{ signedBytes(capGrowth.db) }}</b></em>
            <em>上传 <b>{{ signedBytes(capGrowth.uploads) }}</b></em>
            <em>备份 <b>{{ signedBytes(capGrowth.backups) }}</b></em>
            <em>文档 <b>{{ capGrowth.docs >= 0 ? '+' : '' }}{{ capGrowth.docs }}</b></em>
            <em>磁盘已用 <b>{{ capGrowth.diskPct >= 0 ? '+' : '' }}{{ capGrowth.diskPct }}%</b></em>
          </div>
          <div class="quality-tip">💡 数据库 + 上传 + 备份 + 其他 = 磁盘已用 {{ ops.storage.disk_used_pct }}%（右图按磁盘总量折算占比，浅灰为剩余）；容量估算与保留策略见《容量基线与性能参考》；备份目录过大的可在「备份与恢复 → 备份配置」调小保留份数；趋势按天记录，打开本页也会刷新今日数据点。</div>
        </div>
        </template>

        <!-- ===== 调度与备份（仅管理员） ===== -->
        <template v-else-if="opsSection === 'run'">
        <div class="ops-top">
          <div class="card ops-card">
            <div class="card-title">
              <div>
                <h3>统一调度器</h3>
                <span class="t2">{{ ops.scheduler.engine }} · 每 {{ ops.scheduler.tick_seconds }}s 判定 · {{ ops.scheduler.workers }} 个工作线程</span>
              </div>
              <span class="ops-badge" :class="ops.scheduler.running ? 'ok' : 'off'">{{ ops.scheduler.running ? '运行中' : '未运行' }}</span>
            </div>
            <div class="ops-metrics">
              <div class="opm"><span>排队中</span><b>{{ ops.scheduler.pending }}</b></div>
              <div class="opm"><span>进行中</span><b>{{ ops.scheduler.running_jobs }}</b></div>
              <div class="opm"><span>近 24h 完成</span><b>{{ ops.scheduler.done_24h }}</b></div>
              <div class="opm" :class="{ bad: ops.scheduler.failed_24h > 0 }"><span>近 24h 失败</span><b>{{ ops.scheduler.failed_24h }}</b></div>
            </div>
            <div class="ops-sub">定时项</div>
            <div v-if="ops.scheduler.triggers.length" class="trig-list">
              <div v-for="t in ops.scheduler.triggers" :key="t.kind + '-' + t.title" class="trig-row">
                <span class="trig-dot" :class="t.enabled ? 'on' : 'off'"></span>
                <span class="trig-title">{{ t.title }}</span>
                <span class="trig-detail">{{ t.detail }}</span>
                <span class="trig-state" :class="t.enabled ? 'on' : 'off'">{{ t.enabled ? '已启用' : '未启用' }}</span>
              </div>
            </div>
            <div v-else class="empty-mini">暂无定时任务</div>
            <div class="ops-sub">最近作业</div>
            <div v-if="ops.scheduler.jobs.length" class="job-list">
              <div v-for="j in ops.scheduler.jobs" :key="j.id" class="job-row">
                <span class="job-kind">{{ j.kind_label || j.kind }}</span>
                <span class="job-title" :title="j.error || j.summary || j.title">{{ j.title }}<template v-if="j.error">：{{ j.error }}</template><template v-else-if="j.summary"> · {{ j.summary }}</template></span>
                <span class="job-state" :class="j.status">{{ jobStatusText(j.status) }}</span>
                <span class="job-time">{{ fmtTime(j.finished_at || j.started_at || j.created_at, 'MM-DD HH:mm') }}</span>
              </div>
            </div>
            <div v-else class="empty-mini">暂无调度记录（服务重启后清空，执行过的入库 / 重建 / 备份 / 清理会显示在这里）</div>
          </div>

          <div class="card ops-card">
            <div class="card-title">
              <div><h3>备份</h3><span class="t2">最近一次结果与近 7 天失败</span></div>
              <router-link to="/backup" class="more">备份与恢复 →</router-link>
            </div>
            <div class="ops-metrics">
              <div class="opm" :class="{ bad: ops.backup.last_run && ops.backup.last_run.status !== 'ok' }">
                <span>最近一次</span>
                <b>{{ ops.backup.last_run ? backupStatusText(ops.backup.last_run.status) : '—' }}</b>
              </div>
              <div class="opm">
                <span>最近成功</span>
                <b>{{ ops.backup.last_success ? fromNow(ops.backup.last_success.finished_at || ops.backup.last_success.created_at) : '暂无' }}</b>
              </div>
              <div class="opm" :class="{ bad: ops.backup.failed_7d > 0 }"><span>近 7 天失败</span><b>{{ ops.backup.failed_7d }}</b></div>
            </div>
            <div v-if="ops.backup.runs.length" class="job-list">
              <div v-for="r in ops.backup.runs" :key="r.run_id" class="job-row">
                <span class="job-kind">{{ triggerLabel(r.trigger) }}</span>
                <span class="job-title" :title="r.error || r.task_name">{{ r.task_name }}<template v-if="r.error">：{{ r.error }}</template><template v-else-if="r.targets && r.targets.length"> · {{ r.targets.join('、') }} · {{ bytesFmt(r.size) }}</template></span>
                <span class="job-state" :class="r.status === 'ok' ? 'done' : 'failed'">{{ backupStatusText(r.status) }}</span>
                <span class="job-time">{{ fmtTime(r.finished_at || r.created_at, 'MM-DD HH:mm') }}</span>
              </div>
            </div>
            <div v-else class="empty-mini">暂无备份记录</div>
          </div>
        </div>
        </template>

        <!-- ===== 延迟与性能 ===== -->
        <template v-else-if="opsSection === 'perf'">
          <div class="card ops-card mb-card">
            <div class="card-title">
              <div><h3>检索与问答耗时</h3><span class="t2">近 {{ lat.days || 7 }} 天 · 向量化 / 重排 / 模型分段统计 · 含问答内触发的检索</span></div>
              <span v-if="lat.sample" class="ops-badge ok">样本 {{ fmt(lat.sample) }}</span>
            </div>
            <div class="ops-metrics">
              <div class="opm"><span>检索 P95</span><b>{{ msFmt(lat.retrieve?.p95_ms) }}</b><em class="opm-sub">平均 {{ msFmt(lat.retrieve?.avg_ms) }} · {{ lat.retrieve?.count || 0 }} 次</em></div>
              <div class="opm"><span>重排 P95</span><b>{{ msFmt(lat.rerank?.p95_ms) }}</b><em class="opm-sub">平均 {{ msFmt(lat.rerank?.avg_ms) }} · {{ lat.rerank?.count || 0 }} 次</em></div>
              <div class="opm"><span>问答 P95</span><b>{{ msFmt(lat.ask?.p95_ms) }}</b><em class="opm-sub">平均 {{ msFmt(lat.ask?.avg_ms) }} · {{ lat.ask?.count || 0 }} 次</em></div>
              <div class="opm"><span>模型 P95</span><b>{{ msFmt(lat.ask_llm?.p95_ms) }}</b><em class="opm-sub">平均 {{ msFmt(lat.ask_llm?.avg_ms) }} · {{ lat.ask_llm?.count || 0 }} 次</em></div>
            </div>
            <div class="ops-sub">每日耗时趋势 <span class="ops-sub-hint">近 {{ lat.days || 7 }} 天 · 检索 / 问答的平均与 P95</span></div>
            <div ref="latLineEl" class="ops-chart sm"></div>
            <div class="ops-sub">分项统计</div>
            <div class="lat-table">
              <div class="lat-head"><span>指标</span><span>样本</span><span>平均</span><span>中位</span><span>P95</span><span>最大</span></div>
              <div v-for="row in latencyRows" :key="row.label" class="lat-row">
                <span class="lat-name">{{ row.label }}<em v-if="row.hint">{{ row.hint }}</em></span>
                <span>{{ row.count }}</span>
                <span>{{ msFmt(row.avg_ms) }}</span>
                <span>{{ msFmt(row.p50_ms) }}</span>
                <span :class="{ low: row.p95_ms >= 3000 }">{{ msFmt(row.p95_ms) }}</span>
                <span>{{ msFmt(row.max_ms) }}</span>
              </div>
            </div>
            <div class="ops-sub">最慢的 {{ lat.slow?.length || 0 }} 次</div>
            <div v-if="lat.slow && lat.slow.length" class="job-list">
              <div v-for="(s, i) in lat.slow" :key="i" class="job-row">
                <span class="job-kind">{{ s.action === 'ask' ? '问答' : '检索' }}</span>
                <span class="job-title" :title="s.detail">{{ s.detail }}</span>
                <span class="job-state" :class="{ failed: s.elapsed_ms >= 3000 }">{{ msFmt(s.elapsed_ms) }}</span>
                <span class="job-time">{{ fmtTime(s.created_at, 'MM-DD HH:mm:ss') }}</span>
              </div>
            </div>
            <div v-else class="empty-mini">暂无耗时记录（升级后新产生的检索 / 问答会带上耗时）</div>
            <div class="quality-tip">💡 检索 = 查询向量化 + 检索（向量/关键词）+ 重排；问答 = 检索 + 模型生成。P95 超过 3 秒会标红，优先排查外部接口（向量化 / 重排 / 模型）耗时。</div>
          </div>
        </template>

        <!-- ===== 索引新鲜度 ===== -->
        <template v-else-if="opsSection === 'fresh'">
          <div class="card ops-card mb-card">
            <div class="card-title">
              <div><h3>索引新鲜度</h3><span class="t2">知识库索引状态与文档入库情况 · 最近入库 {{ fr.last_ingest_at ? fromNow(fr.last_ingest_at) : '暂无' }}</span></div>
              <span v-if="(fr.index?.reindex_required || 0) + (fr.index?.failed || 0) + (fr.docs?.failed || 0) > 0" class="quality-warn">⚠ 有异常需处理</span>
              <span v-else class="quality-ok">✓ 索引正常</span>
            </div>
            <div class="ops-metrics">
              <div class="opm" :class="{ bad: fr.index?.reindex_required > 0 }"><span>待重建库</span><b>{{ fr.index?.reindex_required || 0 }}</b><em class="opm-sub">共 {{ fr.index?.total || 0 }} 个库</em></div>
              <div class="opm" :class="{ bad: (fr.index?.failed || 0) + (fr.docs?.failed || 0) > 0 }"><span>失败文档</span><b>{{ fr.docs?.failed || 0 }}</b><em class="opm-sub">处理中 {{ fr.docs?.pending || 0 }}</em></div>
              <div class="opm"><span>近 7 天新增文档</span><b>{{ fr.docs?.new_7d || 0 }}</b><em class="opm-sub">近 24h +{{ fr.docs?.new_24h || 0 }}</em></div>
              <div class="opm"><span>最近入库</span><b>{{ fr.last_ingest_at ? fromNow(fr.last_ingest_at) : '—' }}</b><em class="opm-sub">文档总数 {{ fr.docs?.total || 0 }}</em></div>
            </div>
            <div class="ops-chart-row">
              <div class="ops-chart-col">
                <div class="ops-sub">知识库索引状态 <span class="ops-sub-hint">共 {{ fr.index?.total || 0 }} 个库</span></div>
                <div class="ops-donut">
                  <div ref="freshKbEl" class="ops-chart"></div>
                  <div v-if="fr.index?.total" class="ops-donut-c"><b>{{ fr.index.total }}</b><span>知识库</span></div>
                </div>
              </div>
              <div class="ops-chart-col">
                <div class="ops-sub">文档处理状态 <span class="ops-sub-hint">共 {{ fr.docs?.total || 0 }} 篇文档</span></div>
                <div class="ops-donut">
                  <div ref="freshDocEl" class="ops-chart"></div>
                  <div v-if="fr.docs?.total" class="ops-donut-c"><b>{{ fr.docs.total }}</b><span>文档</span></div>
                </div>
              </div>
            </div>
            <div class="fresh-grid">
              <div>
                <div class="ops-sub">异常索引的知识库</div>
                <div v-if="fr.abnormal_kbs && fr.abnormal_kbs.length" class="job-list">
                  <div v-for="k in fr.abnormal_kbs" :key="k.id" class="job-row">
                    <span class="job-kind">{{ indexStatusText(k.index_status) }}</span>
                    <span class="job-title">{{ k.name }}</span>
                    <span class="job-state" :class="{ failed: k.index_status === 'failed' }">{{ indexStatusText(k.index_status) }}</span>
                  </div>
                </div>
                <div v-else class="empty-mini">全部知识库索引就绪</div>
                <div class="ops-sub">最久未新增文档的知识库</div>
                <div v-if="fr.stale_kbs && fr.stale_kbs.length" class="job-list">
                  <div v-for="k in fr.stale_kbs" :key="k.id" class="job-row">
                    <span class="job-title">{{ k.name }}</span>
                    <span class="job-time">{{ k.days }} 天前 · {{ fmtTime(k.last_doc_at, 'YYYY-MM-DD') }}</span>
                  </div>
                </div>
                <div v-else class="empty-mini">暂无文档</div>
              </div>
              <div>
                <div class="ops-sub">失败文档</div>
                <div v-if="fr.failed_docs && fr.failed_docs.length" class="job-list">
                  <div v-for="d in fr.failed_docs" :key="d.id" class="job-row">
                    <span class="job-title" :title="d.error">{{ d.filename }}<template v-if="d.kb_name">（{{ d.kb_name }}）</template><template v-if="d.error">：{{ d.error }}</template></span>
                    <span class="job-state failed">失败</span>
                    <span class="job-time">{{ fmtTime(d.created_at, 'MM-DD HH:mm') }}</span>
                  </div>
                </div>
                <div v-else class="empty-mini">暂无失败文档</div>
              </div>
            </div>
            <div class="quality-tip">💡 索引新鲜度看三点：有没有待重建 / 失败的库、失败文档是否堆积、哪些库长期没有新文档；失败文档可在知识库详情里重新入库。</div>
          </div>
        </template>

        <!-- ===== 安全与访问 ===== -->
        <template v-else-if="opsSection === 'security'">
          <div class="card ops-card mb-card">
            <div class="card-title">
              <div><h3>安全与访问</h3><span class="t2">近 {{ sec.days || 7 }} 天被拒绝的访问与登录失败（来自审计日志）</span></div>
              <span v-if="sec.denied_span > 0" class="quality-warn">⚠ 近 {{ sec.days }} 天拒绝 {{ sec.denied_span }} 次</span>
              <span v-else class="quality-ok">✓ 无异常访问</span>
            </div>
            <div class="ops-metrics">
              <div class="opm" :class="{ bad: sec.denied_24h > 0 }"><span>近 24h 拒绝访问</span><b>{{ sec.denied_24h || 0 }}</b><em class="opm-sub">近 {{ sec.days || 7 }} 天 {{ sec.denied_span || 0 }} 次</em></div>
              <div class="opm" :class="{ bad: sec.login_failed_24h > 0 }"><span>登录失败（24h）</span><b>{{ sec.login_failed_24h || 0 }}</b><em class="opm-sub">近 {{ sec.days || 7 }} 天 {{ sec.login_failed_span || 0 }} 次</em></div>
              <div class="opm"><span>涉及用户</span><b>{{ sec.by_user?.length || 0 }}</b><em class="opm-sub">按拒绝次数</em></div>
              <div class="opm"><span>来源 IP</span><b>{{ sec.top_ips?.length || 0 }}</b><em class="opm-sub">按拒绝次数</em></div>
            </div>
            <div class="ops-chart-row">
              <div class="ops-chart-col">
                <div class="ops-sub">每日被拒绝访问 <span class="ops-sub-hint">近 {{ sec.days || 7 }} 天</span></div>
                <div ref="secLineEl" class="ops-chart sm"></div>
              </div>
              <div class="ops-chart-col">
                <div class="ops-sub">按动作分类 <span class="ops-sub-hint">拒绝原因占比</span></div>
                <div class="ops-donut">
                  <div ref="secPieEl" class="ops-chart sm"></div>
                  <div v-if="secByActionTotal" class="ops-donut-c"><b>{{ secByActionTotal }}</b><span>被拒绝</span></div>
                </div>
              </div>
            </div>
            <div class="fresh-grid">
              <div>
                <div class="ops-sub">按用户</div>
                <div v-if="sec.by_user && sec.by_user.length" class="job-list">
                  <div v-for="u in sec.by_user" :key="'u' + u.user_id" class="job-row">
                    <span class="job-title">{{ u.username }}</span>
                    <span class="job-state failed">{{ u.count }} 次</span>
                  </div>
                </div>
                <div v-else class="empty-mini">暂无拒绝记录</div>
              </div>
              <div>
                <div class="ops-sub">按来源 IP</div>
                <div v-if="sec.top_ips && sec.top_ips.length" class="job-list">
                  <div v-for="ip in sec.top_ips" :key="'ip' + ip.ip" class="job-row">
                    <span class="job-title">{{ ip.ip }}</span>
                    <span class="job-state failed">{{ ip.count }} 次</span>
                    <span class="job-time">{{ fmtTime(ip.last_at, 'MM-DD HH:mm') }}</span>
                  </div>
                </div>
                <div v-else class="empty-mini">暂无拒绝记录</div>
              </div>
            </div>
            <div class="ops-sub">最近被拒绝的访问</div>
            <div v-if="sec.recent && sec.recent.length" class="job-list">
              <div v-for="(e, i) in sec.recent" :key="i" class="job-row">
                <span class="job-kind">{{ e.action_label }}</span>
                <span class="job-title" :title="e.detail">{{ e.username }} · {{ e.channel }} · {{ e.detail }}</span>
                <span class="job-time">{{ e.ip || '—' }}</span>
                <span class="job-time">{{ fmtTime(e.created_at, 'MM-DD HH:mm:ss') }}</span>
              </div>
            </div>
            <div v-else class="empty-mini">暂无被拒绝的访问记录</div>
            <div class="quality-tip">💡 被拒绝的访问包含越权访问（403）、未授权文档 / 知识库、无效 Token 以及登录失败；若同一 IP 短时间内大量拒绝，建议在网关或防火墙层封禁。</div>
          </div>
        </template>

        <!-- ===== 成本与用量 ===== -->
        <template v-else-if="opsSection === 'cost'">
          <div class="card ops-card mb-card">
            <div class="card-title">
              <div><h3>成本与用量</h3><span class="t2">近 {{ cost.days || 7 }} 天调用量与模型 token 用量 · token 取自模型接口返回的 usage</span></div>
            </div>
            <div class="ops-metrics cols3">
              <div class="opm"><span>问答调用</span><b>{{ fmt(cost.ask_calls || 0) }}</b><em class="opm-sub">其中 {{ cost.asks_with_usage || 0 }} 次上报 usage</em></div>
              <div class="opm"><span>检索执行</span><b>{{ fmt(cost.retrieve_calls || 0) }}</b><em class="opm-sub">含问答内触发的检索</em></div>
              <div class="opm"><span>重排调用</span><b>{{ fmt(cost.rerank_calls || 0) }}</b><em class="opm-sub">实际发起重排接口</em></div>
              <div class="opm"><span>输入 tokens</span><b>{{ fmt(cost.tokens_in || 0) }}</b><em class="opm-sub">问答 prompt</em></div>
              <div class="opm"><span>输出 tokens</span><b>{{ fmt(cost.tokens_out || 0) }}</b><em class="opm-sub">模型回复</em></div>
              <div class="opm"><span>平均每次问答</span><b>{{ fmt(cost.avg_tokens || 0) }}</b><em class="opm-sub">输入 + 输出 tokens</em></div>
            </div>
            <div class="ops-chart-row cols2">
              <div class="ops-chart-col">
                <div class="ops-sub">每日调用量 <span class="ops-sub-hint">检索 / 问答 / 重排</span></div>
                <div ref="costCallEl" class="ops-chart sm"></div>
              </div>
              <div class="ops-chart-col">
                <div class="ops-sub">每日 Token 用量 <span class="ops-sub-hint">输入 / 输出</span></div>
                <div ref="costTokEl" class="ops-chart sm"></div>
              </div>
            </div>
            <div class="ops-chart-row cols3">
              <div class="ops-chart-col wide">
                <div class="ops-sub">知识库占用量 <span class="ops-sub-hint">按知识库（个人库 + 团队知识库）调用占比</span></div>
                <div class="ops-donut">
                  <div ref="costKbEl" class="ops-chart sm"></div>
                  <div v-if="cost.calls_total" class="ops-donut-c"><b>{{ fmt(cost.calls_total) }}</b><span>总调用</span></div>
                </div>
              </div>
              <div class="ops-chart-col">
                <div class="ops-sub">按渠道分布</div>
                <div class="ops-donut">
                  <div ref="costChEl" class="ops-chart sm"></div>
                </div>
              </div>
              <div class="ops-chart-col">
                <div class="ops-sub">个人库 / 团队库</div>
                <div class="ops-donut">
                  <div ref="costTypeEl" class="ops-chart sm"></div>
                  <div v-if="cost.calls_total" class="ops-donut-c"><b>{{ costTeamPct }}</b><span>团队库占比</span></div>
                </div>
              </div>
            </div>
            <div class="ops-sub">按知识库占用量明细 <span class="ops-sub-hint">调用次数 = 检索 + 问答 · 仅统计当前空间与权限内的知识库</span></div>
            <div v-if="costByKb.length" class="cap-table kb-table">
              <div class="cap-head kb-head"><span>知识库</span><span>类型</span><span>检索</span><span>问答</span><span>重排</span><span>输入 tokens</span><span>输出 tokens</span><span>占比</span></div>
              <div v-for="k in costByKb" :key="k.kb_id" class="cap-row kb-head">
                <span class="kb-name" :title="kbLabel(k)">{{ kbLabel(k) }}</span>
                <span><em class="kb-type" :class="k.kb_type">{{ kbTypeText(k) }}</em></span>
                <span>{{ k.retrieve }}</span>
                <span>{{ k.ask }}</span>
                <span>{{ k.rerank }}</span>
                <span>{{ fmt(k.tokens_in) }}</span>
                <span>{{ fmt(k.tokens_out) }}</span>
                <span><b>{{ pctOf(k.calls, cost.calls_total) }}</b></span>
              </div>
            </div>
            <div v-else class="empty-mini">当前范围内暂无调用记录</div>
            <div class="quality-tip">💡 知识库占用量按调用次数（检索 + 问答）统计，且只包含当前统计空间内你有权限访问的知识库；token 由模型接口在响应里返回 usage 时记录（不返回时计 0，仅新产生的问答会计入）；费用请按所用模型单价 × tokens 估算。</div>
          </div>
        </template>
      </template>
  </div>
</template>

<script setup>
import { ref, computed, watch, nextTick, onBeforeUnmount } from 'vue'
import { get } from '../../api'
import { int as fmt, time as fmtTime, fromNow } from '../../utils/format'
import { authState } from '../../store'
import { scopeState } from '../../composables/useScope'
import { echarts, useEchartGroup } from '../../composables/useEcharts'

defineProps({
  // 概览数据（系统状态卡片展示默认向量化 / 问答接口与索引状态）
  data: { type: Object, default: null },
  // 系统状态最近刷新时间（HH:mm:ss，由外壳在 load 成功后写入）
  healthAt: { type: String, default: '' },
  refreshing: { type: Boolean, default: false },
  embDesc: { type: String, default: '—' },
  qaDesc: { type: String, default: '—' },
})
const emit = defineEmits(['refresh-health'])
function refreshHealth() { emit('refresh-health') }

// ---- 服务与任务数据（/api/dashboard/ops，按当前空间与知识库权限隔离）----
const ops = ref(null)
const opsLoading = ref(false)
const charts = useEchartGroup()
const isAdmin = computed(() => !!authState.user?.is_admin)

async function load() {
  opsLoading.value = true
  try {
    ops.value = await get('/api/dashboard/ops', { params: { scope: scopeState.scope || undefined } })
    await nextTick()
    renderOpsCharts()
  } catch { /* 失败原因已由 api 层统一提示 */ } finally {
    opsLoading.value = false
  }
}

// 作业状态 / 备份状态 / 触发来源 / 体积的可读文案
function jobStatusText(st) {
  return { pending: '排队中', running: '进行中', done: '已完成', failed: '失败', cancelled: '已取消' }[st] || st
}
function backupStatusText(st) {
  return { ok: '成功', failed: '失败' }[st] || st || '—'
}
function triggerLabel(t) {
  return { manual: '手动', schedule: '定时', scheduled: '定时', startup: '启动' }[t] || t || '手动'
}
function bytesFmt(n) {
  n = Number(n) || 0
  if (n < 1024) return n + ' B'
  const units = ['KB', 'MB', 'GB', 'TB']
  let v = n / 1024, i = 0
  while (v >= 1024 && i < units.length - 1) { v /= 1024; i++ }
  return (v >= 100 ? v.toFixed(0) : v.toFixed(1)) + ' ' + units[i]
}

// ---- 服务与任务 · 分类子视图 ----
// 系统级信息（调度与备份、存储与容量）仅管理员可见；其余分类按当前空间与知识库权限隔离
const opsSection = ref('status')
const infraOk = computed(() => (ops.value?.caps ? !!ops.value.caps.infra : isAdmin.value))
const opsSections = computed(() => {
  const arr = [{ key: 'status', label: '系统状态' }]
  if (infraOk.value) arr.push({ key: 'run', label: '调度与备份' })
  arr.push({ key: 'perf', label: '延迟与性能' }, { key: 'fresh', label: '索引新鲜度' })
  arr.push({ key: 'security', label: '安全与访问' }, { key: 'cost', label: '成本与用量' })
  return arr
})
watch(opsSections, (arr) => {
  if (!arr.some(s => s.key === opsSection.value)) opsSection.value = arr[0].key
})
watch(opsSection, () => { nextTick(() => renderOpsCharts()) })
const lat = computed(() => ops.value?.latency || {})
const fr = computed(() => ops.value?.freshness || {})
const sec = computed(() => ops.value?.security || {})
const cost = computed(() => ops.value?.cost || {})

function msFmt(ms) {
  const n = Number(ms) || 0
  if (!n) return '—'
  return n < 1000 ? Math.round(n) + ' ms' : (n / 1000).toFixed(2) + ' s'
}
function signedBytes(n) {
  n = Number(n) || 0
  if (!n) return '0 B'
  return (n > 0 ? '+' : '-') + bytesFmt(Math.abs(n))
}
function indexStatusText(s) {
  return { reindex_required: '待重建', reindexing: '重建中', failed: '失败', ready: '就绪' }[s] || s
}
function channelLabel(ch) {
  return { web: '网页 WEB', mcp: 'MCP 工具', rest: 'REST Token', eval: '评测' }[ch] || ch
}

const latencyRows = computed(() => {
  const l = lat.value
  if (!l || !l.retrieve) return []
  const mk = (label, s, hint) => ({ label, hint: hint || '', ...(s || { count: 0, avg_ms: 0, p50_ms: 0, p95_ms: 0, max_ms: 0 }) })
  return [
    mk('检索 · 整体', l.retrieve, '单次检索总耗时'),
    mk('检索 · 未重排', l.retrieve_plain),
    mk('检索 · 已重排', l.retrieve_rerank),
    mk('查询向量化', l.embed, 'embedding 接口'),
    mk('重排接口', l.rerank, '重排模型调用'),
    mk('问答 · 整体', l.ask, '检索 + 模型'),
    mk('问答 · 检索阶段', l.ask_retrieval),
    mk('问答 · 模型', l.ask_llm, '问答模型调用'),
  ]
})

const capDays = computed(() => ops.value?.storage?.history || [])
const capGrowth = computed(() => {
  const h = ops.value?.storage?.history || []
  if (h.length < 2) return null
  const last = h[h.length - 1]
  const base = h.length > 8 ? h[h.length - 8] : h[0]
  return {
    days: h.length > 8 ? 7 : (h.length - 1),
    db: last.db_bytes - base.db_bytes,
    uploads: last.uploads_bytes - base.uploads_bytes,
    backups: last.backups_bytes - base.backups_bytes,
    docs: last.docs_count - base.docs_count,
    diskPct: Math.round((last.disk_used_pct - base.disk_used_pct) * 10) / 10,
  }
})
const costByKb = computed(() => ops.value?.cost?.by_kb || [])
const secByActionTotal = computed(() => (sec.value.by_action || []).reduce((s, a) => s + (a.count || 0), 0))
const costTypeSplit = computed(() => {
  const pt = { personal: 0, team: 0, cross: 0 }
  costByKb.value.forEach(k => { const t = k.kb_type || 'personal'; pt[t] = (pt[t] || 0) + (k.calls || 0) })
  return pt
})
function pctOf(n, total) { return total ? (Math.round(((Number(n) || 0) / total) * 1000) / 10) + '%' : '0%' }
const costTeamPct = computed(() => pctOf(costTypeSplit.value.team, cost.value.calls_total || 0))
function kbLabel(k) {
  if (k.kb_type === 'team' && k.team_name) return `${k.kb_name}（${k.team_name}）`
  return k.kb_name
}
function kbTypeText(k) { return { personal: '个人库', team: '团队库', cross: '跨库' }[k.kb_type] || k.kb_type || '' }

// ---- 服务与任务 · 图表（配色与总览一致）----
const CH = { p: '#4f46e5', p2: '#6366f1', ok: '#12a150', warn: '#d97706', cyan: '#0891b2', purple: '#9333ea', rose: '#e11d48', gray: '#b8bfcc', text: '#5b6478', line: '#eef0f6' }
const CH_COLORS = ['#4f46e5', '#12a150', '#d97706', '#0891b2', '#9333ea', '#e11d48', '#6366f1', '#64748b']
const capLineEl = ref(null)
const capPieEl = ref(null)
const latLineEl = ref(null)
const freshKbEl = ref(null)
const freshDocEl = ref(null)
const secLineEl = ref(null)
const secPieEl = ref(null)
const costCallEl = ref(null)
const costTokEl = ref(null)
const costChEl = ref(null)
const costKbEl = ref(null)
const costTypeEl = ref(null)

function hexA(hex, a) {
  const n = parseInt(hex.slice(1), 16)
  return `rgba(${(n >> 16) & 255},${(n >> 8) & 255},${n & 255},${a})`
}
function chartTip() {
  return {
    confine: true, backgroundColor: 'rgba(255,255,255,.98)', borderColor: CH.line, borderWidth: 1,
    padding: [8, 12], extraCssText: 'box-shadow:0 8px 24px rgba(20,30,60,.16);border-radius:10px;',
    textStyle: { color: '#1e2433', fontSize: 12 },
  }
}
// 折线图（可多序列；无数据时显示占位文案）
function opsLineOption(labels, series, opts = {}) {
  const has = series.some(s => (s.data || []).some(v => Number(v) > 0))
  return {
    grid: { left: 4, right: 14, top: 28, bottom: 2, containLabel: true },
    tooltip: {
      trigger: 'axis', ...chartTip(), axisPointer: { type: 'line', lineStyle: { color: '#c7cbd8', type: 'dashed' } },
      formatter(ps) {
        if (!ps || !ps.length) return ''
        let html = `<div style="font-weight:600;margin-bottom:5px;color:#1e2433">${ps[0].axisValue || ''}</div>`
        ps.forEach(p => {
          const raw = p.value == null ? 0 : p.value
          html += `<div style="display:flex;align-items:center;gap:8px;margin:3px 0;color:#5b6478">` +
            `<span style="width:8px;height:8px;border-radius:50%;background:${p.color};flex-shrink:0"></span>` +
            `<span style="flex:1">${p.seriesName}</span>` +
            `<b style="color:#1e2433;margin-left:14px">${opts.fmt ? opts.fmt(raw) : raw}</b></div>`
        })
        return html
      },
    },
    legend: has
      ? { data: series.map(s => s.name), top: 0, right: 0, itemWidth: 10, itemHeight: 9, itemGap: 10, textStyle: { color: CH.text, fontSize: 10 } }
      : { show: false },
    xAxis: { type: 'category', data: labels, boundaryGap: false, axisLine: { lineStyle: { color: CH.line } }, axisLabel: { color: CH.text, fontSize: 10, interval: labels.length > 12 ? 1 : 0 }, axisTick: { show: false } },
    yAxis: { type: 'value', minInterval: opts.minInterval || 0, splitLine: { lineStyle: { color: CH.line, type: 'dashed' } }, axisLabel: { color: CH.text, fontSize: 10, formatter: opts.yFmt } },
    series: has ? series : [],
    graphic: has ? [] : [{ type: 'text', left: 'center', top: 'middle', style: { text: opts.empty || '暂无数据', fill: '#b8bfcc', fontSize: 12 } }],
  }
}
function opsLine(name, data, color, opts = {}) {
  const s = {
    name, type: 'line', smooth: true, symbol: 'circle', symbolSize: 5, connectNulls: true,
    data, lineStyle: { color, width: 2, type: opts.dashed ? 'dashed' : 'solid' }, itemStyle: { color },
  }
  if (opts.area !== false) {
    s.areaStyle = { color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [{ offset: 0, color: hexA(color, 0.18) }, { offset: 1, color: hexA(color, 0.01) }]) }
  }
  return s
}
// 环形占比图（超过 max 项时合并为「其他」；中心显示总量）
function opsDonut(items, opts = {}) {
  const list = (items || []).filter(i => Number(i.value) > 0).map((it, i) => ({
    name: it.name, value: Number(it.value) || 0, itemStyle: { color: it.color || CH_COLORS[i % CH_COLORS.length] },
  }))
  const total = list.reduce((s, i) => s + i.value, 0)
  if (!total) return { graphic: [{ type: 'text', left: 'center', top: 'middle', style: { text: opts.empty || '暂无数据', fill: '#b8bfcc', fontSize: 12 } }] }
  let data = list
  const max = opts.max || 8
  if (list.length > max) {
    const head = list.slice(0, max - 1)
    const rest = list.slice(max - 1).reduce((s, i) => s + i.value, 0)
    data = [...head, { name: '其他', value: rest, itemStyle: { color: CH.gray } }]
  }
  const fmtV = opts.fmt || (v => v)
  return {
    tooltip: {
      trigger: 'item', ...chartTip(),
      formatter: p => `<div style="display:flex;align-items:center;gap:6px"><span style="width:8px;height:8px;border-radius:50%;background:${p.color}"></span>${p.name}</div>` +
        `<div style="margin-top:4px"><b style="font-size:14px">${fmtV(p.value)}</b> · ${p.percent}%</div>`,
    },
    legend: { orient: 'vertical', right: 2, top: 'middle', itemWidth: 9, itemHeight: 9, itemGap: 8, textStyle: { color: CH.text, fontSize: 11 }, formatter: n => (String(n).length > 9 ? String(n).slice(0, 9) + '…' : n) },
    series: [{
      type: 'pie', radius: ['50%', '74%'], center: ['36%', '52%'], avoidLabelOverlap: true,
      itemStyle: { borderColor: '#fff', borderWidth: 2, borderRadius: 4 },
      label: { show: false }, labelLine: { show: false }, emphasis: { scale: true, scaleSize: 4 },
      data,
    }],
  }
}
function disposeOpsCharts() {
  charts.disposeAll()
}
function renderOpsCharts() {
  disposeOpsCharts()
  if (!ops.value) return
  const o = ops.value
  const mount = (key, el, opt) => charts.mount(key, el, opt)
  const msShort = v => (!v ? '0' : (v >= 1000 ? (v / 1000).toFixed(1) + 's' : Math.round(v) + 'ms'))

  // ---- 存储与容量：容量趋势折线 + 磁盘占用构成环形图 ----
  if (o.storage) {
    const hist = o.storage.history || []
    const st = o.storage
    mount('capLine', capLineEl.value, opsLineOption(hist.map(h => h.day.slice(5)), [
      opsLine('数据库', hist.map(h => h.db_bytes + h.wal_bytes), CH.p),
      opsLine('上传', hist.map(h => h.uploads_bytes), CH.ok),
      opsLine('备份', hist.map(h => h.backups_bytes), CH.purple),
    ], { yFmt: v => bytesFmt(v), fmt: v => bytesFmt(v), empty: '暂无容量快照' }))
    mount('capPie', capPieEl.value, opsDonut([
      { name: '数据库', value: (st.db_bytes || 0) + (st.wal_bytes || 0), color: CH.p },
      { name: '上传文件', value: st.uploads_bytes, color: CH.ok },
      { name: '备份目录', value: st.backups_bytes, color: CH.purple },
      { name: '其他', value: st.other_bytes, color: CH.gray },
      { name: '磁盘剩余', value: st.disk_free, color: '#dfe3ec' },
    ], { fmt: v => bytesFmt(v), max: 6 }))
  }

  // ---- 延迟与性能：每日耗时趋势折线 ----
  const lb = o.latency?.by_day || []
  mount('latLine', latLineEl.value, opsLineOption(lb.map(d => d.day.slice(5)), [
    opsLine('检索 平均', lb.map(d => d.retrieve_avg), CH.p, { area: false }),
    opsLine('检索 P95', lb.map(d => d.retrieve_p95), CH.p2, { area: false, dashed: true }),
    opsLine('问答 平均', lb.map(d => d.ask_avg), CH.ok, { area: false }),
    opsLine('问答 P95', lb.map(d => d.ask_p95), CH.warn, { area: false, dashed: true }),
  ], { yFmt: msShort, fmt: v => msFmt(v), empty: '暂无耗时记录（升级后新产生的检索 / 问答会带上耗时）' }))

  // ---- 索引新鲜度：知识库索引状态 / 文档处理状态环形图 ----
  const fi = o.freshness?.index || {}
  mount('freshKb', freshKbEl.value, opsDonut([
    { name: '就绪', value: fi.ready || 0, color: CH.ok },
    { name: '待重建', value: fi.reindex_required || 0, color: CH.warn },
    { name: '重建中', value: fi.reindexing || 0, color: CH.cyan },
    { name: '失败', value: fi.failed || 0, color: CH.rose },
  ], { max: 4, empty: '暂无知识库' }))
  const fd = o.freshness?.docs || {}
  mount('freshDoc', freshDocEl.value, opsDonut([
    { name: '已就绪', value: fd.ready || 0, color: CH.ok },
    { name: '处理中', value: fd.pending || 0, color: CH.warn },
    { name: '失败', value: fd.failed || 0, color: CH.rose },
  ], { max: 3, empty: '暂无文档' }))

  // ---- 安全与访问：每日被拒绝访问折线 + 按动作分类环形图 ----
  const sb = o.security?.by_day || []
  mount('secLine', secLineEl.value, opsLineOption(sb.map(d => d.day.slice(5)), [
    opsLine('被拒绝访问', sb.map(d => d.denied), CH.rose),
    opsLine('其中登录失败', sb.map(d => d.login_failed), CH.warn, { area: false, dashed: true }),
  ], { minInterval: 1, empty: '近 7 天暂无被拒绝访问', fmt: v => v + ' 次' }))
  const sa = o.security?.by_action || []
  mount('secPie', secPieEl.value, opsDonut(sa.map(a => ({ name: a.label, value: a.count })), {
    fmt: v => v + ' 次', max: 7, empty: '暂无拒绝记录',
  }))

  // ---- 成本与用量：每日调用量 / Token 折线 + 知识库 / 渠道 / 类型环形图 ----
  const cb = o.cost?.by_day || []
  mount('costCall', costCallEl.value, opsLineOption(cb.map(d => d.day.slice(5)), [
    opsLine('检索', cb.map(d => d.retrieve), CH.p),
    opsLine('问答', cb.map(d => d.ask), CH.ok),
    opsLine('重排', cb.map(d => d.rerank), CH.warn, { area: false, dashed: true }),
  ], { minInterval: 1, empty: '暂无调用记录', fmt: v => v + ' 次' }))
  mount('costTok', costTokEl.value, opsLineOption(cb.map(d => d.day.slice(5)), [
    opsLine('输入 tokens', cb.map(d => d.tokens_in), CH.cyan),
    opsLine('输出 tokens', cb.map(d => d.tokens_out), CH.purple),
  ], { minInterval: 1, empty: '暂无 Token 用量（模型返回 usage 时才计入）', fmt: v => fmt(v) }))
  const chs = o.cost?.by_channel || []
  mount('costCh', costChEl.value, opsDonut(chs.map(c => ({ name: channelLabel(c.channel), value: (c.retrieve || 0) + (c.ask || 0) })), {
    fmt: v => fmt(v) + ' 次', max: 6, empty: '暂无调用记录',
  }))
  const kbr = o.cost?.by_kb || []
  mount('costKb', costKbEl.value, opsDonut(kbr.map(k => ({
    name: k.kb_type === 'team' ? '团队·' + k.kb_name : (k.kb_type === 'cross' ? '跨库调用' : k.kb_name),
    value: k.calls,
  })), { fmt: v => fmt(v) + ' 次', max: 8, empty: '当前范围暂无调用' }))
  const pt = costTypeSplit.value
  mount('costType', costTypeEl.value, opsDonut([
    { name: '个人知识库', value: pt.personal || 0, color: CH.p },
    { name: '团队知识库', value: pt.team || 0, color: CH.purple },
    { name: '跨库调用', value: pt.cross || 0, color: CH.gray },
  ], { fmt: v => fmt(v) + ' 次', max: 4, empty: '当前范围暂无调用' }))
}

// 全局空间切换：按新空间重取（数据隔离：只统计当前空间与权限内的知识库）
watch(() => scopeState.scope, (s) => {
  if (s && ops.value) load()
})

onBeforeUnmount(() => charts.disposeAll())

defineExpose({ load, resize: charts.resize })
</script>

<style scoped>
/* 加载态 */
.loading-state { display: flex; align-items: center; gap: 10px; color: var(--muted); padding: 60px 0; justify-content: center; }
.spinner { width: 18px; height: 18px; border: 2px solid var(--line); border-top-color: var(--primary); border-radius: 50%; animation: spin .7s linear infinite; }
@keyframes spin { to { transform: rotate(360deg); } }

/* 卡片通用 */
.card { background: var(--card); border: 1px solid var(--line); border-radius: var(--radius); box-shadow: var(--shadow); padding: 18px 20px; }
.card-title { display: flex; justify-content: space-between; align-items: center; margin-bottom: 14px; }
.card-title h3 { font-size: 15px; }
.card-title .t2 { font-size: 12px; display: block; margin-top: 1px; }
.more { font-size: 12px; color: var(--primary); font-weight: 600; }
.quality-warn { font-size: 11px; padding: 3px 9px; border-radius: 20px; background: var(--danger-soft); color: var(--danger); font-weight: 600; }
.quality-ok { font-size: 11px; padding: 3px 9px; border-radius: 20px; background: #e8f5ee; color: var(--ok); font-weight: 600; }
.quality-tip { font-size: 11px; color: var(--muted); margin-top: 10px; line-height: 1.5; }
.empty-mini { color: var(--muted); font-size: 13px; text-align: center; padding: 30px 0; }
.mb-card { margin-bottom: 16px; }
.t2 { color: var(--muted); }

/* 健康状态 */
.health-refresh { font-size: 12px; padding: 5px 11px; display: inline-flex; align-items: center; gap: 5px; }
.health-refresh .spin { display: inline-block; animation: spin .8s linear infinite; }
.health-grid { display: grid; grid-template-columns: repeat(4, 1fr); gap: 14px; }
.health-item { display: flex; align-items: center; gap: 10px; padding: 12px 14px; background: var(--bg); border-radius: 10px; }
.health-item b { display: block; font-size: 13px; }
.health-item .t2 { font-size: 11px; }
.dot { width: 10px; height: 10px; border-radius: 50%; flex-shrink: 0; }
.dot.on { background: var(--ok); box-shadow: 0 0 0 4px rgba(18,161,80,.12); }
.dot.off { background: var(--danger); box-shadow: 0 0 0 4px rgba(229,72,77,.12); }
.dot.warn { background: var(--warn); box-shadow: 0 0 0 4px rgba(217,119,6,.12); }

/* ---- 服务与任务 ---- */
.ops-top { display: grid; grid-template-columns: 1.25fr 1fr; gap: 16px; margin-bottom: 16px; }
.ops-card { min-width: 0; }
.ops-badge { font-size: 11px; padding: 3px 9px; border-radius: 20px; font-weight: 600; }
.ops-badge.ok { background: #e8f5ee; color: var(--ok); }
.ops-badge.off { background: var(--danger-soft); color: var(--danger); }
.ops-metrics { display: grid; grid-template-columns: repeat(4, 1fr); gap: 8px; margin-bottom: 12px; }
.ops-top .ops-card:nth-child(2) .ops-metrics { grid-template-columns: repeat(3, 1fr); }
.opm { background: var(--bg); border-radius: 9px; padding: 8px 10px; }
.opm span { display: block; font-size: 11px; color: var(--muted); }
.opm b { display: block; font-size: 18px; font-weight: 700; margin-top: 2px; }
.opm.bad b { color: var(--danger); }
.ops-sub { font-size: 12px; font-weight: 600; color: var(--text-2); margin: 10px 0 6px; }
.trig-list, .job-list { display: flex; flex-direction: column; }
.trig-row { display: flex; align-items: center; gap: 8px; padding: 5px 0; border-top: 1px dashed var(--line); font-size: 12px; min-width: 0; }
.trig-dot { width: 7px; height: 7px; border-radius: 50%; flex: none; }
.trig-dot.on { background: var(--ok); }
.trig-dot.off { background: #c4c9d4; }
.trig-title { flex: none; font-weight: 600; color: var(--text); }
.trig-detail { flex: 1; min-width: 0; color: var(--muted); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.trig-state { flex: none; font-size: 11px; font-weight: 600; }
.trig-state.on { color: var(--ok); }
.trig-state.off { color: var(--muted); }
.job-row { display: flex; align-items: center; gap: 8px; padding: 4px 0; border-top: 1px dashed var(--line); font-size: 12px; min-width: 0; }
.job-kind { flex: none; padding: 0 6px; border-radius: 6px; background: var(--card); border: 1px solid var(--line); font-size: 11px; color: var(--muted); }
.job-title { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; color: var(--text-2); }
.job-state { flex: none; font-size: 11px; font-weight: 600; }
.job-state.done { color: var(--ok); }
.job-state.failed { color: var(--danger); }
.job-state.running { color: var(--primary); }
.job-state.pending, .job-state.cancelled { color: var(--muted); }
.job-time { flex: none; color: var(--muted); font-size: 11px; font-variant-numeric: tabular-nums; }
.storage-card { margin-top: 14px; }
.storage-grid { display: grid; grid-template-columns: repeat(5, 1fr); gap: 12px; margin-bottom: 12px; }
.st-item { background: var(--bg); border-radius: 10px; padding: 10px 12px; min-width: 0; }
.st-item span { display: flex; align-items: center; gap: 6px; font-size: 11px; color: var(--muted); }
.st-dot { width: 7px; height: 7px; border-radius: 50%; flex: none; }
.st-dot.db { background: var(--primary); }
.st-dot.up { background: var(--ok); }
.st-dot.bk { background: #9333ea; }
.st-dot.other { background: #b8bfcc; }
.st-dot.free { background: #dfe3ec; }
.st-item b { display: block; font-size: 18px; font-weight: 700; margin: 2px 0; }
.st-item b.bad { color: var(--danger); }
.st-item em { font-style: normal; font-size: 11px; color: var(--muted); }
.ops-health { margin-bottom: 16px; }
.ops-health-tip { margin-top: -6px; margin-bottom: 16px; }
.ops-scope-tip { display: flex; align-items: center; flex-wrap: wrap; gap: 4px; font-size: 12px; color: var(--muted); background: var(--bg); border: 1px dashed var(--line); border-radius: 9px; padding: 7px 12px; margin-bottom: 14px; }
.ops-scope-tip b { color: var(--text); font-weight: 600; }
.ost-dot { width: 7px; height: 7px; border-radius: 50%; background: var(--primary); box-shadow: 0 0 0 3px rgba(79,70,229,.14); flex: none; margin-right: 3px; }
.ops-chart-row { display: grid; grid-template-columns: 1.4fr 1fr; gap: 16px; margin: 8px 0 10px; }
.ops-chart-row.cols2 { grid-template-columns: 1fr 1fr; }
.ops-chart-row.cols3 { grid-template-columns: 1.4fr 1fr .9fr; }
.ops-chart-col { min-width: 0; }
.ops-chart { width: 100%; height: 240px; }
.ops-chart.sm { height: 210px; }
.ops-donut { position: relative; }
.ops-donut-c { position: absolute; left: 36%; top: 52%; transform: translate(-50%, -50%); text-align: center; pointer-events: none; line-height: 1.15; }
.ops-donut-c b { display: block; font-size: 17px; font-weight: 700; color: #1e2433; font-variant-numeric: tabular-nums; }
.ops-donut-c span { display: block; font-size: 11px; color: #98a1b3; margin-top: 2px; white-space: nowrap; }
.kb-name { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; color: var(--text); font-weight: 600; }
.kb-head { grid-template-columns: 1.6fr .7fr repeat(4, .7fr) .6fr .7fr; }
.kb-type { font-style: normal; font-size: 11px; padding: 1px 7px; border-radius: 8px; font-weight: 600; white-space: nowrap; }
.kb-type.personal { background: var(--primary-soft); color: var(--primary); }
.kb-type.team { background: #f3eafc; color: #9333ea; }
.kb-type.cross { background: var(--line-soft); color: var(--muted); }
.ops-nav { display: flex; flex-wrap: wrap; gap: 6px; margin-bottom: 16px; }
.ops-nav-btn { border: 1px solid var(--line); background: var(--card); color: var(--text-2); font-size: 12.5px; padding: 6px 13px; border-radius: 20px; cursor: pointer; transition: all .15s; }
.ops-nav-btn:hover { color: var(--text); border-color: var(--primary); }
.ops-nav-btn.on { background: var(--primary); border-color: var(--primary); color: #fff; font-weight: 600; }
.ops-sub-hint { font-weight: 400; color: var(--muted); font-size: 11px; margin-left: 6px; }
.opm-sub { display: block; font-style: normal; font-size: 11px; color: var(--muted); margin-top: 2px; }
.ops-metrics.cols3 { grid-template-columns: repeat(3, 1fr); }
.lat-table { display: flex; flex-direction: column; margin-bottom: 14px; overflow-x: auto; }
.lat-head, .lat-row { display: grid; grid-template-columns: 1.6fr repeat(5, .7fr); gap: 8px; align-items: center; padding: 7px 4px; font-size: 12px; }
.lat-head { color: var(--muted); font-size: 11px; border-bottom: 1px solid var(--line); }
.lat-row { border-top: 1px dashed var(--line); color: var(--text-2); font-variant-numeric: tabular-nums; }
.lat-name { display: flex; flex-direction: column; color: var(--text); font-weight: 600; }
.lat-name em { font-style: normal; font-weight: 400; font-size: 10.5px; color: var(--muted); }
.lat-row .low { color: var(--danger); font-weight: 600; }
.fresh-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 16px; }
.cap-growth { display: flex; flex-wrap: wrap; align-items: center; gap: 6px 14px; font-size: 12px; color: var(--text-2); margin-bottom: 10px; }
.cap-growth em { font-style: normal; color: var(--muted); }
.cap-growth b { color: var(--text); font-weight: 600; }
.cap-table { display: flex; flex-direction: column; margin-bottom: 6px; overflow-x: auto; }
.cap-head, .cap-row { display: grid; grid-template-columns: 1.1fr repeat(3, 1fr) .8fr .6fr .6fr; gap: 8px; padding: 5px 4px; font-size: 12px; align-items: center; }
.cap-head { color: var(--muted); font-size: 11px; border-bottom: 1px solid var(--line); }
.cap-row { border-top: 1px dashed var(--line); color: var(--text-2); font-variant-numeric: tabular-nums; }
.cap-row .bad { color: var(--danger); font-weight: 600; }
.cost-head { grid-template-columns: 1.2fr repeat(5, 1fr); }

@media (max-width: 1180px) {
  .ops-top { grid-template-columns: 1fr; }
  .storage-grid { grid-template-columns: repeat(3, 1fr); }
  .fresh-grid { grid-template-columns: 1fr; }
  .ops-chart-row, .ops-chart-row.cols2, .ops-chart-row.cols3 { grid-template-columns: 1fr; }
  .health-grid { grid-template-columns: repeat(2, 1fr); }
}
@media (max-width: 640px) {
  .storage-grid { grid-template-columns: repeat(2, 1fr); }
  .ops-metrics, .ops-metrics.cols3 { grid-template-columns: repeat(2, 1fr); }
  .lat-head, .lat-row, .cap-head, .cap-row { min-width: 480px; }
  .health-grid { grid-template-columns: 1fr; }
}
</style>

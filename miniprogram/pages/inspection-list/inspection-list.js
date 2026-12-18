// 风险巡检：巡检任务 + 巡检记录（日期筛选）
const { request } = require('../../utils/request')
const { formatTime } = require('../../utils/util')

Page({
  data: {
    tabs: [{ label: '巡检任务', value: 'task' }, { label: '巡检记录', value: 'record' }],
    activeTab: 'task',
    mine: false,
    // 任务
    tasks: [],
    taskPage: 1,
    taskTotal: 0,
    taskHasMore: true,
    // 记录
    records: [],
    recordPage: 1,
    recordTotal: 0,
    recordHasMore: true,
    startDate: '',
    endDate: '',
    checkResult: '',
    checkResults: ['全部', '正常', '异常', '存在隐患']
  },

  onLoad(options) {
    this.setData({ mine: options.mine === '1' })
  },

  onShow() {
    this.refresh()
  },

  onTabTap(e) {
    this.setData({ activeTab: e.currentTarget.dataset.value })
    this.refresh()
  },

  refresh() {
    if (this.data.activeTab === 'task') {
      this.setData({ taskPage: 1, taskHasMore: true })
      this.loadTasks(true)
    } else {
      this.setData({ recordPage: 1, recordHasMore: true })
      this.loadRecords(true)
    }
  },

  // ---------- 巡检任务 ----------
  loadTasks(reset) {
    const page = reset ? 1 : this.data.taskPage
    request(`/inspections/tasks?page=${page}&page_size=10`).then(data => {
      const items = data.items.map(t => ({
        ...t,
        planTime: formatTime(t.plan_time),
        deadline: formatTime(t.deadline)
      }))
      this.setData({
        tasks: reset ? items : this.data.tasks.concat(items),
        taskTotal: data.total,
        taskPage: page + 1,
        taskHasMore: this.data.tasks.length + items.length < data.total
      })
    }).catch(() => {})
  },

  // 待巡检任务去打卡
  goScan(e) {
    wx.navigateTo({ url: `/pages/scan/scan?task_id=${e.currentTarget.dataset.id}` })
  },

  // ---------- 巡检记录 ----------
  onStartDate(e) { this.setData({ startDate: e.detail.value, recordPage: 1, recordHasMore: true }, () => this.loadRecords(true)) },
  onEndDate(e) { this.setData({ endDate: e.detail.value, recordPage: 1, recordHasMore: true }, () => this.loadRecords(true)) },
  onResultFilter(e) {
    const idx = e.detail.value
    this.setData({
      checkResult: idx === 0 ? '' : this.data.checkResults[idx],
      recordPage: 1, recordHasMore: true
    }, () => this.loadRecords(true))
  },

  loadRecords(reset) {
    const page = reset ? 1 : this.data.recordPage
    let url = `/inspections/records?page=${page}&page_size=10`
    if (this.data.startDate) url += `&start_date=${this.data.startDate}`
    if (this.data.endDate) url += `&end_date=${this.data.endDate}`
    if (this.data.checkResult) url += `&check_result=${encodeURIComponent(this.data.checkResult)}`
    request(url).then(data => {
      const items = data.items.map(r => ({
        ...r,
        time: formatTime(r.inspect_time),
        statusClass: r.check_result === '正常' ? 'tag-green' : (r.check_result === '异常' ? 'tag-orange' : 'tag-red')
      }))
      this.setData({
        records: reset ? items : this.data.records.concat(items),
        recordTotal: data.total,
        recordPage: page + 1,
        recordHasMore: this.data.records.length + items.length < data.total
      })
    }).catch(() => {})
  },

  onReachBottom() {
    if (this.data.activeTab === 'task') {
      if (this.data.taskHasMore) this.loadTasks(false)
    } else if (this.data.recordHasMore) {
      this.loadRecords(false)
    }
  }
})

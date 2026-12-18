// 隐患排查列表：状态筛选 + 搜索
const { request } = require('../../utils/request')
const { statusClass, levelClass, formatTime, parseImages } = require('../../utils/util')

Page({
  data: {
    tabs: [
      { label: '全部', value: '' },
      { label: '待审核', value: '待审核' },
      { label: '待整改', value: '待整改' },
      { label: '整改中', value: '整改中' },
      { label: '待验收', value: '待验收' },
      { label: '已完成', value: '已完成' }
    ],
    activeTab: '',
    keyword: '',
    list: [],
    page: 1,
    total: 0,
    hasMore: true,
    mine: false,
    todo: false
  },

  onLoad(options) {
    this.setData({ mine: options.mine === '1', todo: options.todo === '1' })
  },

  onShow() {
    this.refresh()
  },

  onTabTap(e) {
    this.setData({ activeTab: e.currentTarget.dataset.value, page: 1, hasMore: true })
    this.loadList(true)
  },

  onKeywordInput(e) {
    this.setData({ keyword: e.detail.value })
  },

  onSearch() {
    this.setData({ page: 1, hasMore: true })
    this.loadList(true)
  },

  refresh() {
    this.setData({ page: 1, hasMore: true })
    this.loadList(true)
  },

  loadList(reset) {
    const page = reset ? 1 : this.data.page
    let url = `/hazards?page=${page}&page_size=10&status=${this.data.activeTab}`
    if (this.data.keyword) url += `&keyword=${encodeURIComponent(this.data.keyword)}`
    // 我的上报：按当前用户过滤
    if (this.data.mine) {
      const user = wx.getStorageSync('userInfo') || {}
      url += `&report_user_id=${user.id || 0}`
    }
    request(url).then(data => {
      const mapped = data.items.map(h => ({
        ...h,
        images: parseImages(h.images),
        statusClass: statusClass(h.status),
        riskLevelClass: levelClass(h.risk_level),
        reportTime: formatTime(h.report_time)
      }))
      this.setData({
        list: reset ? mapped : this.data.list.concat(mapped),
        total: data.total,
        page: page + 1,
        hasMore: this.data.list.length + mapped.length < data.total
      })
    }).catch(() => {})
  },

  onReachBottom() {
    if (this.data.hasMore) this.loadList(false)
  },

  goDetail(e) {
    wx.navigateTo({ url: `/pages/hazard-detail/hazard-detail?id=${e.currentTarget.dataset.id}` })
  }
})

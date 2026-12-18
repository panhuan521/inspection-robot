// 风险管控：风险点列表（按类别分组，保留 类别→风险点→危险源 从属关系）
const { request } = require('../../utils/request')
const { levelClass } = require('../../utils/util')

// 风险等级优先级（用于类别排序：高等级类别靠前）
const LEVEL_ORDER = { 红: 0, 橙: 1, 黄: 2, 蓝: 3 }

// 按类别分组（未分类归入「未分类」）
function groupByCategory(list) {
  const map = {}
  list.forEach(r => {
    const key = r.category || '未分类'
    if (!map[key]) map[key] = { category: key, items: [] }
    map[key].items.push(r)
  })
  return Object.values(map).sort((a, b) => {
    const ar = Math.min(...a.items.map(i => LEVEL_ORDER[i.risk_level] !== undefined ? LEVEL_ORDER[i.risk_level] : 9))
    const br = Math.min(...b.items.map(i => LEVEL_ORDER[i.risk_level] !== undefined ? LEVEL_ORDER[i.risk_level] : 9))
    return ar - br
  })
}

Page({
  data: {
    keyword: '',
    list: [],
    groups: [],
    page: 1,
    total: 0,
    hasMore: true
  },

  onShow() {
    this.setData({ page: 1, hasMore: true })
    this.loadList(true)
  },

  onKeywordInput(e) {
    this.setData({ keyword: e.detail.value })
  },

  onSearch() {
    this.setData({ page: 1, hasMore: true })
    this.loadList(true)
  },

  loadList(reset) {
    const page = reset ? 1 : this.data.page
    let url = `/risk-points?page=${page}&page_size=10`
    if (this.data.keyword) url += `&keyword=${encodeURIComponent(this.data.keyword)}`
    request(url).then(data => {
      const items = data.items.map(r => ({
        ...r,
        levelClass: levelClass(r.risk_level)
      }))
      const list = reset ? items : this.data.list.concat(items)
      this.setData({
        list,
        groups: groupByCategory(list),
        total: data.total,
        page: page + 1,
        hasMore: list.length < data.total
      })
    }).catch(() => {})
  },

  onReachBottom() {
    if (this.data.hasMore) this.loadList(false)
  },

  goDetail(e) {
    wx.navigateTo({ url: `/pages/risk-detail/risk-detail?id=${e.currentTarget.dataset.id}` })
  }
})

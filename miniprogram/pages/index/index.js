// 首页：顶部统计卡片 + 快捷功能区 + 更多服务
const { request } = require('../../utils/request')

Page({
  data: {
    user: null,
    stats: {
      risk_point_count: 0,
      danger_source_count: 0,
      pending_hazard_count: 0,
      my_hazard_count: 0
    },
    // 快捷功能入口
    quickActions: [
      { id: 'report', name: '随手拍', desc: '隐患上报', icon: '📷', url: '/pages/report/report' },
      { id: 'hazard', name: '隐患排查', desc: '排查治理', icon: '🔍', url: '/pages/hazard-list/hazard-list' },
      { id: 'scan', name: '巡检扫码', desc: '现场打卡', icon: '📡', url: '/pages/scan/scan' },
      { id: 'risk', name: '风险管控', desc: '风险点管理', icon: '⚠️', url: '/pages/risk-list/risk-list' }
    ],
    // 更多服务
    moreServices: [
      { id: 'inspection', name: '风险巡检', desc: '巡检清单与记录', icon: '🗒️', url: '/pages/inspection-list/inspection-list' },
      { id: 'ai', name: 'AI隐患识别', desc: '拍照智能识别', icon: '🤖', url: '/pages/ai-recognize/ai-recognize' },
      { id: 'doc', name: '标化建设', desc: '安全标准化管理', icon: '📚', url: '/pages/standardization/standardization' }
    ]
  },

  onShow() {
    const token = wx.getStorageSync('token')
    if (!token) {
      wx.reLaunch({ url: '/pages/login/login' })
      return
    }
    this.loadUser()
    this.loadStats()
  },

  // 加载用户信息
  loadUser() {
    request('/auth/me').then(user => {
      this.setData({ user })
      wx.setStorageSync('userInfo', user)
    }).catch(() => {})
  },

  // 加载顶部统计数据
  loadStats() {
    request('/dashboard/summary').then(stats => {
      this.setData({ stats })
    }).catch(() => {})
  },

  // 快捷入口点击（tabBar 页面需用 switchTab）
  onQuickTap(e) {
    const { url } = e.currentTarget.dataset
    if (!url) return
    if (url.indexOf('/pages/report/report') === 0 || url.indexOf('/pages/profile/profile') === 0) {
      wx.switchTab({ url })
    } else {
      wx.navigateTo({ url })
    }
  },

  // 更多服务点击
  onMoreTap(e) {
    const { url } = e.currentTarget.dataset
    if (url) wx.navigateTo({ url })
  }
})

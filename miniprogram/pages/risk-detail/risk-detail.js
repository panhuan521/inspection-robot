// 风险点详情：基本信息 + 危险源 + 历史隐患 + 二维码
const { request } = require('../../utils/request')
const { assetUrl, levelClass, statusClass, formatTime, parseImages } = require('../../utils/util')
const app = getApp()

Page({
  data: {
    id: 0,
    rp: null,
    qrSrc: '',
    qrLoading: false
  },

  onLoad(options) {
    this.setData({ id: options.id })
    this.loadDetail()
    this.loadQrcode()
  },

  loadDetail() {
    request(`/risk-points/${this.data.id}`).then(rp => {
      const hazards = (rp.hazards || []).map(h => ({
        ...h,
        statusClass: statusClass(h.status),
        levelClass: levelClass(h.risk_level),
        reportTime: formatTime(h.report_time),
        images: parseImages(h.images)
      }))
      const dangerSources = (rp.danger_sources || []).map(d => ({
        ...d, levelClass: levelClass(d.risk_level)
      }))
      this.setData({
        rp: { ...rp, hazards, danger_sources: dangerSources },
        levelClass: levelClass(rp.risk_level)
      })
    }).catch(() => {})
  },

  // 二维码接口需携带鉴权头，用 arraybuffer 请求转 base64 展示
  loadQrcode() {
    this.setData({ qrLoading: true })
    const token = wx.getStorageSync('token')
    wx.request({
      url: app.globalData.baseUrl + `/api/risk-points/${this.data.id}/qrcode`,
      responseType: 'arraybuffer',
      header: token ? { Authorization: 'Bearer ' + token } : {},
      success: (res) => {
        if (res.statusCode === 200) {
          const base64 = wx.arrayBufferToBase64(res.data)
          this.setData({ qrSrc: 'data:image/png;base64,' + base64 })
        }
      },
      complete: () => this.setData({ qrLoading: false })
    })
  },

  // 长按保存二维码
  onLongPressQr() {
    if (!this.data.qrSrc) return
    wx.showModal({
      title: '二维码',
      content: '长按保存二维码，用于现场张贴巡检打卡',
      showCancel: false
    })
  },

  goHazard(e) {
    wx.navigateTo({ url: `/pages/hazard-detail/hazard-detail?id=${e.currentTarget.dataset.id}` })
  }
})

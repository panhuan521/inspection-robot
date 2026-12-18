// AI隐患识别：拍照上传 → 后端识别 → 一键转隐患
const { request, upload } = require('../../utils/request')
const { assetUrl, formatTime } = require('../../utils/util')

Page({
  data: {
    imagePath: '',        // 本地临时路径
    recognizing: false,
    result: null,         // 识别结果
    records: [],          // 历史识别记录
    page: 1,
    total: 0,
    hasMore: true
  },

  onShow() {
    this.setData({ page: 1, hasMore: true })
    this.loadRecords(true)
  },

  // 拍照/选图
  onChooseImage() {
    wx.chooseMedia({
      count: 1, mediaType: ['image'], sourceType: ['camera', 'album'],
      success: (res) => {
        this.setData({ imagePath: res.tempFiles[0].tempFilePath, result: null })
      }
    })
  },

  // 开始识别
  async onRecognize() {
    const { imagePath, recognizing } = this.data
    if (!imagePath) {
      wx.showToast({ title: '请先拍照/选择图片', icon: 'none' })
      return
    }
    if (recognizing) return
    this.setData({ recognizing: true })
    wx.showLoading({ title: 'AI识别中...' })
    try {
      const data = await upload(imagePath, '/api/ai/recognize')
      wx.hideLoading()
      this.setData({ recognizing: false, result: data })
      this.setData({ page: 1, hasMore: true })
      this.loadRecords(true)
    } catch (e) {
      wx.hideLoading()
      this.setData({ recognizing: false })
    }
  },

  // 一键转为隐患上报
  onConvert() {
    const r = this.data.result
    if (!r) return
    // 通过全局缓存把当前AI识别的现场照片带入上报表单
    const app = getApp()
    if (this.data.imagePath) app.globalData.aiImagePath = this.data.imagePath
    const title = (r.description || 'AI识别隐患').slice(0, 50)
    wx.navigateTo({
      url: '/pages/hazard-edit/hazard-edit' +
        `?ai_record_id=${r.id}` +
        `&title=${encodeURIComponent(title)}` +
        `&desc=${encodeURIComponent(r.description || '')}` +
        `&type=${encodeURIComponent(r.hazard_type || '')}` +
        `&level=${encodeURIComponent(r.risk_level || '一般')}`
    })
  },

  // 历史识别记录
  loadRecords(reset) {
    const page = reset ? 1 : this.data.page
    request(`/ai/records?page=${page}&page_size=10`).then(data => {
      const items = data.items.map(r => ({
        ...r,
        time: formatTime(r.created_at),
        imgUrl: assetUrl(r.image_path)
      }))
      this.setData({
        records: reset ? items : this.data.records.concat(items),
        total: data.total,
        page: page + 1,
        hasMore: this.data.records.length + items.length < data.total
      })
    }).catch(() => {})
  },

  onReachBottom() {
    if (this.data.hasMore) this.loadRecords(false)
  }
})

// 随手拍：快捷拍照上报 + 本人历史记录
const { request, upload } = require('../../utils/request')
const { assetUrl, parseImages, statusClass, formatTime } = require('../../utils/util')

Page({
  data: {
    // 表单数据
    images: [],           // 本地临时路径
    uploadUrls: [],       // 上传后的URL
    description: '',
    hazardType: '',
    hazardTypes: [],
    riskLevel: '一般',
    riskLevels: ['重大', '较大', '一般', '低'],
    riskPointId: 0,
    riskPoints: [],
    submitting: false,
    // 历史记录
    list: [],
    page: 1,
    total: 0,
    hasMore: true
  },

  onLoad() {
    this.loadDicts()
    this.loadRiskPoints()
  },

  onShow() {
    if (wx.getStorageSync('token')) {
      this.setData({ page: 1, hasMore: true })
      this.loadList(true)
    }
  },

  // 加载隐患类型字典
  loadDicts() {
    request('/system/dicts?dict_type=hazard_type').then(items => {
      this.setData({ hazardTypes: items.map(i => i.dict_value) })
    }).catch(() => {})
  },

  // 加载风险点下拉
  loadRiskPoints() {
    request('/risk-points/all').then(items => {
      this.setData({ riskPoints: items })
    }).catch(() => {})
  },

  // ---------- 拍照 ----------
  // 直接调起相机拍照
  onCameraTap() {
    wx.chooseMedia({
      count: 3 - this.data.images.length,
      mediaType: ['image'],
      sourceType: ['camera', 'album'],
      success: (res) => {
        const imgs = res.tempFiles.map(f => f.tempFilePath)
        this.setData({ images: this.data.images.concat(imgs) })
      }
    })
  },

  onRemoveImage(e) {
    const idx = e.currentTarget.dataset.idx
    const images = this.data.images.slice()
    images.splice(idx, 1)
    this.setData({ images })
  },

  onDescInput(e) {
    this.setData({ description: e.detail.value })
  },

  onTypeChange(e) {
    this.setData({ hazardType: this.data.hazardTypes[e.detail.value] })
  },

  onLevelChange(e) {
    this.setData({ riskLevel: this.data.riskLevels[e.detail.value] })
  },

  onRiskPointChange(e) {
    const p = this.data.riskPoints[e.detail.value]
    this.setData({ riskPointId: p.id, riskPointText: p.name })
  },

  // ---------- 提交 ----------
  async onSubmit() {
    const { description, hazardType, riskPointId, images, submitting } = this.data
    if (submitting) return
    if (!hazardType) {
      wx.showToast({ title: '请选择隐患类型', icon: 'none' })
      return
    }
    if (!description.trim()) {
      wx.showToast({ title: '请填写隐患描述', icon: 'none' })
      return
    }
    if (images.length === 0) {
      wx.showToast({ title: '请先拍照/选择现场图片', icon: 'none' })
      return
    }
    this.setData({ submitting: true })
    wx.showLoading({ title: '正在提交...' })

    try {
      // 先上传图片
      const uploadUrls = []
      for (const path of images) {
        const res = await upload(path, '/api/files/image')
        uploadUrls.push(res.url)
      }
      const res = await request('/hazards', 'POST', {
        title: description.slice(0, 50),
        description,
        hazard_type: hazardType,
        risk_level: this.data.riskLevel,
        risk_point_id: riskPointId || null,
        images: uploadUrls,
        source: '随手拍'
      })
      wx.hideLoading()
      this.setData({
        images: [], uploadUrls: [], description: '',
        hazardType: '', riskPointId: 0, riskPointText: '', submitting: false
      })
      wx.showToast({ title: '上报成功', icon: 'success' })
      // 刷新历史记录
      this.setData({ page: 1, hasMore: true })
      this.loadList(true)
    } catch (e) {
      wx.hideLoading()
      this.setData({ submitting: false })
    }
  },

  // ---------- 历史记录 ----------
  loadList(reset) {
    const page = reset ? 1 : this.data.page
    request(`/hazards?page=${page}&page_size=10&source=随手拍`).then(data => {
      const items = data.items.map(h => ({
        ...h,
        images: parseImages(h.images),
        statusClass: statusClass(h.status),
        reportTime: formatTime(h.report_time)
      }))
      this.setData({
        list: reset ? items : this.data.list.concat(items),
        total: data.total,
        page: page + 1,
        hasMore: this.data.list.length + items.length < data.total
      })
    }).catch(() => {})
  },

  onReachBottom() {
    if (this.data.hasMore) this.loadList(false)
  },

  onPullDownRefresh() {
    this.setData({ page: 1, hasMore: true })
    this.loadList(true)
    wx.stopPullDownRefresh()
  },

  goDetail(e) {
    wx.navigateTo({ url: `/pages/hazard-detail/hazard-detail?id=${e.currentTarget.dataset.id}` })
  },

  // 快捷入口：从首页跳转到随手拍上报
  goEdit() {
    wx.navigateTo({ url: '/pages/hazard-edit/hazard-edit' })
  }
})

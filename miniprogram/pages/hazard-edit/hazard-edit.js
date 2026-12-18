// 隐患上报表单：支持 AI 识别结果一键预填
const { request, upload } = require('../../utils/request')

Page({
  data: {
    images: [],           // 本地临时路径
    title: '',
    description: '',
    hazardType: '',
    hazardTypes: [],
    riskLevel: '一般',
    riskLevels: ['重大', '较大', '一般', '低'],
    riskPointId: 0,
    riskPoints: [],
    aiRecordId: 0,
    submitting: false
  },

  onLoad(options) {
    // AI识别结果预填（ai-recognize 页跳转时带参）
    if (options.ai_record_id) {
      this.setData({
        aiRecordId: Number(options.ai_record_id),
        title: decodeURIComponent(options.title || ''),
        description: decodeURIComponent(options.desc || ''),
        hazardType: decodeURIComponent(options.type || ''),
        riskLevel: decodeURIComponent(options.level || '一般')
      })
      // AI识别现场照片自动带入（来自 ai-recognize 页 globalData.aiImagePath）
      const app = getApp()
      if (app.globalData.aiImagePath) {
        this.setData({ images: [app.globalData.aiImagePath] })
        app.globalData.aiImagePath = ''
      }
    }
    this.loadDicts()
    this.loadRiskPoints()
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

  // ---------- 图片 ----------
  onChooseImage() {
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

  // ---------- 表单 ----------
  onTitleInput(e) { this.setData({ title: e.detail.value }) },
  onDescInput(e) { this.setData({ description: e.detail.value }) },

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
    const { title, description, hazardType, riskPointId, images, submitting } = this.data
    if (submitting) return
    if (!hazardType) {
      wx.showToast({ title: '请选择隐患类型', icon: 'none' })
      return
    }
    if (!description.trim()) {
      wx.showToast({ title: '请填写隐患描述', icon: 'none' })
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
      await request('/hazards', 'POST', {
        title: (title || description.slice(0, 50)).slice(0, 200),
        description,
        hazard_type: hazardType,
        risk_level: this.data.riskLevel,
        risk_point_id: riskPointId || null,
        images: uploadUrls,
        source: this.data.aiRecordId ? 'AI识别' : '随手拍',
        ai_record_id: this.data.aiRecordId || null
      })
      wx.hideLoading()
      wx.showToast({ title: '上报成功', icon: 'success' })
      setTimeout(() => wx.navigateBack(), 600)
    } catch (e) {
      wx.hideLoading()
      this.setData({ submitting: false })
    }
  }
})

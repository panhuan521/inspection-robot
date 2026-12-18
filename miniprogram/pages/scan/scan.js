// 巡检扫码：扫描风险点二维码完成现场打卡
const { request } = require('../../utils/request')
const { levelClass, formatTime } = require('../../utils/util')

Page({
  data: {
    taskId: 0,
    qrContent: '',
    riskPoint: null,
    checkResult: '正常',
    checkResults: ['正常', '异常', '存在隐患'],
    description: '',
    checkResultsText: ['正常', '异常', '存在隐患'],
    checkResultIndex: 0,
    loading: false
  },

  onLoad(options) {
    if (options.task_id) {
      this.setData({ taskId: Number(options.task_id) })
      wx.setNavigationBarTitle({ title: '巡检扫码打卡' })
    }
  },

  // 调起微信扫码
  onScan() {
    wx.scanCode({
      onlyFromCamera: true,
      scanType: ['qrCode'],
      success: (res) => {
        const content = (res.result || '').trim()
        if (!content) {
          wx.showToast({ title: '未识别到二维码', icon: 'none' })
          return
        }
        this.setData({ qrContent: content })
        this.submitScan(content)
      },
      fail: () => {}
    })
  },

  // 手动输入二维码内容（备用）
  onQrInput(e) {
    this.setData({ qrContent: e.detail.value })
  },
  onManualScan() {
    const content = this.data.qrContent.trim()
    if (!content) {
      wx.showToast({ title: '请输入二维码内容', icon: 'none' })
      return
    }
    this.submitScan(content)
  },

  onResultChange(e) {
    const idx = e.detail.value
    this.setData({ checkResultIndex: idx, checkResult: this.data.checkResults[idx] })
  },
  onDescInput(e) {
    this.setData({ description: e.detail.value })
  },

  // 提交扫码打卡
  submitScan(qrContent) {
    if (this.data.loading) return
    this.setData({ loading: true })
    wx.showLoading({ title: '打卡中...' })
    request('/risk-points/scan', 'POST', {
      qr_content: qrContent,
      check_result: this.data.checkResult,
      description: this.data.description,
      task_id: this.data.taskId || null
    }).then(data => {
      wx.hideLoading()
      this.setData({ loading: false, riskPoint: data.risk_point })
      wx.showToast({ title: '巡检打卡成功', icon: 'success' })
    }).catch(() => {
      wx.hideLoading()
      this.setData({ loading: false })
    })
  },

  // 完成后返回
  onDone() {
    wx.navigateBack()
  }
})

// 隐患详情：信息 + 处理进度 + 状态操作
const { request, upload } = require('../../utils/request')
const { assetUrl, parseImages, levelClass, statusClass, formatTime } = require('../../utils/util')

Page({
  data: {
    id: 0,
    hazard: null,
    user: null,
    images: [],
    rectifyImages: [],
    processActions: { 上报: '上报', 审核: '审核', 分配: '分配整改', 整改: '整改', 验收: '验收', 驳回: '驳回' },
    // 弹窗
    showAction: false,
    actionType: '',        // audit/assign/rectify/verify
    auditPassed: true,
    remark: '',
    assignUserId: 0,
    assignUsers: [],
    rectifyMeasures: '',
    rectifyFiles: []
  },

  onLoad(options) {
    this.setData({ id: options.id, user: wx.getStorageSync('userInfo') })
    this.loadDetail()
    this.loadAssignUsers()
  },

  loadDetail() {
    request(`/hazards/${this.data.id}`).then(h => {
      const processes = (h.processes || []).map(p => ({
        ...p,
        time: formatTime(p.created_at),
        user: p.user ? p.user.real_name : ''
      })).reverse()
      const user = this.data.user || {}
      const role = user.role ? user.role.code : ''
      const isMgr = role === 'admin' || role === 'manager'
      // 巡检员：对自己上报或负责整改的隐患均可整改
      const isRectifier = h.rectify_user_id === user.id || (role === 'inspector' && h.report_user_id === user.id)
      this.setData({
        hazard: h,
        images: parseImages(h.images),
        imagesUrls: parseImages(h.images).join(','),
        rectifyImages: parseImages(h.rectify_images),
        rectifyImagesUrls: parseImages(h.rectify_images).join(','),
        processes,
        levelClass: levelClass(h.risk_level),
        statusClass: statusClass(h.status),
        // 按状态与角色计算可用操作
        showAudit: isMgr && h.status === '待审核',
        showReject: isMgr && h.status === '待审核',
        showAssign: isMgr && h.status === '待整改',
        showRectifyStart: isRectifier && h.status === '待整改',
        showRectifyFinish: isRectifier && h.status === '整改中',
        showVerify: isMgr && h.status === '待验收'
      })
    }).catch(() => {})
  },

  // 可操作的整改人列表
  loadAssignUsers() {
    request('/users?page=1&page_size=100').then(data => {
      this.setData({ assignUsers: data.items || [] })
    }).catch(() => {})
  },

  // ---------- 图片预览 ----------
  onPreview(e) {
    const { src, urls } = e.currentTarget.dataset
    wx.previewImage({ current: src, urls: urls.split(',') })
  },

  // ---------- 操作入口 ----------
  onAudit() { this.openAction('audit') },
  onAssign() { this.openAction('assign') },
  onRectifyStart() {
    wx.showModal({
      title: '开始整改',
      content: '确认开始整改该隐患？',
      success: (res) => {
        if (res.confirm) {
          request(`/hazards/${this.data.id}/rectify-start`, 'POST', {}).then(() => {
            wx.showToast({ title: '已开始整改', icon: 'success' })
            this.loadDetail()
          }).catch(() => {})
        }
      }
    })
  },
  onRectifyFinish() { this.openAction('rectify') },
  onVerify() { this.openAction('verify') },
  onReject() { this.openAction('audit', false) },

  openAction(type, auditPassed = true) {
    const titles = { audit: '审核隐患', assign: '分配整改', rectify: '提交整改完成', verify: '验收销号' }
    this.setData({
      showAction: true, actionType: type, auditPassed, remark: '',
      actionTitle: titles[type] || '操作', assignUserText: ''
    })
  },

  // 仅点击遮罩(非弹窗内容)时关闭，避免点击输入框等误关弹窗
  onCloseAction(e) {
    if (e && e.target && e.currentTarget && e.target !== e.currentTarget) return
    this.setData({ showAction: false })
  },
  onRemarkInput(e) { this.setData({ remark: e.detail.value }) },
  onMeasuresInput(e) { this.setData({ rectifyMeasures: e.detail.value }) },
  onAssignUserChange(e) {
    const users = this.data.assignUsers
    const u = users[e.detail.value]
    this.setData({ assignUserId: u.id, assignUserText: u.real_name || u.username })
  },
  onChooseRectifyImg() {
    wx.chooseMedia({
      count: 3, mediaType: ['image'], sourceType: ['camera', 'album'],
      success: (res) => {
        this.setData({ rectifyFiles: res.tempFiles.map(f => f.tempFilePath) })
      }
    })
  },

  // ---------- 提交操作 ----------
  async onActionSubmit() {
    const { actionType, id } = this.data
    wx.showLoading({ title: '提交中...' })
    try {
      if (actionType === 'audit') {
        await request(`/hazards/${id}/audit`, 'POST', { passed: this.data.auditPassed, remark: this.data.remark })
      } else if (actionType === 'assign') {
        if (!this.data.assignUserId) throw { message: '请选择整改负责人' }
        await request(`/hazards/${id}/assign`, 'POST', { rectify_user_id: this.data.assignUserId, remark: this.data.remark })
      } else if (actionType === 'rectify') {
        if (!this.data.rectifyMeasures.trim()) throw { message: '请填写整改措施' }
        const urls = []
        for (const p of this.data.rectifyFiles) {
          const r = await upload(p, '/api/files/image')
          urls.push(r.url)
        }
        await request(`/hazards/${id}/rectify-finish`, 'POST', {
          measures: this.data.rectifyMeasures,
          images: urls,
          remark: this.data.remark
        })
      } else if (actionType === 'verify') {
        await request(`/hazards/${id}/verify`, 'POST', { passed: this.data.auditPassed, remark: this.data.remark })
      }
      wx.hideLoading()
      wx.showToast({ title: '操作成功', icon: 'success' })
      this.setData({ showAction: false })
      this.loadDetail()
    } catch (e) {
      wx.hideLoading()
      wx.showToast({ title: e.message || '操作失败', icon: 'none' })
    }
  }
})

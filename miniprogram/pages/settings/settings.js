// 设置：修改密码 / 退出登录
const { request } = require('../../utils/request')

Page({
  data: {
    user: null,
    avatarChar: '',
    oldPassword: '',
    newPassword: '',
    confirmPassword: '',
    showPwdForm: false,
    submitting: false
  },

  onShow() {
    const user = wx.getStorageSync('userInfo')
    const name = (user && (user.real_name || user.username)) || ''
    this.setData({ user, avatarChar: name.slice(0, 1) || '安' })
  },

  // 展开/收起修改密码
  onTogglePwd() {
    this.setData({ showPwdForm: !this.data.showPwdForm, oldPassword: '', newPassword: '', confirmPassword: '' })
  },
  onOldInput(e) { this.setData({ oldPassword: e.detail.value }) },
  onNewInput(e) { this.setData({ newPassword: e.detail.value }) },
  onConfirmInput(e) { this.setData({ confirmPassword: e.detail.value }) },

  onSubmitPwd() {
    const { oldPassword, newPassword, confirmPassword, submitting } = this.data
    if (submitting) return
    if (!oldPassword || !newPassword) {
      wx.showToast({ title: '请填写完整', icon: 'none' })
      return
    }
    if (newPassword.length < 6) {
      wx.showToast({ title: '新密码至少6位', icon: 'none' })
      return
    }
    if (newPassword !== confirmPassword) {
      wx.showToast({ title: '两次输入的新密码不一致', icon: 'none' })
      return
    }
    this.setData({ submitting: true })
    request('/auth/password', 'PUT', {
      old_password: oldPassword,
      new_password: newPassword
    }).then(() => {
      this.setData({ submitting: false, showPwdForm: false })
      wx.showToast({ title: '密码修改成功', icon: 'success' })
    }).catch(() => this.setData({ submitting: false }))
  },

  // 清除本地缓存
  onClearCache() {
    wx.showModal({
      title: '提示',
      content: '确定清除本地缓存数据吗？',
      success: (res) => {
        if (res.confirm) {
          try { wx.clearStorageSync() } catch (e) {}
          wx.showToast({ title: '已清除', icon: 'success' })
          setTimeout(() => wx.reLaunch({ url: '/pages/login/login' }), 600)
        }
      }
    })
  },

  // 退出登录
  onLogout() {
    wx.showModal({
      title: '提示',
      content: '确定要退出登录吗？',
      success: (res) => {
        if (res.confirm) {
          wx.removeStorageSync('token')
          wx.removeStorageSync('userInfo')
          wx.reLaunch({ url: '/pages/login/login' })
        }
      }
    })
  }
})

// 登录页：账号密码登录 + 微信一键登录
const { request } = require('../../utils/request')

Page({
  data: {
    username: '',
    password: '',
    loading: false
  },

  onUsername(e) { this.setData({ username: e.detail.value }) },
  onPassword(e) { this.setData({ password: e.detail.value }) },

  // 账号密码登录
  onLogin() {
    const { username, password, loading } = this.data
    if (loading) return
    if (!username.trim() || !password) {
      wx.showToast({ title: '请输入账号和密码', icon: 'none' })
      return
    }
    this.setData({ loading: true })
    request('/auth/login', 'POST', { username: username.trim(), password })
      .then(data => {
        wx.setStorageSync('token', data.token)
        wx.setStorageSync('userInfo', data.user)
        this.setData({ loading: false })
        wx.showToast({ title: '登录成功', icon: 'success' })
        setTimeout(() => wx.reLaunch({ url: '/pages/index/index' }), 500)
      })
      .catch(() => this.setData({ loading: false }))
  },

  // 微信一键登录
  // 只提交 wx.login() 拿到的 code，openid 由后端向微信换取（不接受前端传 openid）。
  // 后端未配置 WECHAT_APPID/SECRET 时，需将 WECHAT_MOCK_LOGIN=true 才能本地联调。
  // 首次登录自动注册为普通员工账号。
  onWechatLogin() {
    wx.login({
      success(res) {
        if (res.code) {
          request('/auth/wechat-login', 'POST', { code: res.code })
            .then(data => {
              wx.setStorageSync('token', data.token)
              wx.setStorageSync('userInfo', data.user)
              wx.showToast({ title: '登录成功', icon: 'success' })
              setTimeout(() => wx.reLaunch({ url: '/pages/index/index' }), 500)
            })
            .catch(() => {})
        }
      }
    })
  }
})

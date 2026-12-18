// 巡检机器人 - 小程序全局配置
App({
  globalData: {
    // 后端服务地址（公网服务器IP；域名未备案会被403拦截，备案+HTTPS后再改回域名）
    baseUrl: 'http://127.0.0.1:8000',
    userInfo: null,
    dicts: {},      // 字典缓存 { dict_type: [{label, value}] }
    riskPoints: [], // 风险点下拉缓存
    aiImagePath: '' // AI识别图片临时路径（一键转隐患上报时携带）
  },

  onLaunch() {
    // 启动时恢复登录态
    const token = wx.getStorageSync('token')
    const userInfo = wx.getStorageSync('userInfo')
    if (token && userInfo) {
      this.globalData.userInfo = userInfo
    }
  },

  // 统一跳转登录
  toLogin() {
    wx.navigateTo({ url: '/pages/login/login' })
  }
})

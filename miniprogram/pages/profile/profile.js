// 我的：个人信息 + 功能入口
Page({
  data: {
    user: null,
    menus: [
      { id: 'myReport', name: '我的上报', icon: '📤', url: '/pages/hazard-list/hazard-list?mine=1' },
      { id: 'myInspection', name: '我的巡检', icon: '🗒️', url: '/pages/inspection-list/inspection-list?mine=1' },
      { id: 'myTodo', name: '我的待办', icon: '📌', url: '/pages/hazard-list/hazard-list?todo=1' }
    ],
    services: [
      { id: 'settings', name: '设置', icon: '⚙️', url: '/pages/settings/settings' },
      { id: 'feedback', name: '意见反馈', icon: '💬', url: '/pages/feedback/feedback' }
    ]
  },

  onShow() {
    const userInfo = wx.getStorageSync('userInfo')
    if (!wx.getStorageSync('token')) {
      wx.reLaunch({ url: '/pages/login/login' })
      return
    }
    this.setData({ user: userInfo })
  },

  onMenuTap(e) {
    const { url } = e.currentTarget.dataset
    if (url) wx.navigateTo({ url })
  },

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

// 巡检机器人 - 网络请求封装
const app = getApp()

function getBaseUrl() {
  return app.globalData.baseUrl || 'http://127.0.0.1:8000'
}

/**
 * 通用请求
 * @param {string} url      接口路径（以 / 开头）
 * @param {string} method   GET/POST/PUT/DELETE
 * @param {object} data     请求体
 */
function request(url, method = 'GET', data = {}) {
  return new Promise((resolve, reject) => {
    const token = wx.getStorageSync('token')
    wx.request({
      url: getBaseUrl() + (url.indexOf('/api') === 0 ? url : '/api' + url),
      method,
      data,
      timeout: 30000,
      header: {
        'Content-Type': 'application/json',
        ...(token ? { Authorization: 'Bearer ' + token } : {})
      },
      success(res) {
        const body = res.data || {}
        if (body.code === 0) {
          resolve(body.data)
        } else if (res.statusCode === 401) {
          wx.removeStorageSync('token')
          wx.removeStorageSync('userInfo')
          wx.showToast({ title: '登录已过期，请重新登录', icon: 'none' })
          setTimeout(() => wx.navigateTo({ url: '/pages/login/login' }), 800)
          reject(body)
        } else {
          wx.showToast({ title: body.message || '请求失败', icon: 'none' })
          reject(body)
        }
      },
      fail() {
        wx.showToast({ title: '网络异常，请检查后端服务', icon: 'none' })
        reject({ message: '网络异常' })
      }
    })
  })
}

/**
 * 上传文件（图片/文档）
 * @param {string} filePath 本地临时文件路径
 * @param {string} url      上传接口
 */
function upload(filePath, url = '/api/files/image') {
  return new Promise((resolve, reject) => {
    const token = wx.getStorageSync('token')
    wx.uploadFile({
      url: getBaseUrl() + (url.indexOf('/api') === 0 ? url : '/api' + url),
      filePath,
      name: 'file',
      header: token ? { Authorization: 'Bearer ' + token } : {},
      success(res) {
        try {
          const body = JSON.parse(res.data)
          if (body.code === 0) resolve(body.data)
          else reject(body)
        } catch (e) {
          reject({ message: '上传失败' })
        }
      },
      fail: () => reject({ message: '上传失败' })
    })
  })
}

module.exports = { request, upload, getBaseUrl }

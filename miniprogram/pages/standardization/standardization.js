// 标化建设：安全制度/规范文档/检查标准查看与下载
const { request } = require('../../utils/request')
const { assetUrl, formatTime } = require('../../utils/util')

Page({
  data: {
    categories: ['全部', '安全制度', '规范文档', '检查标准'],
    activeCategory: '全部',
    keyword: '',
    docs: []
  },

  onShow() {
    this.loadDocs()
  },

  onCategoryTap(e) {
    this.setData({ activeCategory: e.currentTarget.dataset.value })
    this.loadDocs()
  },

  onKeywordInput(e) {
    this.setData({ keyword: e.detail.value })
  },

  onSearch() {
    this.loadDocs()
  },

  loadDocs() {
    let url = '/system/docs'
    const params = []
    if (this.data.activeCategory !== '全部') params.push(`category=${encodeURIComponent(this.data.activeCategory)}`)
    if (this.data.keyword) params.push(`keyword=${encodeURIComponent(this.data.keyword)}`)
    if (params.length) url += '?' + params.join('&')
    request(url).then(items => {
      const docs = items.map(d => ({
        ...d,
        sizeText: this.formatSize(d.file_size),
        time: formatTime(d.created_at)
      }))
      this.setData({ docs })
    }).catch(() => {})
  },

  formatSize(size) {
    if (!size) return '0KB'
    if (size < 1024) return size + 'B'
    if (size < 1024 * 1024) return (size / 1024).toFixed(1) + 'KB'
    return (size / 1024 / 1024).toFixed(1) + 'MB'
  },

  // 下载并打开文档
  onDownload(e) {
    const doc = this.data.docs[e.currentTarget.dataset.idx]
    const token = wx.getStorageSync('token')
    wx.showLoading({ title: '下载中...' })
    wx.downloadFile({
      url: assetUrl(doc.file_path),
      header: token ? { Authorization: 'Bearer ' + token } : {},
      success: (res) => {
        wx.hideLoading()
        if (res.statusCode === 200) {
          // 记录下载次数
          request(`/system/docs/${doc.id}/download-count`, 'PUT', {})
          wx.openDocument({
            filePath: res.tempFilePath,
            fileType: (doc.file_type || '').replace('xls', 'xls').toLowerCase(),
            showMenu: true,
            fail: () => wx.showToast({ title: '暂不支持预览该格式', icon: 'none' })
          })
        } else {
          wx.showToast({ title: '下载失败', icon: 'none' })
        }
      },
      fail: () => {
        wx.hideLoading()
        wx.showToast({ title: '下载失败，请检查网络', icon: 'none' })
      }
    })
  }
})

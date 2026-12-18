// 意见反馈
const { request } = require('../../utils/request')

Page({
  data: {
    content: '',
    contact: '',
    submitting: false
  },

  onContentInput(e) {
    this.setData({ content: e.detail.value })
  },

  onContactInput(e) {
    this.setData({ contact: e.detail.value })
  },

  onSubmit() {
    const { content, contact, submitting } = this.data
    if (submitting) return
    if (!content.trim()) {
      wx.showToast({ title: '请填写反馈内容', icon: 'none' })
      return
    }
    this.setData({ submitting: true })
    request('/system/feedback', 'POST', {
      content: content.trim(),
      contact: contact.trim() || null
    }).then(() => {
      this.setData({ submitting: false, content: '', contact: '' })
      wx.showToast({ title: '提交成功，感谢反馈', icon: 'success' })
      setTimeout(() => wx.navigateBack(), 800)
    }).catch(() => this.setData({ submitting: false }))
  }
})

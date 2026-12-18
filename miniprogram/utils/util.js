// 巡检机器人 - 通用工具
const app = getApp()

/** 拼接静态资源完整 URL */
function assetUrl(path) {
  if (!path) return ''
  if (/^https?:\/\//.test(path)) return path
  return app.globalData.baseUrl + path
}

/** 解析后端 images 字段（JSON 数组字符串 -> 数组） */
function parseImages(str) {
  if (!str) return []
  try {
    const arr = JSON.parse(str)
    return Array.isArray(arr) ? arr : []
  } catch (e) {
    return []
  }
}

/** 日期格式化 YYYY-MM-DD HH:mm */
function formatTime(dateStr) {
  if (!dateStr) return ''
  const d = new Date(dateStr)
  if (isNaN(d.getTime())) return dateStr
  const p = (n) => (n < 10 ? '0' + n : '' + n)
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())} ${p(d.getHours())}:${p(d.getMinutes())}`
}

/** 日期 YYYY-MM-DD */
function formatDate(date) {
  const p = (n) => (n < 10 ? '0' + n : '' + n)
  return `${date.getFullYear()}-${p(date.getMonth() + 1)}-${p(date.getDate())}`
}

/** 风险等级 -> 徽标样式 */
function levelClass(level) {
  const map = {
    '重大': 'tag-red', '红': 'tag-red',
    '较大': 'tag-orange', '橙': 'tag-orange',
    '一般': 'tag-blue', '黄': 'tag-blue',
    '低': 'tag-gray', '蓝': 'tag-gray'
  }
  return map[level] || 'tag-gray'
}

/** 隐患状态 -> 徽标样式 */
function statusClass(status) {
  const map = {
    '待审核': 'tag-orange', '待整改': 'tag-orange', '整改中': 'tag-blue',
    '待验收': 'tag-blue', '已完成': 'tag-green', '已驳回': 'tag-gray'
  }
  return map[status] || 'tag-gray'
}

module.exports = { assetUrl, parseImages, formatTime, formatDate, levelClass, statusClass }

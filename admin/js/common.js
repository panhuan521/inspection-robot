/* ============================================================
 * 巡检机器人 - 管理后台公共工具（弹窗 / Toast / 分页 / 格式化）
 * 依赖: api.js
 * ============================================================ */

/* ---------- 基础工具 ---------- */
function esc(s) {
  if (s === null || s === undefined) return '';
  return String(s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
}
function fmtTime(t) {
  if (!t) return '-';
  return String(t).replace('T', ' ').slice(0, 19);
}
function fmtDate(t) {
  if (!t) return '-';
  return String(t).slice(0, 10);
}
function fileSize(n) {
  if (n === null || n === undefined) return '-';
  if (n < 1024) return n + ' B';
  if (n < 1024 * 1024) return (n / 1024).toFixed(1) + ' KB';
  return (n / 1024 / 1024).toFixed(2) + ' MB';
}
function isImageUrl(u) {
  return !!u && /\.(jpe?g|png|gif|bmp|webp)(\?|$)/i.test(u);
}

/* ---------- 状态/等级标签颜色映射 ---------- */
const STATUS_COLOR = {
  '待审核': 'orange', '待整改': 'orange', '整改中': 'blue',
  '待验收': 'purple', '已完成': 'green', '已驳回': 'red',
  '正常': 'green', '异常': 'red', '存在隐患': 'orange',
  '待巡检': 'gray', '已巡检': 'green', '超期': 'red',
  '待处理': 'orange', '已转为隐患': 'green', '已忽略': 'gray',
};
const LEVEL_COLOR = { '重大': 'red', '较大': 'orange', '一般': 'blue', '低': 'gray', '红': 'red', '橙': 'orange', '黄': 'blue', '蓝': 'gray', '绿': 'green' };

function badge(text, color) {
  const c = STATUS_COLOR[text] || LEVEL_COLOR[text] || color || 'gray';
  return `<span class="badge badge-${c}">${esc(text || '-')}</span>`;
}

/* ---------- Toast ---------- */
let toastTimer = null;
function toast(msg, type = 'success') {
  const el = document.createElement('div');
  el.className = 'toast ' + (type === 'error' ? 'error' : type === 'info' ? '' : 'success');
  el.textContent = msg;
  document.body.appendChild(el);
  if (toastTimer) clearTimeout(toastTimer);
  toastTimer = setTimeout(() => el.remove(), 2600);
}
function errToast(e) { toast(e.message || '操作失败', 'error'); }

/* ---------- 弹窗 ---------- */
function openModal(html, cls = '') {
  closeModal();
  const overlay = document.createElement('div');
  overlay.className = 'modal-overlay';
  overlay.innerHTML = `<div class="modal ${cls}">
    <div class="modal-header"><span>提示</span><span class="modal-close">&times;</span></div>
    <div class="modal-body"></div>
    <div class="modal-footer"></div>
  </div>`;
  overlay.querySelector('.modal-close').onclick = () => overlay.remove();
  overlay.addEventListener('mousedown', e => { if (e.target === overlay) overlay.remove(); });
  const body = overlay.querySelector('.modal-body');
  if (html.nodeType === 1) body.appendChild(html);
  else body.innerHTML = html;
  document.body.appendChild(overlay);
  return overlay;
}
function closeModal() {
  document.querySelectorAll('.modal-overlay').forEach(o => o.remove());
}
function confirmBox(msg, title = '确认操作') {
  return new Promise(resolve => {
    const overlay = openModal('');
    overlay.querySelector('.modal-header span').textContent = title;
    overlay.querySelector('.modal-body').innerHTML = `<p style="font-size:14px;line-height:1.8">${esc(msg)}</p>`;
    overlay.querySelector('.modal-footer').innerHTML =
      `<button class="btn" id="cf-cancel">取消</button>
       <button class="btn btn-danger" id="cf-ok">确定</button>`;
    overlay.querySelector('#cf-ok').onclick = () => { overlay.remove(); resolve(true); };
    overlay.querySelector('#cf-cancel').onclick = () => { overlay.remove(); resolve(false); };
    overlay.querySelector('.modal-close').onclick = () => { overlay.remove(); resolve(false); };
  });
}

/* ---------- 分页 ---------- */
function renderPager(container, opts) {
  const { total, page, pageSize, onChange } = opts;
  const pages = Math.max(1, Math.ceil(total / pageSize));
  let html = `<span class="page-info">共 ${total} 条 / ${pages} 页</span>`;
  html += `<button class="page-btn" data-p="${page - 1}" ${page <= 1 ? 'disabled' : ''}>上一页</button>`;
  const start = Math.max(1, Math.min(page - 2, pages - 4));
  const end = Math.min(pages, start + 4);
  for (let i = start; i <= end; i++) {
    html += `<button class="page-btn ${i === page ? 'active' : ''}" data-p="${i}">${i}</button>`;
  }
  html += `<button class="page-btn" data-p="${page + 1}" ${page >= pages ? 'disabled' : ''}>下一页</button>`;
  container.innerHTML = html;
  container.querySelectorAll('.page-btn').forEach(b => {
    if (b.disabled) return;
    b.onclick = () => { if (Number(b.dataset.p) !== page) onChange(Number(b.dataset.p)); };
  });
}

/* ---------- 工具函数: 通用列表加载 ---------- */
async function loadList(loader, render) {
  try {
    const data = await loader();
    render(data);
  } catch (e) { errToast(e); }
}

/* ---------- 图片预览 ---------- */
function openImage(url) {
  const overlay = openModal('');
  overlay.querySelector('.modal-header span').textContent = '图片预览';
  overlay.querySelector('.modal-body').innerHTML =
    `<img src="${esc(url)}" style="max-width:100%;max-height:70vh;border-radius:6px">`;
  overlay.querySelector('.modal-footer').innerHTML = '';
}

/* ---------- 通用字段渲染 ---------- */
function imagesHtml(str) {
  if (!str) return '<span style="color:#9ca3af">-</span>';
  let arr = [];
  try { arr = typeof str === 'string' ? JSON.parse(str) : str; } catch (e) { arr = []; }
  if (!arr.length) return '<span style="color:#9ca3af">-</span>';
  return `<div class="img-grid">${arr.map(u => `<img src="${esc(u)}" onclick="openImage('${esc(u)}')" style="cursor:pointer">`).join('')}</div>`;
}

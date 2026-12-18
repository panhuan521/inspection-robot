/* ============================================================
 * 巡检机器人 - 管理后台 API 封装
 * 统一响应: {code:0, message, data}; 错误: code!=0 抛异常
 * 鉴权: Authorization: Bearer <token>
 * ============================================================ */
const BASE = '/api';
const TOKEN_KEY = 'admin_token';
const USER_KEY = 'admin_user';

const Auth = {
  token: () => localStorage.getItem(TOKEN_KEY) || '',
  user: () => JSON.parse(localStorage.getItem(USER_KEY) || 'null'),
  set(data) {
    localStorage.setItem(TOKEN_KEY, data.token);
    localStorage.setItem(USER_KEY, JSON.stringify(data.user));
  },
  isLogin() { return !!this.token(); },
  role() { const u = this.user(); return u && u.role ? u.role.code : ''; },
  logout() {
    localStorage.removeItem(TOKEN_KEY);
    localStorage.removeItem(USER_KEY);
    location.href = 'login.html';
  },
  isAdmin() { return ['admin', 'manager'].includes(this.role()); },
};

async function handleResp(resp, raw) {
  if (resp.status === 401) {
    Auth.logout();
    throw new Error('登录已过期，请重新登录');
  }
  const json = await resp.json();
  if (json.code !== 0) throw new Error(json.message || '请求失败');
  return raw ? json : json.data;
}

const Api = {
  get(url, params) {
    const qs = new URLSearchParams();
    if (params) Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== null && v !== '') qs.append(k, v);
    });
    const q = qs.toString();
    return fetch(BASE + url + (q ? '?' + q : ''), { headers: { Authorization: 'Bearer ' + Auth.token() } })
      .then(r => handleResp(r));
  },
  post(url, body) {
    return fetch(BASE + url, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', Authorization: 'Bearer ' + Auth.token() },
      body: JSON.stringify(body || {}),
    }).then(r => handleResp(r));
  },
  put(url, body) {
    return fetch(BASE + url, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json', Authorization: 'Bearer ' + Auth.token() },
      body: JSON.stringify(body || {}),
    }).then(r => handleResp(r));
  },
  del(url) {
    return fetch(BASE + url, { method: 'DELETE', headers: { Authorization: 'Bearer ' + Auth.token() } })
      .then(r => handleResp(r));
  },
  upload(url, formData) {
    return fetch(BASE + url, { method: 'POST', headers: { Authorization: 'Bearer ' + Auth.token() }, body: formData })
      .then(r => handleResp(r));
  },
  /* 下载/预览二进制资源（二维码图片、Excel报表），返回 blob URL */
  async blob(url) {
    const resp = await fetch(BASE + url, { headers: { Authorization: 'Bearer ' + Auth.token() } });
    if (!resp.ok) {
      if (resp.status === 401) return Auth.logout();
      const json = await resp.json().catch(() => ({}));
      throw new Error((json && json.message) || '资源获取失败');
    }
    return URL.createObjectURL(await resp.blob());
  },
};

# -*- coding: utf-8 -*-
"""
微信小程序登录: code -> openid

安全约束: openid 只能由服务端向微信换取，绝不接受客户端直传，
         否则任何人都能伪造 openid 登录他人账号或凭空注册。

三种运行形态（由 app/config.py 决定）:
  1. 配齐 WECHAT_APPID + WECHAT_SECRET -> 调用微信 jscode2session（生产）
  2. 未配齐但 WECHAT_MOCK_LOGIN=true   -> 由 code 派生稳定的模拟 openid（仅本地联调）
  3. 其余情况                          -> 抛 WechatLoginError，接口返回 400
"""
import hashlib

import requests

from app.config import settings


class WechatLoginError(Exception):
    """微信登录失败: 配置缺失 / code 无效 / 微信接口报错"""


def _mock_openid(code: str) -> str:
    """由 code 派生稳定 openid（同一 code 恒定同一账号），不回显原始 code"""
    return "mock_" + hashlib.sha256(code.encode("utf-8")).hexdigest()[:24]


def _remote_openid(code: str) -> str:
    """调用微信 jscode2session 换取 openid"""
    try:
        resp = requests.get(
            settings.WECHAT_CODE2SESSION_URL,
            params={
                "appid": settings.WECHAT_APPID,
                "secret": settings.WECHAT_SECRET,
                "js_code": code,
                "grant_type": "authorization_code",
            },
            timeout=10,
        )
        resp.raise_for_status()
        data = resp.json()
    except (requests.RequestException, ValueError) as e:
        raise WechatLoginError(f"微信登录服务调用失败: {e}") from e

    # 微信失败时返回 HTTP 200 + errcode，如 40029 code 无效、45011 频率限制
    if data.get("errcode"):
        raise WechatLoginError(f"微信登录失败({data.get('errcode')}): {data.get('errmsg') or '未知错误'}")
    openid = data.get("openid")
    if not openid:
        raise WechatLoginError("微信未返回 openid")
    return openid


def code2openid(code: str) -> str:
    """把小程序 wx.login() 得到的 code 换成 openid，失败抛 WechatLoginError"""
    if not code or not code.strip():
        raise WechatLoginError("缺少微信登录 code")
    code = code.strip()

    if settings.WECHAT_APPID and settings.WECHAT_SECRET:
        return _remote_openid(code)
    if settings.WECHAT_MOCK_LOGIN:
        return _mock_openid(code)
    raise WechatLoginError("服务端未配置 WECHAT_APPID/WECHAT_SECRET，微信登录不可用，请使用账号密码登录")

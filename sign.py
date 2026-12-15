#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
鸣潮（库街区）每日自动签到脚本 —— GitHub Actions 适配版
接口来自社区开源项目 Night-stars-1/Kuro-Sign（GPL-2.0），gameId=3 为鸣潮。
仅使用 Python 标准库，无需安装第三方依赖。

配置读取优先级：
  1. 环境变量 KURO_TOKEN / KURO_SOURCE / PUSHPLUS_TOKEN（GitHub Actions 从 Secrets 注入）
  2. 同目录 config.json（本地调试用）

微信通知：
  检测到 token 失效或其他失败时，通过 PushPlus 推送微信（channel=wechat）。
  未配置 PUSHPLUS_TOKEN 时静默跳过，不影响签到主流程。
  成功时不推送，避免每天打扰。

用法：
    # 云端：由 workflow 注入 KURO_TOKEN，直接 python sign.py
    # 本地：python sign.py（读 config.json）
"""
import json
import os
import random
import string
import sys
import urllib.request
import urllib.error
import urllib.parse
from datetime import datetime

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CONFIG_PATH = os.path.join(BASE_DIR, "config.json")
LOG_PATH = os.path.join(BASE_DIR, "sign.log")

API_ROLE_LIST = "https://api.kurobbs.com/gamer/role/list"
API_SIGN = "https://api.kurobbs.com/encourage/signIn/v2"
PUSHPLUS_API = "https://www.pushplus.plus/send"
GAME_ID = 3  # 鸣潮

HEADERS = {
    "User-Agent": "okhttp/3.11.0",
    "Content-Type": "application/x-www-form-urlencoded",
    "devCode": "".join(random.choice(string.ascii_letters) for _ in range(40)),
    "source": "android",
    "version": "2.2.5",
    "versionCode": "2250",
}


def log(msg):
    line = "[{}] {}".format(datetime.now().strftime("%Y-%m-%d %H:%M:%S"), msg)
    print(line, flush=True)
    try:
        with open(LOG_PATH, "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except Exception:
        pass


def notify(title, content, template="html"):
    """通过 PushPlus 推送微信通知。未配置 PUSHPLUS_TOKEN 时静默跳过。

    推送失败不会影响签到流程，仅写日志。
    """
    push_token = str(os.environ.get("PUSHPLUS_TOKEN") or "").strip()
    if not push_token:
        log("未配置 PUSHPLUS_TOKEN，跳过微信推送。")
        return False
    payload = {
        "token": push_token,
        "title": title,
        "content": content,
        "template": template,
        "channel": "wechat",
    }
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(
        PUSHPLUS_API,
        data=body,
        headers={"Content-Type": "application/json; charset=utf-8"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            result = json.loads(resp.read().decode("utf-8", errors="replace"))
        if result.get("code") == 200:
            log("微信推送已提交。")
            return True
        log("微信推送失败: code={} msg={}".format(result.get("code"), result.get("msg")))
    except Exception as e:
        log("微信推送异常: {}".format(e))
    return False


def notify_token_invalid(code, msg, source):
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    content = (
        "鸣潮每日签到未能完成，库街区返回 <b>Token 已失效</b>。<br>"
        "时间：{}<br>"
        "来源：{}<br>"
        "接口返回：code={} msg={}<br><br>"
        "<b>处理办法</b>：重新获取 ey 开头的 token，"
        "更新 GitHub 仓库 Secrets 中的 KURO_TOKEN"
        "（KURO_SOURCE 保持 {}），再到 Actions 页手动 Run 一次验证。"
    ).format(now, source, code, msg, source)
    notify("鸣潮签到：Token 已失效，请更换", content)


def post(url, data, token, source, timeout=20):
    headers = dict(HEADERS)
    headers["token"] = token
    if source in ("android", "h5"):
        headers["source"] = source
    body = urllib.parse.urlencode(data).encode("utf-8")
    req = urllib.request.Request(url, data=body, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            text = resp.read().decode("utf-8", errors="replace")
        return json.loads(text)
    except urllib.error.HTTPError as e:
        detail = e.read().decode("utf-8", errors="replace")[:300]
        raise RuntimeError("HTTP {}: {}".format(e.code, detail))
    except urllib.error.URLError as e:
        raise RuntimeError("网络错误: {}".format(e.reason))
    except json.JSONDecodeError:
        raise RuntimeError("响应不是合法 JSON")


def classify(code, msg):
    m = str(msg or "")
    if code in (10001, 10002, 10003, 220) or "token" in m.lower() or "登录" in m or "过期" in m:
        return "TOKEN_INVALID"
    if "已签" in m or "重复" in m:
        return "ALREADY_SIGNED"
    if "风控" in m or "频繁" in m or "过快" in m:
        return "RISK_CONTROL"
    return "OTHER"


def load_config():
    # 优先读环境变量（云端 Secrets）
    env_token = str(os.environ.get("KURO_TOKEN") or "").strip()
    env_source = str(os.environ.get("KURO_SOURCE") or "android").strip()
    if env_token:
        if env_source not in ("android", "h5"):
            env_source = "android"
        return env_token, env_source

    # 回退：本地 config.json
    if not os.path.exists(CONFIG_PATH):
        raise RuntimeError("缺少配置：请设置环境变量 KURO_TOKEN，或提供同目录 config.json")
    with open(CONFIG_PATH, "r", encoding="utf-8") as f:
        cfg = json.load(f)
    token = str(cfg.get("token") or "").strip()
    source = str(cfg.get("source") or "android").strip()
    if source not in ("android", "h5"):
        source = "android"
    return token, source


def main():
    token, source = load_config()
    if not token or "ey开头" in token or token.startswith("请粘贴"):
        msg = "尚未填写有效 Token，跳过签到。云端请在仓库 Secrets 设置 KURO_TOKEN（ey 开头）；本地请写入 config.json。"
        log(msg)
        notify("鸣潮签到未执行：缺少 Token", msg)
        return 2

    results = []

    # 1) 获取该账号已绑定的游戏角色列表
    try:
        res = post(API_ROLE_LIST, {"gameId": GAME_ID}, token, source)
    except Exception as e:
        detail = "获取角色列表失败: " + str(e)
        log(detail)
        notify("鸣潮签到失败：接口异常", detail)
        return 1
    if res.get("code") != 200:
        kind = classify(res.get("code"), res.get("msg"))
        detail = "获取角色列表失败: code={} msg={} -> {}".format(res.get("code"), res.get("msg"), kind)
        log(detail)
        if kind == "TOKEN_INVALID":
            notify_token_invalid(res.get("code"), res.get("msg"), source)
            return 3
        notify("鸣潮签到失败", detail)
        return 1

    roles = [r for r in (res.get("data") or []) if int(r.get("gameId", 0)) == GAME_ID]
    if not roles:
        msg = "该账号下没有鸣潮角色，请确认已在库街区 APP 绑定游戏角色。"
        log(msg)
        notify("鸣潮签到失败：无游戏角色", msg)
        return 4

    month = datetime.now().strftime("%m")
    for role in roles:
        server_id = role.get("serverId")
        role_id = role.get("roleId")
        server_name = role.get("serverName", "未知服务器")
        sign_data = {
            "gameId": GAME_ID,
            "serverId": server_id,
            "roleId": role_id,
            "userId": role_id,
            "reqMonth": month,
        }
        try:
            sign_res = post(API_SIGN, sign_data, token, source)
            code = sign_res.get("code")
            msg = sign_res.get("msg")
            kind = classify(code, msg)
            if code == 200:
                log("[{}] 签到成功: {}".format(server_name, msg))
                results.append("success")
            elif kind == "ALREADY_SIGNED":
                log("[{}] 今日已签到，无需重复".format(server_name))
                results.append("already")
            elif kind == "TOKEN_INVALID":
                log("[{}] Token 已失效，请重新抓包更新 (code={} msg={})".format(server_name, code, msg))
                notify_token_invalid(code, msg, source)
                results.append("token_invalid")
            else:
                log("[{}] 签到未成功: code={} msg={}".format(server_name, code, msg))
                results.append("fail")
        except Exception as e:
            log("[{}] 签到请求失败: {}".format(server_name, e))
            results.append("fail")

    if "token_invalid" in results:
        log("结论: Token 失效，签到未完成。")
        return 3
    if "success" in results or "already" in results:
        log("结论: 签到流程结束（成功或今日已完成）。")
        return 0
    log("结论: 签到失败，请查看上方日志。")
    notify("鸣潮签到失败", "所有角色签到均未成功，请查看 Actions 日志。")
    return 1


if __name__ == "__main__":
    sys.exit(main())

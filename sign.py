#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
鸣潮（库街区）每日自动签到脚本 —— GitHub Actions 适配版
接口来自社区开源项目 Night-stars-1/Kuro-Sign（GPL-2.0），gameId=3 为鸣潮。
仅使用 Python 标准库，无需安装第三方依赖。

配置读取优先级：
  1. 环境变量 KURO_TOKEN / KURO_SOURCE（GitHub Actions 从 Secrets 注入）
  2. 同目录 config.json（本地调试用）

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
    if code in (10001, 10002, 10003) or "token" in m.lower() or "登录" in m or "过期" in m:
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
        log("尚未填写有效 Token，跳过签到。云端请在仓库 Secrets 设置 KURO_TOKEN（ey 开头）；本地请写入 config.json。")
        return 2

    results = []

    # 1) 获取该账号已绑定的游戏角色列表
    try:
        res = post(API_ROLE_LIST, {"gameId": GAME_ID}, token, source)
    except Exception as e:
        log("获取角色列表失败: " + str(e))
        return 1
    if res.get("code") != 200:
        kind = classify(res.get("code"), res.get("msg"))
        log("获取角色列表失败: code={} msg={} -> {}".format(res.get("code"), res.get("msg"), kind))
        return 3 if kind == "TOKEN_INVALID" else 1

    roles = [r for r in (res.get("data") or []) if int(r.get("gameId", 0)) == GAME_ID]
    if not roles:
        log("该账号下没有鸣潮角色，请确认已在库街区 APP 绑定游戏角色。")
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
    return 1


if __name__ == "__main__":
    sys.exit(main())

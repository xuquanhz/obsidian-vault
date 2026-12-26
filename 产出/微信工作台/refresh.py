# -*- coding: utf-8 -*-
"""
微信工作台 · 一键刷新脚本
用法： python refresh.py            # 刷新当天
       python refresh.py 2026-12-23 # 指定日期
数据来源：wxkit 只读导出（本机微信 4.x）
"""
import json, io, os, sys, datetime, subprocess

WXKIT = os.path.join(os.environ["LOCALAPPDATA"], "Programs", "wxkit", "wxkit.exe")
DATA_DIR = r"D:\我的资料库\xwechat_files"
WXID = "wxid_vc5mh0qntu3421_5de6"
OUT_DIR = os.path.dirname(os.path.abspath(__file__))
TZ = "+08:00"

def run_json(args):
    cmd = [WXKIT, "--wechat-data-dir", DATA_DIR, "--wxid", WXID, "--no-interactive", "--json"] + args
    r = subprocess.run(cmd, capture_output=True, timeout=300)
    out = r.stdout.decode("utf-8", "replace").strip()
    return json.loads(out) if out else None

def main():
    day = sys.argv[1] if len(sys.argv) > 1 else datetime.date.today().isoformat()
    # 索引若过期，先增量同步（抓不到当天新消息时才需要；失败不阻断）
    since, until = f"{day} 00:00:00", f"{day} 23:59:59"
    raw = run_json(["new-messages", "--since", since, "--until", until, "--tz", TZ,
                    "--limit-chats", "100", "--messages-per-chat", "100", "--max-bytes", "8000000", "--raw"])
    stats = run_json(["stats", "--since", day, "--until", day, "--tz", TZ, "--top", "10"])
    unread = run_json(["unread"])
    exf = run_json(["extras", "files", "--since", day, "--until", day])
    exm = run_json(["extras", "money", "--since", day, "--until", day])

    # 复用上一次的分类规则（未出现的新会话默认 other）
    prev_path = os.path.join(OUT_DIR, "data.js")
    sig_map = {}
    prev_todos, prev_events = [], []
    # 优先读 data.js；若不存在则从 index.html 内嵌数据里取
    prev_text = ""
    if os.path.exists(prev_path):
        prev_text = io.open(prev_path, encoding="utf-8").read()
    else:
        ip = os.path.join(OUT_DIR, "index.html")
        if os.path.exists(ip):
            ht = io.open(ip, encoding="utf-8").read()
            k = ht.find("window.__WB_DATA__ = ")
            if k >= 0:
                prev_text = ht[k:ht.find("</script>", k)]
    if prev_text:
        try:
            prev = json.loads(prev_text.split("=", 1)[1].strip().rstrip(";"))
            sig_map = {c["name"]: c["signal"] for c in prev.get("chats", [])}
            prev_todos = prev.get("todos") or []
            prev_events = prev.get("events") or []
        except Exception:
            pass

    chats = raw["chats"]
    for c in chats:
        c["signal"] = sig_map.get(c["display_name"], "other")

    from collections import Counter
    sc = Counter(c["signal"] for c in chats)
    tz = datetime.timezone(datetime.timedelta(hours=8))
    now = datetime.datetime.now(tz)
    data = {
        "meta": {"title": "许泉 · 微信工作台", "owner": "许泉（滨江交投科创中心）",
                 "generated_at": now.strftime("%Y-%m-%d %H:%M"), "date": day,
                 "window": f"{day} 00:00 ~ 23:59 ({TZ})", "source": "wxkit 只读导出 · 本机微信 4.x",
                 "wxid": WXID, "data_dir": DATA_DIR,
                 "checks": {"has_more": raw.get("has_more"), "skipped_shards": len(raw.get("skipped_shards") or []),
                            "decode_error_count": raw.get("decode_error_count"), "messages_truncated": raw.get("messages_truncated")}},
        "overview": {"chats": len(chats), "messages": sum(c["message_count"] for c in chats),
                     "unread_chats": unread.get("total_unread_chats", 0), "unread_messages": unread.get("total_unread_messages", 0),
                     "sent": stats.get("sent_messages", 0), "received": stats.get("received_messages", 0),
                     "work_chats": sc.get("work", 0), "life_chats": sc.get("life", 0), "ad_chats": sc.get("ad", 0), "sys_chats": sc.get("sys", 0),
                     "work_msgs": sum(c["message_count"] for c in chats if c["signal"] == "work"),
                     "life_msgs": sum(c["message_count"] for c in chats if c["signal"] == "life"),
                     "ad_msgs": sum(c["message_count"] for c in chats if c["signal"] == "ad"),
                     "sys_msgs": sum(c["message_count"] for c in chats if c["signal"] == "sys"),
                     "by_type": stats.get("by_type", {}), "by_hour": stats.get("by_hour", []),
                     "top_chats": [{"name": t["display_name"], "count": t["count"], "sent": t["sent_count"], "recv": t["received_count"]} for t in stats.get("top_chats", [])[:8]],
                     "files_today": {"count": exf.get("count", 0), "received": exf.get("received", 0), "sent": exf.get("sent", 0),
                                     "total_bytes": exf.get("known_total_bytes", 0),
                                     "items": [{"name": x.get("title", ""), "chat": x.get("chat_name", ""),
                                                "sender": x.get("sender_name", ""), "ext": x.get("fileext", ""),
                                                "bytes": x.get("total_bytes", 0),
                                                "time": datetime.datetime.fromtimestamp(x.get("create_time", 0), tz).strftime("%H:%M")}
                                               for x in (exf.get("details") or []) if not x.get("is_self")]},
                     "money_today": {"count": exm.get("count", 0)}},
        "todos": prev_todos, "events": prev_events,
        "chats": [{"name": c["display_name"], "username": c["username"], "kind": c["kind"], "is_group": c["is_group"],
                   "msgs": c["message_count"], "unread": c["unread_count"], "signal": c["signal"],
                   "last": datetime.datetime.fromtimestamp(c["last_timestamp"], tz).strftime("%H:%M"),
                   "preview": (str(c["messages"][-1].get("content") or "")[:80].replace("\n", " ") if c["messages"] else "")}
                  for c in sorted(chats, key=lambda x: -x["message_count"])],
        "people": [],
        "rules": {"todo_rule": "被@我 / 含动作词(请、麻烦、需要、回复、确认、查收、审阅)且非广告非系统；人工复核后定稿",
                  "signal_rule": "按会话来源与内容判定 work/life/ad/sys（人工复核后的规则表）",
                  "privacy": ["手机号/身份证/银行卡号在前端脱敏显示，点击才展开", "输出目录在 xwechat_files 之外", "不写回微信原库"]},
    }
    payload = "window.__WB_DATA__ = " + json.dumps(data, ensure_ascii=False) + ";"
    io.open(os.path.join(OUT_DIR, "data.js"), "w", encoding="utf-8", newline="\n").write(payload + "\n")
    # 单文件自包含：同步更新 index.html 中内嵌的 window.__WB_DATA__ 块
    ip = os.path.join(OUT_DIR, "index.html")
    if os.path.exists(ip):
        ht = io.open(ip, encoding="utf-8").read()
        k = ht.find("window.__WB_DATA__ = ")
        if k >= 0:
            e = ht.find("</script>", k)
            if e > k:
                ht = ht[:k] + payload + "\n" + ht[e:]
                io.open(ip, "w", encoding="utf-8", newline="\n").write(ht)
    print(f"已刷新 {day}：{len(chats)} 会话 / {data['overview']['messages']} 条消息")
    print("提示：待办(todos)与事件(events)为人工复核结论，本脚本只刷新客观统计；如需更新请重新运行生成逻辑。")

if __name__ == "__main__":
    main()

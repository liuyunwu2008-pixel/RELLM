"""监控 polarhub 通道恢复：每 5 分钟测试一次，恢复时记录时间。"""
import subprocess, time, json, os

URL = os.environ.get("ELLM_BASE_URL", "https://polarhub.top/v1") + "/chat/completions"
KEY = os.environ.get("ELLM_API_KEY", "")
MODEL = "gpt-6.1-sol"
LOG = "/home/lyw/ellm_mom_20261106/channel_monitor.log"

def test():
    try:
        r = subprocess.run(
            ["curl", "-s", "--max-time", "40", URL,
             "-H", f"Authorization: Bearer {KEY}",
             "-H", "Content-Type: application/json",
             "-d", json.dumps({"model": MODEL, "messages": [{"role": "user", "content": "hi"}], "max_tokens": 5})],
            capture_output=True, text=True, timeout=60)
        out = r.stdout or ""
        if '"error"' in out:
            return False, out[:100]
        if "choices" in out:
            return True, "ok"
        return False, out[:100]
    except Exception as e:
        return False, str(e)[:100]

last_state = None
while True:
    ok, info = test()
    state = "UP" if ok else "DOWN"
    if state != last_state:
        with open(LOG, "a") as f:
            f.write(f"[{time.strftime('%m-%d %H:%M:%S')}] channel {state}: {info}\n")
        last_state = state
    time.sleep(300)

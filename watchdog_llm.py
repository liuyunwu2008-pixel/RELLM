"""LLM 进程挂死守护：监控 main_new 进程的 run.log mtime，
超过 STALL_MIN 分钟无更新则 SIGKILL。矩阵/重跑脚本的 attempt 循环会自动接管重跑。
_RetryingLLM 重试间隔最长 300s 超时 + 120s sleep = 7 分钟，故阈值取 15 分钟安全。"""
import os, time, glob, subprocess, sys
from pathlib import Path

RUN = Path("/home/lyw/ellm_mom_20261106/ellm_run_shards")
STALL_MIN = int(sys.argv[1]) if len(sys.argv) > 1 else 15
CHECK_EVERY = 60

def proc_start_time(pid):
    """读 /proc/PID/stat 的 starttime (field 22)，转成 epoch。失败返回 0。"""
    try:
        with open(f"/proc/{pid}/stat") as f:
            parts = f.read().split()
        start_ticks = int(parts[21])
        with open("/proc/stat") as f:
            for line in f:
                if line.startswith("btime"):
                    boot = int(line.split()[1])
                    break
        clk = os.sysconf(os.sysconf_names["SC_CLK_TCK"])
        return boot + start_ticks / clk
    except Exception:
        return 0

def find_workers():
    """(pid, log_mtime, proc_start) 列表：当前 main_new 进程及其写的最新 log。"""
    out = []
    try:
        pids = subprocess.run(["pgrep", "-f", "main_new.py --task"],
                              capture_output=True, text=True).stdout.split()
    except Exception:
        return out
    for pid in pids:
        pid = pid.strip()
        if not pid:
            continue
        # 进程打开的文件里找 .log
        logs = glob.glob(f"/proc/{pid}/fd/*")
        best, best_m = None, 0
        for fd in logs:
            try:
                target = os.readlink(fd)
            except OSError:
                continue
            if target.endswith(".run.log") or target.endswith(".rerun.log"):
                try:
                    m = os.stat(fd).st_mtime
                except OSError:
                    continue
                if m > best_m:
                    best, best_m = target, m
        out.append((pid, best, best_m, proc_start_time(pid)))
    return out

print(f"watchdog start: stall threshold {STALL_MIN} min, check every {CHECK_EVERY}s", flush=True)
killed_recently = {}
while True:
    for pid, logf, mtime, pstart in find_workers():
        if mtime == 0:
            continue
        if pstart and time.time() - pstart < STALL_MIN * 60:
            continue  # 新进程宽限期：启动不足阈值的进程不检查
        age_min = (time.time() - mtime) / 60
        if age_min > STALL_MIN:
            last_kill = killed_recently.get(pid, 0)
            if time.time() - last_kill < 300:
                continue
            print(f"[{time.strftime('%H:%M:%S')}] KILL stalled pid={pid} log={logf} "
                  f"idle={age_min:.0f}min", flush=True)
            try:
                os.kill(int(pid), 9)
            except OSError as e:
                print(f"  kill failed: {e}", flush=True)
            killed_recently[pid] = time.time()
    time.sleep(CHECK_EVERY)

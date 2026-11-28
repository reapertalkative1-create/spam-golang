"""Measure one local API process. Run against a disposable, migrated PostgreSQL DB."""
import argparse
import http.client
import json
import os
import statistics
import subprocess
import threading
import time
import psutil

parser = argparse.ArgumentParser()
parser.add_argument("--resource-log", help="capture service stderr in a new local file")
parser.add_argument("--port", type=int, required=True)
parser.add_argument("--seconds", type=int, default=20)
parser.add_argument("command", nargs="+")
args = parser.parse_args()
start = time.monotonic()
with open(args.resource_log or os.devnull, "xb" if args.resource_log else "wb") as log:
    process = subprocess.Popen(args.command, stdout=subprocess.DEVNULL, stderr=log)
stats = psutil.Process(process.pid)
conn = http.client.HTTPConnection("127.0.0.1", args.port, timeout=3)
def request():
    conn.request("GET", "/health/ready")
    response = conn.getresponse()
    assert response.status == 200, response.status
    assert json.loads(response.read())["database"] == "up"
try:
    while True:
        try:
            request()
            break
        except OSError:
            conn.close()
            if process.poll() is not None or time.monotonic()-start > 20:
                raise
            time.sleep(.01)
    startup = time.monotonic()-start
    startup_rss = stats.memory_info().rss
    time.sleep(2)
    idle = stats.memory_info().rss
    samples = []
    done = threading.Event()
    def sample():
        stats.cpu_percent()
        while not done.wait(.2):
            samples.append((stats.memory_info().rss, stats.cpu_percent()))
    thread = threading.Thread(target=sample)
    thread.start()
    latency = []
    end = time.monotonic()+args.seconds
    try:
        while time.monotonic()<end:
            t = time.monotonic()
            request()
            latency.append(1000*(time.monotonic()-t))
            time.sleep(max(0,.02-(time.monotonic()-t)))
    finally:
        done.set()
        thread.join()
finally:
    conn.close()
    t = time.monotonic()
    process.terminate()
    process.wait(timeout=20)
stop = time.monotonic()-t
latency.sort()
rss, cpu = zip(*samples)
print(json.dumps(dict(seconds=args.seconds, requests=len(latency),startup_ms=round(startup*1000,2),
    stop_ms=round(stop*1000,2), startup_rss=startup_rss,idle_rss=idle,mean_rss=round(statistics.mean(rss)),
    peak_sampled_rss=max(rss),rss_delta=rss[-1]-rss[0],mean_cpu_pct=round(statistics.mean(cpu),2),
    peak_sampled_cpu_pct=max(cpu),latency_ms=[round(latency[int((len(latency)-1)*p)],3) for p in (.5,.95,.99)]),indent=2))

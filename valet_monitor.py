# -*- coding: utf-8 -*-
"""맥서브 인천공항 T1 발렛: 마감된 날짜에 자리가 나면 텔레그램으로 알림 (조회만 하며 예약은 하지 않음)."""
import os
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

TARGET_DATE = os.environ.get("TARGET_DATE", "2026-12-26")
INTERVAL = int(os.environ.get("INTERVAL", "30"))            # 조회 간격(초)
MAX_SECONDS = int(os.environ.get("MAX_SECONDS", "0"))       # 0 = 대상일이 끝날 때까지
TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "")
CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID", "")

PAGE = "https://maxerve-mparking.com/reserve/"
CHECK = PAGE + "usedate_check.aspx"
# 마감 기준은 예약 페이지의 fnc_valet_sel() 과 동일 (일반: 800, 2027-01~02월은 400 / 프리미엄: 3)
NORMAL_LIMIT = 400 if "2027-01-01" <= TARGET_DATE <= "2027-02-28" else 800
TYPES = {"D": ("일반 주차대행", NORMAL_LIMIT), "P": ("프리미엄 주차대행", 3)}
KST = timezone(timedelta(hours=9))


def now():
    return datetime.now(KST)


def log(msg):
    print("[{}] {}".format(now().strftime("%m-%d %H:%M:%S"), msg), flush=True)


def notify(text):
    """전송에 성공하면 True."""
    if not (TOKEN and CHAT_ID):
        log("(텔레그램 미설정) " + text)
        return False
    data = urllib.parse.urlencode({"chat_id": CHAT_ID, "text": text}).encode()
    try:
        with urllib.request.urlopen("https://api.telegram.org/bot{}/sendMessage".format(TOKEN), data, timeout=20) as r:
            r.read()
        return True
    except Exception as e:
        log("텔레그램 전송 실패: {}".format(type(e).__name__))
        return False


def booked(valet_type):
    data = urllib.parse.urlencode({"u_date": TARGET_DATE, "v_type": valet_type}).encode()
    req = urllib.request.Request(CHECK, data, {"X-Requested-With": "XMLHttpRequest", "Referer": PAGE})
    with urllib.request.urlopen(req, timeout=20) as r:
        # 숫자가 아닌 응답(오류 페이지 등)은 예외 처리 -> 빈자리로 오인하지 않음
        return int(r.read().decode().strip())


def main():
    start = time.time()
    was_open = {t: False for t in TYPES}
    errors, checks = 0, 0
    if os.environ.get("START_NOTICE") == "1":
        notify("발렛 감시를 시작합니다: {} ({}초 간격)".format(TARGET_DATE, INTERVAL))
    while now().strftime("%Y-%m-%d") <= TARGET_DATE:
        try:
            counts = {t: booked(t) for t in TYPES}
            errors = 0
            checks += 1
            for t, (name, limit) in TYPES.items():
                is_open = 0 <= counts[t] < limit
                if is_open and not was_open[t]:
                    sent = notify("🚗 발렛 예약 가능! {} {}\n예약 {}/{}\n바로 예약: {}".format(
                        TARGET_DATE, name, counts[t], limit, PAGE))
                    was_open[t] = sent          # 전송 실패 시 다음 주기에 다시 보냄
                elif not is_open:
                    was_open[t] = False
            if checks % 20 == 1:
                log("예약 현황 " + ", ".join("{} {}/{}".format(TYPES[t][0], n, TYPES[t][1]) for t, n in counts.items()))
        except Exception as e:
            errors += 1
            log("조회 실패 {}회: {}".format(errors, e))
            if errors == 10:
                notify("⚠️ 발렛 감시 조회가 10회 연속 실패했습니다. 직접 확인해 주세요: " + PAGE)
        if MAX_SECONDS and time.time() - start >= MAX_SECONDS:
            break
        # 연속 실패 시에는 간격을 늘려 사이트에 부담을 주지 않음
        time.sleep(INTERVAL if errors < 3 else min(300, INTERVAL * errors))
    log("종료")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()

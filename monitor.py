"""Read the public appointment calendar without selecting or booking a slot."""
import json
import os
import re
from datetime import datetime, date, time
from pathlib import Path
from zoneinfo import ZoneInfo

from playwright.sync_api import sync_playwright

PARIS = ZoneInfo("Europe/Paris")
TARGET = date(2026, 12, 8)
STOP = datetime.combine(TARGET, time(14), PARIS)
URL = "https://esii-orion.com/orion-reservation/slots?account=PYSARM&config=INTERNET&usemode=app"
MONTHS = "janvier février mars avril mai juin juillet août septembre octobre novembre décembre".split()
STATE = Path("last-check.json")


def observe(page):
    page.goto(URL, wait_until="domcontentloaded", timeout=60000)
    page.locator("#gridSlots_0_0").wait_for(timeout=60000)
    headers = page.locator('[id^="day-header_"]')
    slots = []
    dates = []
    for header in headers.all():
        match = re.search(r"(\d{1,2})\s+(\w+)\s+(\d{4})", header.get_attribute("aria-label") or "")
        if not match:
            raise ValueError("Date illisible")
        day, month, year = match.groups()
        d = date(int(year), MONTHS.index(month.lower()) + 1, int(day))
        dates.append(d)
        index = header.get_attribute("id").split("_")[-1]
        texts = page.locator(f'[id^="gridSlots_{index}_"]').all_inner_texts()
        if not texts:
            raise ValueError("Colonne horaire incomplète")
        for text in texts:
            if "APOSTILLE DE PARIS" not in text.upper():
                continue
            clock = re.search(r"\b(\d{2}:\d{2})\b", text)
            if not clock:
                raise ValueError("Horaire illisible")
            slots.append(datetime.combine(d, time.fromisoformat(clock[1]), PARIS))
    if not dates or (max(dates) < TARGET and page.get_by_role("button", name=re.compile("disponibilités suivantes")).is_enabled()):
        raise ValueError("Lecture du mardi incomplète")
    now = datetime.now(PARIS)
    future = sorted(set(s for s in slots if s > now))
    if not future:
        raise ValueError("Aucun créneau comparable")
    return future[0], [s.isoformat() for s in future if s.date() == TARGET and s.hour >= 9]


def main():
    if datetime.now(PARIS) >= STOP:
        return
    previous = json.loads(STATE.read_text())
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome")
        first, tuesday = observe(browser.new_page(locale="fr-FR", timezone_id="Europe/Paris"))
        browser.close()
    if datetime.now(PARIS) >= STOP:
        return
    old = datetime.fromisoformat(previous["first"])
    added = sorted(set(tuesday) - set(previous["tuesday"]))
    first_text = first.strftime("%d/%m/%Y à %H h %M")
    old_text = old.strftime("%d/%m/%Y à %H h %M")
    report = (f"Premier créneau : **{first_text}**, heure de Paris. Précédent : {old_text}.\n\n"
              + "Mardi 8 décembre dès 9 h : " + (", ".join(s[11:16] for s in tuesday) or "aucun") + ".\n\n"
              + f"[Calendrier de réservation]({URL})\n")
    print(report)
    with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as f:
        f.write(report)
    if first < old or added:
        msg = report + ("\nNouveaux horaires mardi : " + ", ".join(s[11:16] for s in added) if added else "")
        Path("notice.md").write_text(msg)
    STATE.write_text(json.dumps({"first": first.isoformat(), "tuesday": tuesday}, indent=2) + "\n")


if __name__ == "__main__":
    main()

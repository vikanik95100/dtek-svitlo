"""Pull outage info for one address from dtek-krem.com.ua and save it as data.json.

Uses a real (headless) Chromium because the site sits behind Incapsula bot protection.
"""
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

from playwright.sync_api import sync_playwright

# Address comes from env (GitHub secrets) or a local, uncommitted address.json,
# so the public repo and site never show which house this is.
_local = Path(__file__).parent / "address.json"
_cfg = json.loads(_local.read_text()) if _local.exists() else {}
CITY = os.environ.get("DTEK_CITY") or _cfg["city"]
STREET = os.environ.get("DTEK_STREET") or _cfg["street"]
HOUSE = os.environ.get("DTEK_HOUSE") or _cfg["house"]
URL = "https://www.dtek-krem.com.ua/ua/shutdowns"
OUT = Path(__file__).parent / "docs" / "data.json"

JS = """
async ([city, street, house]) => {
  const fd = new URLSearchParams();
  fd.append('method', 'getHomeNum');
  fd.append('data[0][name]', 'city');   fd.append('data[0][value]', city);
  fd.append('data[1][name]', 'street'); fd.append('data[1][value]', street);
  fd.append('data[2][name]', 'updateFact'); fd.append('data[2][value]', DisconSchedule.fact.update);
  const r = await fetch('/ua/ajax', {
    method: 'POST',
    headers: {
      'Content-Type': 'application/x-www-form-urlencoded; charset=UTF-8',
      'X-Requested-With': 'XMLHttpRequest',
      'X-CSRF-Token': document.querySelector('meta[name=csrf-token]').content,
    },
    body: fd,
  });
  const ans = await r.json();
  const fact = ans.fact || DisconSchedule.fact;
  const preset = ans.preset || DisconSchedule.preset;
  const home = (ans.data || {})[house] || null;
  const group = home && home.sub_type_reason && home.sub_type_reason[0];
  const days = {};
  for (const [ts, groups] of Object.entries(fact.data || {})) {
    if (groups[group]) days[ts] = groups[group];
  }
  return {
    home, group,
    groupName: (preset.sch_names || {})[group] || group,
    days,
    today: fact.today,
    factUpdate: fact.update,
    updateTimestamp: ans.updateTimestamp,
  };
}
"""


def main() -> int:
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page(
            locale="uk-UA",
            user_agent=(
                "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
                "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
            ),
        )
        page.goto(URL, wait_until="domcontentloaded", timeout=90_000)
        # Incapsula may serve a challenge first; wait until the real page script has run.
        page.wait_for_function(
            "typeof DisconSchedule !== 'undefined' && DisconSchedule.fact", timeout=90_000
        )
        result = page.evaluate(JS, [CITY, STREET, HOUSE])
        browser.close()

    if not result.get("home"):
        print("House not found in DTEK response", file=sys.stderr)
        return 1

    result["fetchedAt"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(result, ensure_ascii=False, indent=1))
    print(json.dumps({k: result[k] for k in ("group", "home", "factUpdate")}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())

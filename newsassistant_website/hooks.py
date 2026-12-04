# Copyright 2026 Verein sozialinfo.ch
# License LGPL-3.0 or later (http://www.gnu.org/licenses/lgpl.html)

def post_init_hook(env):
    cron = env.ref("newsassistant_website.ir_cron_scrape_news_website", False)
    if cron and not cron.active:
        cron.write({"active": True})

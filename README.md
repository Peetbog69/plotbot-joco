# PlotBot JoCo

A smart portal that turns an address into a plat.

Give it a street address in Johnson County, Kansas and it returns a DXF plat sheet, PDF, legal description, coordinate datasheet, and an honest self-audit — all generated from public GIS data and open tools.

### The intent
With almost 20 years in the field surveying, I built this to challenge the norm. To show what’s already possible when public data, clean code, and a bit of intelligence come together.

The moment that hooked me was watching my dad text an address on his iPhone and receive a real DXF back. That “holy shit” reaction is what I’m chasing for Johnson County.

**This is not a legal or recordable survey.** It is a demonstration project. Every output carries clear disclaimers. The self-audit is deliberately honest about what the tool cannot do (seal, signatures, real parcel boundary, etc.). A licensed surveyor must still supply the final boundary, seal, and certification before anything is filed.

### Current state
- Full pipeline works end-to-end today (tested live on 111 S Cherry St, Olathe, KS — 12 PASS / 7 FAIL / 3 UNKNOWN audit)
- AIMS integration coming soon for real parcel geometry instead of PLSS fallback
- Web + text portal planned on ampersand.foo so the “text an address, get a DXF” experience is instant for anyone

The project runs on my own Vultr server under the ampersand.foo domain (plotbot.ampersand.foo once the front end is live).

Run it:
```bash
cd /root/projects/plotbot-joco
.venv/bin/python pipeline.py "111 S Cherry St, Olathe, KS"
.venv/bin/python selfaudit.py test-run-joco/*_bundle.json
```

Feedback and ideas welcome. The goal is simple: make smart tools that make surveyors say “holy shit.”
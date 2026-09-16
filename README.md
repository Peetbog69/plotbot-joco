# PlotBot JoCo

Smart portal for generating plats from JoCo addresses using public GIS data.

**Demonstration only. Not a legal survey or recordable plat.** Self-audit is honest about limitations (seal, signatures, real parcel boundary, taxes, etc.). Licensed surveyor required for any official work. Disclaimers are built into every output.

### Quick start
```bash
cd /root/projects/plotbot-joco
.venv/bin/python pipeline.py "some address, JoCo"
.venv/bin/python selfaudit.py test-run-joco/*_bundle.json
```

Pipeline works today. AIMS integration and web/text portal coming to ampersand.foo for the instant address-in → plat-out experience.

See the research directory for full technical details: `/root/research/aurora-plotbot-20260914/`

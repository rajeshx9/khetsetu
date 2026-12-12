# KhetSetu — Integrated B2B Crop Pooling Platform

**"छोटे किसान, बड़ा बाज़ार — बिना बिचौलिये" (Small Farmers, Big Market — Zero Middlemen)**

KhetSetu connects smallholder rural farmers directly with corporate bulk buyers through private village-level virtual crop pooling, automated local Area Agent assignment, and multi-channel onboarding (Hindi-first Web Portal + Twilio-ready WhatsApp Bot).

## Project Structure
```
khetsetu/
├── backend/
│   ├── main.py          # FastAPI app, REST APIs, static serving, /webhook/whatsapp
│   ├── database.py      # SQLAlchemy engine (SQLite default, MySQL-ready via DATABASE_URL)
│   ├── models.py        # ORM models (AreaAgent, VillageCluster, VirtualPool, FarmerSubmission, BuyerOrder, WhatsAppSession)
│   ├── services.py      # Cluster matching, virtual pooling engine, agent routing, WhatsApp NLP
│   ├── seed.py          # Pre-seeded Indian agricultural villages, pools, agents, and orders
│   ├── schema.sql       # SQLite / MySQL-compatible DDL reference
│   ├── test_api.py      # End-to-end API & privacy isolation tests
│   └── requirements.txt
└── frontend/
    ├── index.html       # Hindi-default responsive UI
    ├── css/styles.css   # "Hari-Bhari" Light & Deep Forest Dark themes + micro-animations
    ├── js/i18n.js       # Complete Hindi / English dictionary
    ├── js/app.js        # Interactive state, API integration, modals, filters
    └── assets/          # Custom Indian agricultural visuals
```

## Quick Start
```powershell
cd C:\Users\gc9584767352\.gemini\antigravity\scratch\khetsetu
.\.venv\Scripts\uvicorn.exe main:app --app-dir backend --host 127.0.0.1 --port 8000
```
Open `http://127.0.0.1:8000` in your browser.

### Using MySQL Instead of SQLite
Set `DATABASE_URL` before launching Uvicorn:
```powershell
$env:DATABASE_URL="mysql+pymysql://user:password@localhost:3306/khetsetu"
```

### Running Tests
```powershell
.\.venv\Scripts\pytest.exe -v backend\test_api.py
```

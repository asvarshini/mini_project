# RootIQ

## Prerequisites

- Python 3.10+
- Node.js and npm

## Run the backend

```powershell
cd platform_backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8010
```

- Backend: `http://127.0.0.1:8010`
- API docs: `http://127.0.0.1:8010/docs`

## Run the frontend

Open a second terminal:

```powershell
cd dashboard
npm.cmd install
npm.cmd run dev
```

- Dashboard: `http://localhost:5173/`

Keep both servers running while you use the dashboard.

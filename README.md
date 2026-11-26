# GapFinder AI

A student learning assistant that analyzes uploaded syllabi, study materials, and previous papers to identify knowledge gaps.

## Backend

```powershell
cd backend
C:/Python313/python.exe -m pip install -r requirements.txt
C:/Python313/python.exe -m uvicorn main:app --reload --host 127.0.0.1 --port 8000
```

Copy `.env.example` to `.env`, then set `GEMINI_API_KEY` to enable syllabus extraction, past-paper analysis, quiz generation, short-answer evaluation, and topic chat. Add a different long `SECRET_KEY` for a non-demo deployment.

## Frontend

```powershell
cd frontend
npm install
npm run dev
```

Open `http://127.0.0.1:5173`.

## Demo login

- Email: `student@demo.com`
- Password: `demo123`

The demo account is created automatically. With no Gemini key, upload/document management and the local dashboard remain available, while AI features return clear configuration or insufficient-information messages.

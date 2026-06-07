# Citizen Compass

Streamlit app for finding and explaining government schemes with Gemini support.

## Setup

1. Install dependencies:

```powershell
python -m pip install -r requirements.txt
```

2. Create your local environment file:

```powershell
Copy-Item .env.example .env
```

3. Open `.env` and set your Gemini API key:

```text
GEMINI_API_KEY=your_real_key_here
GEMINI_MODEL=gemini-2.0-flash-lite
```

4. Run the app:

```powershell
streamlit run Compass.py
```

## GitHub Safety

Do not commit `.env`. It contains your private API key and is ignored by `.gitignore`.
"# Citizen-Compass" 

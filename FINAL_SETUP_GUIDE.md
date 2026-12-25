# Setup guide: Windows CMD

Python 3.11 ya us se naya chahiye (`python --version`). Yeh commands Windows par audit mein chalaye nahi gaye; audit Linux par hua.

## 1. ZIP extract karein aur project kholein
```bat
cd %USERPROFILE%\Downloads
certutil -hashfile RPIA_FINAL_VERIFIED.zip SHA256
tar -xf RPIA_FINAL_VERIFIED.zip
cd RPIA_FINAL_VERIFIED
```
`certutil` checksum dikhata hai (report wale se milayein), `tar` ZIP kholta hai, `cd` folder mein le jata hai.

## 2. Virtual environment aur dependencies
```bat
python -m venv .venv
.venv\Scripts\activate.bat
python -m pip install --upgrade pip
pip install -e ".[dev]"
```
Pehli line alag environment banati hai, doosri usay chalu karti hai, aakhri project aur test tools install karti hai.

## 3. Environment variables
```bat
copy .env.example .env
notepad .env
```
Default `LLM_PROVIDER=extractive` bina API key ke chalta hai. LLM use karna ho to `LLM_PROVIDER=groq` (ya `gemini`) aur `LLM_API_KEY=` mein apni key likhein. `.env` kabhi commit na karein. Pehli indexing par embedding model download hota hai, is liye internet chahiye.

## 4. Backend (pehli CMD window)
```bat
uvicorn research_assistant.api.app:get_default_app --factory --host 127.0.0.1 --port 8000
```
FastAPI server chalata hai. API docs: http://127.0.0.1:8000/docs

## 5. Frontend (doosri CMD window)
```bat
cd %USERPROFILE%\Downloads\RPIA_FINAL_VERIFIED
.venv\Scripts\activate.bat
streamlit run src\research_assistant\ui\app.py
```
UI http://localhost:8501 par khulta hai.

## 6. Tests
```bat
pytest
pytest -m integration
```
Pehli command saare offline tests chalati hai; doosri asli embedding model wala test.

## 7. Git status
```bat
git status
git branch
git rev-list --count HEAD
git tag
```
Tree clean, sirf `main`, commits ki ginti, aur tag `v0.1.0` dikhna chahiye.

## 8. Apne 10 research papers par accuracy dobara naapein
Papers ke naam `01_...pdf` se `10_...pdf` hon (order `PAPER_CATALOG.csv` wala).
```bat
mkdir ..\rpia_out
python scripts\run_fresh_evaluation.py C:\path\to\papers ..\rpia_work ..\rpia_out local docs\evaluation\datasets\cases_frozen_round6.csv
python scripts\measure_round6.py C:\path\to\papers ..\rpia_work2 ..\rpia_out local
```
Pehli script answers aur refusal check karti hai, doosri retrieval scores nikalti hai. Automatic check insani tasdeeq ka badal nahi.

Synthetic evaluation:
```bat
python scripts\run_synthetic_evaluation.py --embeddings local --out ..\synthetic.json
```

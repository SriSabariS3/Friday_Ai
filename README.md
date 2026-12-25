py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
ollama pull llama3.2:3b
ollama pull moondream
ollama pull nomic-embed-text
python scripts\download_datasets.py
streamlit run app.py

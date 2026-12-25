py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
ollama pull llama3.2:3b
ollama pull moondream
ollama pull nomic-embed-text
python scripts\download_datasets.py
streamlit run app.py
<img width="945" height="925" alt="3_AI_Voice_Call_Page" src="https://github.com/user-attachments/assets/a486beb4-b8e4-4f5b-a2cc-820c7c8d2c2f" />
<img width="911" height="177" alt="4_File_Upload_Analysis_Page" src="https://github.com/user-attachments/assets/be851443-5d2b-4d72-9c53-f36d842f0861" />



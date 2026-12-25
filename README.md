py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
ollama pull llama3.2:3b
ollama pull moondream
ollama pull nomic-embed-text
python scripts\download_datasets.py
streamlit run app.py

Screenshorts:
<img width="911" height="177" alt="4_File_Upload_Analysis_Page" src="https://github.com/user-attachments/assets/ef7fd8bf-a3e1-44f4-a0d7-d785b344bd60" />
<img width="945" height="925" alt="3_AI_Voice_Call_Page" src="https://github.com/user-attachments/assets/0622581d-1955-42ee-b2cc-cacdef7575af" />
<img width="948" height="911" alt="2_AI_Chat_Page" src="https://github.com/user-attachments/assets/6ffe56e2-4774-45c7-a2f3-1f3932d454fe" />
<img width="943" height="912" alt="1_AI_Home_Page" src="https://github.com/user-attachments/assets/34d6af38-a503-4ebe-94c1-08dfec142a12" />

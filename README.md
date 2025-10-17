Project Brief – Lead Generation CrewAI Platform
This project is a Streamlit-based AI-powered lead generation platform that automates the process of discovering, classifying, and enriching company information for a CRM.
•	Frontend (UI): Built with Streamlit, allowing users to upload a CRM file (Excel), run lead discovery tasks, classify websites, and download updated CRM sheets.
•	Backend (AI Orchestration): Uses CrewAI + LiteLLM to run AI “agents” defined in YAML (agents.yaml, tasks.yaml) that handle:
o	Gathering new company URLs.
o	Classifying the type of each site (e.g., investor site, article, PDF).
o	Extracting structured lead data (Company Name, Contacts, Emails, LinkedIn profiles, etc.).
•	Data Layer: CRM is managed in pandas DataFrames, with updates written back to Excel (.xlsx) using openpyxl.
•	Email Tools: Integrated with SendGrid API to generate and send outreach emails directly from the platform. Email drafts are powered by OpenAI models and linked to CRM entries.
•	Search & Scraping: Uses Selenium/DuckDuckGo/Requests + BeautifulSoup for safe scraping of URLs and page content.
•	Integrations:
o	Can be extended with Bubble.io via API endpoints (future step).
o	Designed to connect with external CRMs in the future.




Access & Local Setup (exact steps)
1.	Get repo & credentials
o	GitHub repo - leslientodi/LeadGeneration-CrewAI
o	Request secrets from the owner: OPENAI_API_KEY, SENDGRID_API_KEY. Owner should add them to .streamlit/secrets.toml or provide them securely.
2.	Clone & create venv
git clone <repo-URL>
cd LeadGeneration-CrewAI/LeadGeneration-CrewAIv2
python -m venv venv
# Windows
venv\Scripts\activate
# macOS / Linux
# source venv/bin/activate
3.	Install dependencies
o	If requirements.txt exists:
o	pip install -r requirements.txt
o	Otherwise install the main libs:
o	pip install streamlit cre awi litellm pandas openpyxl sendgrid beautifulsoup4 requests selenium duckduckgo_search
(Adjust package list if your repo has a different set.)
4.	Add secrets
o	Preferred: .streamlit/secrets.toml
o	OPENAI_API_KEY = "sk-..."
o	SENDGRID_API_KEY = "SG..."
o	Or a local .env file (ensure not committed) with:
o	OPENAI_API_KEY=sk-...
o	SENDGRID_API_KEY=SG-...
5.	Run the app
o	Always use Streamlit runner (not python main.py):
o	streamlit run main.py
o	Open the local URL printed (usually http://localhost:8501).
6.	Common troubleshooting
o	If you see missing ScriptRunContext => you ran python main.py instead of streamlit run ....
o	If Selenium complains cannot find Chrome binary:
	Install Chrome and matching ChromeDriver (or modify search_engine.py to use a non-Selenium approach).
o	If OpenAI RateLimitError:
	Either switch to gpt-3.5-turbo in config, or check billing / quota on OpenAI account.

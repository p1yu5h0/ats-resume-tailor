import os
import sys
import trafilatura
from google import genai

job_url = os.environ.get("JOB_URL", "").strip()
job_text = os.environ.get("JOB_TEXT", "").strip()

jd_content = ""

if job_text:
    print("Using provided Job Description text...")
    jd_content = job_text
elif job_url:
    print(f"Attempting to scrape URL: {job_url}")
    downloaded = trafilatura.fetch_url(job_url)
    if downloaded:
        jd_content = trafilatura.extract(downloaded)
    else:
        print("❌ ERROR: The job website blocked the scraper.")
        sys.exit(1)
else:
    print("❌ ERROR: You must provide either a Job URL or paste the Job Text.")
    sys.exit(1)

if not jd_content:
    print("❌ ERROR: Could not extract any text from the provided inputs.")
    sys.exit(1)

if not os.path.exists("master_resume.tex"):
    print("❌ ERROR: 'master_resume.tex' not found in the repository!")
    sys.exit(1)

with open("master_resume.tex", "r") as f:
    master_latex = f.read()

api_key = os.environ.get("GEMINI_API_KEY")
if not api_key:
    print("❌ ERROR: GEMINI_API_KEY is missing from GitHub Secrets!")
    sys.exit(1)

prompt = f"""
You are an expert ATS optimization engine. Tailor this LaTeX resume for an 80%+ ATS match for the provided Job Description.

CRITICAL PAGE LIMIT RULE: The final output MUST compile to exactly ONE single page. You must aggressively condense text using the following limits:

1. EXPERIENCE: Keep a maximum of 4 to 5 highly impactful bullet points for the most recent role. Consolidate overlapping ideas. Keep bullet points to 1-2 lines maximum.
2. PROJECTS: Keep ONLY the top 1 or 2 most relevant projects. Limit each project to 2 short bullet points.
3. PRESERVE CORE CONTEXT: You must retain all company names, dates, job titles, and the Education section. Do not delete the structure, only condense the bulleted content.
4. ALIGN: Subtly reword the retained bullets to mirror JD keywords exactly. 
5. SKILLS: Group skills efficiently to save vertical space. Front-load the tech stack mentioned in the JD.
6. NO HALLUCINATION: Do NOT invent experience. 
7. OUTPUT: Return ONLY valid, compilable LaTeX code. Do NOT wrap in markdown fences. Escape any LaTeX special characters.

JOB DESCRIPTION:
{jd_content}

MASTER RESUME:
{master_latex}
"""

try:
    print("Sending data to Gemini API (gemini-3.6-flash)...")
    client = genai.Client(api_key=api_key)
    response = client.models.generate_content(
        model="gemini-3.6-flash",
        contents=prompt
    )
except Exception as e:
    print(f"❌ ERROR: Gemini API failed: {e}")
    sys.exit(1)

tailored = response.text.strip()
if tailored.startswith("```"):
    tailored = tailored.split("\n", 1)[1]
if tailored.endswith("```"):
    tailored = tailored.rsplit("\n", 1)[0]

with open("resume.tex", "w") as f:
    f.write(tailored.strip())
    
print("✅ Successfully generated tailored resume.tex!")
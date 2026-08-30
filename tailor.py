import os
import sys
import trafilatura
from google import genai

job_url = os.environ.get("JOB_URL")
downloaded = trafilatura.fetch_url(job_url)
job_text = trafilatura.extract(downloaded)

if not job_text:
    print("Failed to scrape JD.")
    sys.exit(1)

with open("master_resume.tex", "r") as f:
    master_latex = f.read()

prompt = f"""
You are an expert ATS optimization engine. Tailor this LaTeX resume for an 80%+ ATS match for the provided Job Description.
1. PRUNE: Remove irrelevant bullets/projects so it fits on exactly one page.
2. REORDER: Move the most relevant achievements to the top of their lists.
3. ALIGN: Subtly reword bullets to mirror JD keywords exactly.
4. NO HALLUCINATION: Do NOT invent experience.
5. SKILLS: Front-load the tech stack mentioned in the JD.
6. OUTPUT: Return ONLY valid, compilable LaTeX code. Do NOT wrap in markdown fences. Escape any LaTeX special characters you add.

JOB DESCRIPTION:
{job_text}

MASTER RESUME:
{master_latex}
"""

client = genai.Client(api_key=os.environ.get("GEMINI_API_KEY"))
response = client.models.generate_content(
    model="gemini-2.5-flash",
    contents=prompt
)

tailored = response.text.strip()
if tailored.startswith("```"):
    tailored = tailored.split("\n", 1)[1]
if tailored.endswith("```"):
    tailored = tailored.rsplit("\n", 1)[0]

# Write to the file that the LaTeX compiler will look for
with open("resume.tex", "w") as f:
    f.write(tailored.strip())
import os
import sys
import trafilatura
from google import genai
from google.genai import types

# 1. Handle Inputs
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

# 2. Load Master Resume
if not os.path.exists("master_resume.tex"):
    print("❌ ERROR: 'master_resume.tex' not found in the repository!")
    sys.exit(1)

with open("master_resume.tex", "r") as f:
    master_latex = f.read()

# 3. Call Gemini API
api_key = os.environ.get("GEMINI_API_KEY")
if not api_key:
    print("❌ ERROR: GEMINI_API_KEY is missing from GitHub Secrets!")
    sys.exit(1)

# Note the updated Rule 6 to prevent the missing document error
prompt = f"""
You are an expert ATS optimization engine. Tailor this LaTeX resume for an 80%+ ATS match for the provided Job Description.

Rules for Piyush Agrawal's Resume:
1. PRUNE: Remove irrelevant bullets so it fits exactly on one page. 
2. REORDER: Move the most relevant achievements to the top. The JD is for a Backend Developer at Mastercard (Java, Spring Boot, REST, Oracle, Kubernetes), so prioritize the Barclays Java 21 upgrade, OpenShift containerization, and backend infrastructure projects.
3. ALIGN: Subtly reword bullets to mirror JD keywords exactly (e.g., ensure Java, Spring Boot, Docker/OpenShift, and CI/CD are prominent).
4. NO HALLUCINATION: Do NOT invent experience. Only use the experience provided in the master resume.
5. SKILLS: Update the technical skills block to front-load the tech stack mentioned in the JD.
6. OUTPUT FORMAT (CRITICAL): You MUST return the ENTIRE LaTeX document, starting with \\documentclass and ending with \\end{{document}}. Do NOT just return the bullet points. Do NOT wrap in markdown fences. Escape any LaTeX special characters.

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
        contents=prompt,
        config=types.GenerateContentConfig(
            max_output_tokens=4000, # Increased to ensure full document structure fits
            temperature=0.2
        )
    )
except Exception as e:
    print(f"❌ ERROR: Gemini API failed: {e}")
    sys.exit(1)

# 4. Clean and Save Output
tailored = response.text.strip()
if tailored.startswith("```"):
    tailored = tailored.split("\n", 1)[1]
if tailored.endswith("```"):
    tailored = tailored.rsplit("\n", 1)[0]

# Remove pdfTeX-specific commands that crash the Tectonic/XeTeX compiler
tailored = tailored.replace(r"\input{glyphtounicode}", r"% \input{glyphtounicode}")
tailored = tailored.replace(r"\pdfgentounicode=1", r"% \pdfgentounicode=1")

with open("resume.tex", "w") as f:
    f.write(tailored.strip())
    
print("✅ Successfully generated tailored resume.tex!")
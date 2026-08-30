import streamlit as st
import os
import urllib.request
import tarfile
import subprocess
from google import genai
from google.genai import types
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type

# 1. Download Fast Native Compiler
@st.cache_resource
def install_tectonic():
    if not os.path.exists("tectonic"):
        url = "https://github.com/tectonic-typesetting/tectonic/releases/download/tectonic%400.15.0/tectonic-0.15.0-x86_64-unknown-linux-musl.tar.gz"
        urllib.request.urlretrieve(url, "tectonic.tar.gz")
        with tarfile.open("tectonic.tar.gz", "r:gz") as tar:
            tar.extractall()
        os.chmod("tectonic", 0o755)

install_tectonic()

# 2. Setup Web UI
st.set_page_config(page_title="Resume Auto-Tailor", layout="centered")
st.title("📄 ATS Resume Tailor")
st.markdown("Paste a Job Description to instantly generate a tailored PDF.")

# 3. UI Inputs
company_name = st.text_input("Company Name (e.g., Mastercard, Google)")
job_text = st.text_area("Paste Job Description Here", height=200)

# 4. Resilient AI Call (Retries on 503 errors with exponential backoff)
@retry(
    stop=stop_after_attempt(4), 
    wait=wait_exponential(multiplier=2, min=2, max=10),
    reraise=True
)
def call_gemini_with_retry(prompt, client, model_name="gemini-3.6-flash"):
    return client.models.generate_content(
        model=model_name,
        contents=prompt,
        config=types.GenerateContentConfig(
            max_output_tokens=4000,
            temperature=0.2
        )
    )

# 5. Generate Button Logic
if st.button("Generate Tailored Resume", type="primary"):
    if not company_name or not job_text:
        st.error("Please provide both the Company Name and Job Description.")
        st.stop()
        
    with st.spinner("Tailoring content with Gemini AI (this may take a moment if servers are busy)..."):
        try:
            with open("master_resume.tex", "r") as f:
                master_latex = f.read()
                
            api_key = st.secrets["GEMINI_API_KEY"]
            client = genai.Client(api_key=api_key)
            
            prompt = f"""
            You are an expert ATS optimization engine. Tailor this LaTeX resume for an 80%+ ATS match for the provided Job Description.

            Rules for Piyush Agrawal's Resume:
            1. PRUNE: Remove irrelevant bullets so it fits exactly on one page. 
            2. REORDER: Move the most relevant achievements to the top. The target role is at {company_name}. Analyze the JD and heavily prioritize the Barclays experience (Java 21, Spring Boot, OpenShift, REST) that best matches this specific job.
            3. ALIGN: Subtly reword bullets to mirror JD keywords exactly.
            4. NO HALLUCINATION: Do NOT invent experience. Only use the experience provided in the master resume.
            5. SKILLS: Update the technical skills block to front-load the tech stack mentioned in the JD.
            6. OUTPUT FORMAT (CRITICAL): You MUST return the ENTIRE LaTeX document, starting with \\documentclass and ending with \\end{{document}}. Do NOT wrap in markdown fences. Escape any LaTeX special characters.

            JOB DESCRIPTION:
            {job_text}

            MASTER RESUME:
            {master_latex}
            """
            
            # Try primary model first, fallback to older model if it fails completely
            try:
                response = call_gemini_with_retry(prompt, client, "gemini-3.6-flash")
            except Exception as e:
                st.warning("Primary model is highly congested. Falling back to backup model...")
                response = call_gemini_with_retry(prompt, client, "gemini-2.5-flash")
            
            # Clean Output
            tailored = response.text.strip()
            if tailored.startswith("```"):
                tailored = tailored.split("\n", 1)[1]
            if tailored.endswith("```"):
                tailored = tailored.rsplit("\n", 1)[0]
                
            # Prevent compiler crashes from pdfTeX commands
            tailored = tailored.replace(r"\input{glyphtounicode}", "% \input{glyphtounicode}")
            tailored = tailored.replace(r"\pdfgentounicode=1", "% \pdfgentounicode=1")
            
            with open("resume.tex", "w") as f:
                f.write(tailored.strip())
                
        except Exception as e:
            st.error(f"AI Generation Failed after multiple attempts: {e}")
            st.stop()
            
    with st.spinner("Compiling PDF..."):
        try:
            result = subprocess.run(["./tectonic", "resume.tex"], capture_output=True, text=True)
            if result.returncode != 0:
                st.error("PDF Compilation Failed! Check the LaTeX syntax.")
                st.stop()
                
            safe_company = company_name.lower().replace(" ", "_")
            pdf_filename = f"piyush_agrawal_resume_{safe_company}.pdf"
            
            with open("resume.pdf", "rb") as f:
                pdf_data = f.read()
                
            st.success(f"✅ Resume successfully tailored for {company_name}!")
            
            st.download_button(
                label="📥 Download Tailored PDF",
                data=pdf_data,
                file_name=pdf_filename,
                mime="application/pdf",
                type="primary"
            )
        except Exception as e:
            st.error(f"Compilation error: {e}")
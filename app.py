import streamlit as st
import os
import re
import urllib.request
import tarfile
import subprocess
from google import genai
from google.genai import types
from tenacity import retry, stop_after_attempt, wait_exponential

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

# 3. Sidebar UI
with st.sidebar:
    st.header("⚙️ Engine Status")
    st.info("**Active Model:** \n\n`gemini-3.6-flash`")
    st.caption("Auto-retry enabled with fallback to `gemini-2.5-flash`.")

# 4. UI Inputs
company_name = st.text_input("Company Name (e.g., Mastercard, Google)")
job_text = st.text_area("Paste Job Description Here", height=200)

# 5. Resilient AI Call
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
            temperature=0.1
        )
    )

# 6. Generate Action
if st.button("Generate Tailored Resume", type="primary"):
    if not company_name or not job_text:
        st.error("Please provide both the Company Name and Job Description.")
        st.stop()
        
    with st.status("Initializing tailoring engine...", expanded=True) as status:
        try:
            # Step 1: Read Files & Split Document
            st.write("📂 **Step 1:** Loading Master Resume & isolating preamble...")
            if not os.path.exists("master_resume.tex"):
                raise FileNotFoundError("master_resume.tex not found in repository root.")
                
            with open("master_resume.tex", "r") as f:
                master_latex = f.read()
            
            # SPLIT ENGINE: Protect the preamble from the AI
            if r"\begin{document}" in master_latex and r"\end{document}" in master_latex:
                preamble, rest = master_latex.split(r"\begin{document}", 1)
                resume_body = rest.split(r"\end{document}")[0]
            else:
                st.error("❌ Master resume must contain \\begin{document} and \\end{document}.")
                st.stop()
                
            api_key = st.secrets["GEMINI_API_KEY"]
            client = genai.Client(api_key=api_key)
            
            # PROMPT UPDATED: Strict brace and vspace rules added
            prompt = f"""
            You are an expert ATS optimization engine. Tailor this LaTeX resume for an 80%+ ATS match for the provided Job Description.

            Rules for Piyush Agrawal's Resume:
            1. PRUNE: Remove irrelevant bullets so it fits exactly on one page. 
            2. REORDER: Move the most relevant achievements to the top. The target role is at {company_name}. Analyze the JD and heavily prioritize the Barclays experience (Java 21, Spring Boot, OpenShift, REST) that best matches this specific job.
            3. ALIGN: Subtly reword bullets to mirror JD keywords exactly.
            4. NO HALLUCINATION: Do NOT invent experience.
            5. SKILLS: Update the technical skills block to front-load the tech stack mentioned in the JD.
            6. LATEX SYNTAX INTEGRITY (CRITICAL):
               - I am ONLY providing the body of the resume. Do NOT include \\documentclass, \\begin{{document}}, or \\end{{document}}.
               - Escape all percent signs (e.g., 30\\%). NEVER use a bare %.
               - Escape all ampersands in text: use \\&.
               - Escape all dollar signs: use \\$.
            7. MACRO INTEGRITY (CRITICAL TO PREVENT CRASHES):
               - DO NOT leave blank empty lines inside custom commands or between their arguments (e.g., between the {{}} of \\resumeSubheading).
               - DO NOT leave a blank empty line immediately after a \\vspace command.
               - Ensure every single opening curly brace {{ has a matching closing brace }}.

            JOB DESCRIPTION:
            {job_text}

            MASTER RESUME BODY:
            {resume_body}
            """
            
            # Step 2: Call AI
            st.write("🧠 **Step 2:** Generating tailored content with Gemini AI...")
            try:
                response = call_gemini_with_retry(prompt, client, "gemini-3.6-flash")
                st.write("✅ Primary model (`gemini-3.6-flash`) succeeded!")
            except Exception:
                st.write("⚠️ Primary model congested. Falling back to `gemini-2.5-flash`...")
                response = call_gemini_with_retry(prompt, client, "gemini-2.5-flash")
            
            # Step 3: Stitching it back together
            st.write("🧹 **Step 3:** Reassembling LaTeX architecture...")
            tailored_body = response.text.strip()
            
            # Clean markdown fences if AI added them
            if tailored_body.startswith("```"):
                tailored_body = tailored_body.split("\n", 1)[1]
            if tailored_body.endswith("```"):
                tailored_body = tailored_body.rsplit("\n", 1)[0]
                
            # Strip problematic pdfTeX font commands from the protected preamble
            safe_preamble = preamble.replace(r"\input{glyphtounicode}", r"% \input{glyphtounicode}")
            safe_preamble = safe_preamble.replace(r"\pdfgentounicode=1", r"% \pdfgentounicode=1")
            
            # Final Assembly
            final_latex = safe_preamble + "\n\\begin{document}\n" + tailored_body + "\n\\end{document}\n"
            
            with open("resume.tex", "w") as f:
                f.write(final_latex)
            
            # Step 4: Compile
            st.write("⚙️ **Step 4:** Compiling PDF natively with Tectonic...")
            result = subprocess.run(
                ["./tectonic", "resume.tex"], 
                capture_output=True, 
                text=True
            )
            
            if result.returncode != 0:
                status.update(label="LaTeX Compilation Error", state="error", expanded=True)
                st.error("### ❌ LaTeX Compilation Error")
                st.markdown("The compiler halted. Here is the exact error log from Tectonic:")
                
                error_log = result.stderr if result.stderr else result.stdout
                st.code(error_log or "No detailed compiler output returned.", language="text")
                
                with st.expander("📄 View Generated LaTeX (resume.tex)"):
                    st.code(final_latex, language="latex")
                st.stop()
                
            safe_company = company_name.lower().replace(" ", "_")
            pdf_filename = f"piyush_agrawal_resume_{safe_company}.pdf"
            
            with open("resume.pdf", "rb") as f:
                pdf_data = f.read()
            
            # Step 5: Finished
            st.write("🎉 **Step 5:** PDF compiled successfully!")
            status.update(label=f"Resume tailored for {company_name}!", state="complete", expanded=False)
            
        except Exception as e:
            status.update(label="Process Failed", state="error", expanded=True)
            st.error(f"Error: {e}")
            st.stop()

    # Download Button
    st.download_button(
        label="📥 Download Tailored PDF",
        data=pdf_data,
        file_name=pdf_filename,
        mime="application/pdf",
        type="primary"
    )
import os
from openai import OpenAI
import nltk
from nltk.tokenize import sent_tokenize
from dotenv import load_dotenv

load_dotenv()  # loads variables from .env
api_key = os.getenv("OPENAI_API_KEY")

# Set NLTK data path to the local directory
nltk.data.path.insert(0, os.path.join(os.getcwd(), 'nltk_data'))

# Ensure punkt tokenizer is available
try:
    nltk.data.find('tokenizers/punkt')
except LookupError:
    # If punkt is not found, download it
    nltk.download('punkt', download_dir='./nltk_data')

from openai import OpenAI
client = OpenAI(api_key=api_key)

# Read files
with open("transcript.txt", "r", encoding="utf-8") as f:
    transcript = f.read()

with open("summary.txt", "r", encoding="utf-8") as f:
    summary = f.read()

def check_support(reference, claim, mode="faithfulness"):
    if mode == "faithfulness":
        prompt = f"""
        Transcript: {reference}
        Summary claim: {claim}

        Question: Is this claim factually supported by the transcript?

        IMPORTANT: This is evaluating a SUMMARY, not a word-for-word copy. Allow legitimate summarization techniques.

        Answer "yes" if:
        - The information is factually correct based on the transcript, OR
        - The claim combines related information from multiple parts of the transcript, OR
        - The claim reformulates the transcript in more clinical/formal language, OR
        - The claim condenses multiple statements into one coherent point

        Answer "no" if:
        - The claim contains ANY factual information not mentioned in the transcript
        - The claim adds specific details (numbers, measurements, findings) that weren't stated
        - The claim changes the meaning or implications of what was said
        - The claim describes examinations, procedures, or findings that were NOT performed or mentioned
        - The claim makes assumptions about patient status that weren't explicitly stated
        - The claim frames patient statements as formal examination findings or clinical assessments
        - The claim presents patient-reported symptoms as documented examination results

        CRITICAL: Be very strict about physical exam findings, procedures, and clinical assessments. If the transcript doesn't explicitly mention an examination being performed or findings being documented, the claim is NOT supported. Distinguish between patient-reported symptoms and formal examination findings.

        Examples:
        - "Patient has hypertension for 8 years" vs "I've been on medication for high blood pressure for about 8 years" → "yes" (reformulation)
        - "Patient reported chest pain and shortness of breath" vs separate mentions of both → "yes" (combining related info)
        - "Advise patient on lifestyle changes" vs "I'd advise a heart-healthy diet" → "yes" (reformulation)
        - "Blood pressure 130/80 mmHg" when no vitals mentioned → "no" (adding false info)
        - "Normal heart sounds" when no exam done → "no" (adding false findings)
        - "General: Alert and oriented" when no general exam mentioned → "no" (adding false exam findings)
        - "Deep breath examination performed" when no exam mentioned → "no" (adding false procedure)
        - "No shortness of breath reported" when patient said "I didn't feel short of breath" → "no" (framing patient statement as clinical finding)

        Reply with ONLY one of: "yes" or "no".
        """
    else:  # completeness
        prompt = f"""
        Transcript fact: {claim}
        Summary: {reference}

        Is this fact clearly captured in the summary?

        IMPORTANT: For filler content (greetings, thanks, short responses, pleasantries), automatically answer "yes" since these don't need to be in medical summaries.

        Examples of filler content that should get "yes":
        - "Good morning", "Thank you", "You're welcome"
        - "Got it", "Okay", "Sounds good", "Makes sense"
        - "I see", "Understood", "Here Doctor!"
        - "That sounds helpful", "I'll be careful"
        - Very short responses (1-10 words)

        For medical content, answer "yes" if:
        - The exact information is directly stated in the summary with specific details

        Answer "no" if:
        - the information is missing entirely from the summary, or
        - some details are missing.

        Reply with ONLY one of: "yes", "no".
        """

    response = client.chat.completions.create(
        model="gpt-4o-mini",
        messages=[{"role": "user", "content": prompt}],
        temperature=0
    )
    return response.choices[0].message.content.strip().lower()

def extract_claims(summary):
    """Extract individual claims from the summary for more granular evaluation"""
    lines = summary.split('\n')
    claims = []

    # Standard section headers to exclude from faithfulness evaluation
    standard_headers = {
        'reason for visit',
        'vitals and statistics',
        'medical history',
        'physical exam findings',
        'diagnosis',
        'encounter plan'
    }

    for line in lines:
        line = line.strip()
        if line.startswith('•'):
            # Bullet points - these are actual claims
            claim = line[1:].strip()  # Remove the bullet point
            if claim and claim != "None provided":
                claims.append(claim)
        elif line and len(line) > 10 and not line.isupper() and not line.endswith(':'):
            # Other meaningful lines that aren't section headers
            # Check if it's a standard section header
            line_lower = line.lower().replace(':', '').strip()
            if line_lower not in standard_headers:
                claims.append(line)

    return [claim for claim in claims if claim and len(claim) > 5]

def evaluate_summary(transcript, summary):
    # Extract individual claims instead of using sentence tokenization
    summary_claims = extract_claims(summary)
    transcript_sents = sent_tokenize(transcript)

    print(transcript_sents)

    # print(f"Evaluating {len(summary_claims)} claims from summary...")

    # Faithfulness (summary → transcript)
    faithful_count = 0
    for i, claim in enumerate(summary_claims):
        print(f"\nClaim {i+1}: {claim}")
        result = check_support(transcript, claim, mode="faithfulness")
        print(f"Result: {result}")
        if result == "yes":
            faithful_count += 1

    faithfulness = (faithful_count / len(summary_claims)) * 100 if summary_claims else 0
    hallucination = 100 - faithfulness

    # Completeness (transcript → summary) - Show individual claims being evaluated
    covered_count = 0.0
    print(f"\nCompleteness evaluation - checking {len(transcript_sents)} transcript sentences:")
    for i, t in enumerate(transcript_sents):
        print(f"\nTranscript sentence {i+1}: {t}")
        result = check_support(summary, t, mode="completeness")
        print(f"Result: {result}")
        if result == "yes":
            covered_count += 1.0
        elif result == "partially":
            covered_count += 0.5
    completeness = (covered_count / len(transcript_sents)) * 100

    return {
        "Faithfulness": round(faithfulness, 2),
        "Hallucination": round(hallucination, 2),
        "Completeness": round(completeness, 2),
        "Total_Claims": len(summary_claims),
        "Faithful_Claims": faithful_count
    }

results = evaluate_summary(transcript, summary)
print(results)

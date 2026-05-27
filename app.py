from flask import Flask, render_template, request, jsonify
from flask_socketio import SocketIO, emit
import os
import secrets
# AWS imports - make optional
try:
    import boto3
    BOTO3_AVAILABLE = True
    print("✅ boto3 imported successfully")
except (ImportError, PermissionError) as e:
    BOTO3_AVAILABLE = False
    boto3 = None
    print(f"⚠️ boto3 not available: {e}. AWS features will be disabled.")
import uuid
import time
import datetime
import re
import json
import base64
from pathlib import Path
from dotenv import load_dotenv
from jiwer import wer, Compose, ToLowerCase, RemovePunctuation, RemoveMultipleSpaces, Strip
from werkzeug.utils import secure_filename
import nltk
from nltk.stem import WordNetLemmatizer
from nltk.tokenize import word_tokenize
import docx
import PyPDF2
import asyncio
from collections import deque
from typing import Deque, Optional
import requests
import queue

# AssemblyAI imports
try:
    import assemblyai as aai
    ASSEMBLYAI_AVAILABLE = True
    print("✅ AssemblyAI SDK imported successfully")
except ImportError:
    ASSEMBLYAI_AVAILABLE = False
    print("❌ AssemblyAI SDK not available. Install with: pip install assemblyai")

# Deepgram imports
try:
    from deepgram import Deepgram
    DEEPGRAM_AVAILABLE = True
    print("✅ Deepgram SDK imported successfully")
except ImportError:
    DEEPGRAM_AVAILABLE = False
    print("❌ Deepgram SDK not available. Install with: pip install deepgram-sdk")

# Gemini imports
try:
    import google.generativeai as genai
    GEMINI_AVAILABLE = True
    print("✅ Google Generative AI SDK imported successfully")
except ImportError:
    GEMINI_AVAILABLE = False
    print("❌ Google Generative AI SDK not available. Install with: pip install google-generativeai")

# AWS Transcribe Streaming imports
AWS_TRANSCRIBE_AVAILABLE = False
TranscribeStreamingClient = None
TranscriptResultStreamHandler = object
TranscriptEvent = object

try:
    from amazon_transcribe.client import TranscribeStreamingClient
    from amazon_transcribe.handlers import TranscriptResultStreamHandler
    from amazon_transcribe.model import TranscriptEvent
    AWS_TRANSCRIBE_AVAILABLE = True
    print("✅ AWS Transcribe SDK imported successfully")
except ImportError as e:
    print(f"❌ AWS Transcribe SDK import failed: {e}")
    print("💡 Please install with: pip install amazon-transcribe>=0.6.0")
    AWS_TRANSCRIBE_AVAILABLE = False
except Exception as e:
    print(f"❌ Unexpected error importing AWS Transcribe SDK: {e}")
    AWS_TRANSCRIBE_AVAILABLE = False

# AssemblyAI Streaming imports
try:
    import sounddevice as sd
    SOUNDDEVICE_AVAILABLE = True
    print("✅ Sounddevice imported successfully")
except ImportError:
    SOUNDDEVICE_AVAILABLE = False
    print("❌ Sounddevice not available. Install with: pip install sounddevice")

# Import threading for AssemblyAI streaming
import threading
import queue

# Add websockets import for Deepgram live streaming
import websockets

load_dotenv()

# NLTK setup
nltk_data_path = os.path.join(os.path.dirname(__file__), 'nltk_data')
nltk.data.path.append(nltk_data_path)

lemmatizer = WordNetLemmatizer()

app = Flask(__name__)
app.config['MAX_CONTENT_LENGTH'] = 25 * 1024 * 1024  # 25MB max file size
app.config['UPLOAD_FOLDER'] = 'temp_uploads'
app.config['SECRET_KEY'] = os.getenv('FLASK_SECRET_KEY') or secrets.token_hex(32)

# Initialize SocketIO for real-time communication
socketio = SocketIO(app, cors_allowed_origins="*")

# Dictionary to store active streaming sessions
active_streaming_sessions = {}

# Helper to find session by client SID
def find_session_id_by_sid(sid):
    # Check AWS sessions first
    for session_id, session in active_streaming_sessions.items():
        if session.get('client_sid') == sid:
            return session_id

    # Check AssemblyAI sessions
    for session_id, session in assemblyai_streaming_sessions.items():
        if session.get('client_sid') == sid:
            return session_id

    return None

# Create upload folder if it doesn't exist
os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)
os.makedirs('output', exist_ok=True)

# AWS Configuration
AWS_REGION = os.getenv("AWS_REGION", "us-east-1")
S3_BUCKET = os.getenv("S3_BUCKET", "humz-ambient-ai")
DATA_ACCESS_ROLE_ARN = os.getenv("DATA_ACCESS_ROLE_ARN", "arn:aws:iam::000000000000:role/service-role/AmazonTranscribeServiceRole-HealthScribe-Example")

# SageMaker Whisper Endpoint Configuration
SAGEMAKER_ENDPOINT_NAME = "whisper-endpoint-101"
SAGEMAKER_ENDPOINT_ARN = "arn:aws:sagemaker:us-east-1:000000000000:endpoint/whisper-endpoint-example"
WHISPER_S3_BUCKET = "ambient-ai-whisper-artifacts"  # Separate bucket for Whisper

# AssemblyAI Configuration
ASSEMBLYAI_API_KEY = os.getenv('ASSEMBLYAI_API_KEY', 'your-assemblyai-api-key-here')
ASSEMBLYAI_BASE_URL = 'https://api.assemblyai.com/v2'

# Deepgram Configuration
DEEPGRAM_API_KEY = os.getenv('DEEPGRAM_API_KEY', 'your-deepgram-api-key-here')
deepgram_client = None
if DEEPGRAM_AVAILABLE and DEEPGRAM_API_KEY != 'your-deepgram-api-key-here':
    try:
        # For Deepgram SDK v3, use the new initialization method
        from deepgram import DeepgramClient
        deepgram_client = DeepgramClient(DEEPGRAM_API_KEY)
        print("✅ Deepgram client initialized successfully (v3)")
    except Exception as e:
        print(f"❌ Failed to initialize Deepgram client (v3): {e}")
        deepgram_client = None

# Gemini Configuration
GEMINI_API_KEY = os.getenv('GEMINI_API_KEY', 'your-gemini-api-key-here')
gemini_client = None
if GEMINI_AVAILABLE and GEMINI_API_KEY != 'your-gemini-api-key-here':
    try:
        genai.configure(api_key=GEMINI_API_KEY)
        gemini_client = True  # Just mark as available, create model dynamically
        print("✅ Gemini client initialized successfully")
    except Exception as e:
        print(f"❌ Failed to initialize Gemini client: {e}")
        gemini_client = None

# AWS Bedrock Configuration for Summary Generation
BEDROCK_AVAILABLE = False
if BOTO3_AVAILABLE:
    try:
        BEDROCK_AVAILABLE = True
        print("✅ AWS Bedrock available for summary generation")
    except Exception as e:
        print(f"⚠️ AWS Bedrock not available: {e}")

CLAUDE_37_SONNET_PROFILE_ARN = os.getenv('CLAUDE_37_SONNET_PROFILE_ARN', '')
NOVA_PRO_PROFILE_ARN = os.getenv('NOVA_PRO_PROFILE_ARN', '')

# OpenAI Configuration for Summary Generation
OPENAI_AVAILABLE = False
openai_client = None
openai = None
OPENAI_API_KEY = os.getenv('OPENAI_API_KEY', '')
if OPENAI_API_KEY:
    try:
        import openai as openai_lib
        openai = openai_lib
        openai_client = openai_lib.OpenAI(api_key=OPENAI_API_KEY)
        OPENAI_AVAILABLE = True
        print("✅ OpenAI available for summary generation")
    except ImportError:
        print("❌ OpenAI SDK not available. Install with: pip install openai")
    except Exception as e:
        print(f"⚠️ OpenAI initialization failed: {e}")

# Global variables for AssemblyAI streaming
assemblyai_streaming_sessions = {}
assemblyai_streaming_results = {}
assemblyai_streaming_latency_data = {}

# Global variables for Deepgram live streaming
class DeepgramTranscriptionManager:
    def __init__(self):
        self.active_connections = {}
        self.audio_queues = {}
        self.transcription_tasks = {}
        self.audio_cursors = {}  # Track audio cursor (X) for each client
        self.latency_data = {}   # Track latency measurements for each client
        self.last_interim_latency = {}  # Store last interim latency for final results

    def add_client(self, client_id):
        """Add a new client to the transcription manager."""
        if client_id not in self.audio_queues:
            self.audio_queues[client_id] = queue.Queue(maxsize=100)
            self.audio_cursors[client_id] = 0.0  # Initialize audio cursor
            self.latency_data[client_id] = []     # Initialize latency tracking
            print(f"Client {client_id} added to Deepgram transcription manager")

    def remove_client(self, client_id):
        """Remove a client and clean up resources."""
        if client_id in self.audio_queues:
            del self.audio_queues[client_id]
        if client_id in self.active_connections:
            del self.active_connections[client_id]
        if client_id in self.transcription_tasks:
            # Thread objects don't have .done() method, just remove the reference
            del self.transcription_tasks[client_id]
        if client_id in self.audio_cursors:
            del self.audio_cursors[client_id]
        if client_id in self.latency_data:
            del self.latency_data[client_id]
        if client_id in self.last_interim_latency:
            del self.last_interim_latency[client_id]
        print(f"Client {client_id} removed from Deepgram transcription manager")

# Initialize Deepgram transcription manager
deepgram_transcription_manager = DeepgramTranscriptionManager()

# Text Normalization
jiwer_transform = Compose([
    ToLowerCase(),
    RemovePunctuation(),
    RemoveMultipleSpaces(),
    Strip()
])

def strip_speaker_labels_healthscribe(text: str) -> str:
    """Remove HealthScribe-specific speaker labels"""
    # Remove HealthScribe speaker label patterns:
    # - "Doctor:", "Patient:"
    # - "CLINICIAN_1:", "PATIENT_1:", etc.
    patterns = [
        r"^(Doctor|Patient):\s*",                    # Doctor:, Patient:
        r"\b(Doctor|Patient):\s*",                   # Mid-line Doctor/Patient
        r"^(CLINICIAN_\d+|PATIENT_\d+):\s*",         # CLINICIAN_1:, PATIENT_1:
        r"\b(CLINICIAN_\d+|PATIENT_\d+):\s*",        # Mid-line clinical labels
    ]

    for pattern in patterns:
        text = re.sub(pattern, "", text, flags=re.MULTILINE)

    return text

def strip_speaker_labels_general(text: str) -> str:
    """Remove all types of speaker labels with comprehensive pattern matching"""
    if not text:
        return text

    # First, let's see what we're working with
    print(f"🔧 SPEAKER LABEL REMOVAL DEBUG:")
    print(f"   Input text preview: '{text[:200]}...'")

    # Split into lines for line-by-line processing
    lines = text.split('\n')
    processed_lines = []

    for line in lines:
        original_line = line.strip()
        if not original_line:
            continue

        # Apply all speaker label removal patterns
        cleaned_line = original_line

        # Pattern 1: "Speaker X:" (with any letter/number)
        cleaned_line = re.sub(r'^Speaker\s+[A-Za-z0-9]+:\s*', '', cleaned_line)
        cleaned_line = re.sub(r'\bSpeaker\s+[A-Za-z0-9]+:\s*', '', cleaned_line)

        # Pattern 2: "spk_X:" variations
        cleaned_line = re.sub(r'^spk_?[A-Za-z0-9]+:\s*', '', cleaned_line)
        cleaned_line = re.sub(r'\bspk_?[A-Za-z0-9]+:\s*', '', cleaned_line)

        # Pattern 3: "Doctor:", "Patient:", etc.
        cleaned_line = re.sub(r'^(Doctor|Patient):\s*', '', cleaned_line)
        cleaned_line = re.sub(r'\b(Doctor|Patient):\s*', '', cleaned_line)

        # Pattern 4: "CLINICIAN_X:", "PATIENT_X:"
        cleaned_line = re.sub(r'^(CLINICIAN_\d+|PATIENT_\d+):\s*', '', cleaned_line)
        cleaned_line = re.sub(r'\b(CLINICIAN_\d+|PATIENT_\d+):\s*', '', cleaned_line)

        # Pattern 5: Just numbers "1:", "2:", etc.
        cleaned_line = re.sub(r'^\d+:\s*', '', cleaned_line)

        # If the line changed, show what was removed
        if cleaned_line != original_line:
            print(f"   Removed speaker label: '{original_line}' → '{cleaned_line}'")

        if cleaned_line.strip():
            processed_lines.append(cleaned_line.strip())

    # Join back with spaces
    result = ' '.join(processed_lines)

    print(f"   Output text preview: '{result[:200]}...'")
    print(f"   Characters removed: {len(text) - len(result)}")

    return result

def calculate_word_wer(reference, hypothesis):
    """Calculate Word Error Rate using editdistance (industry standard)"""
    try:
        import editdistance
    except ImportError:
        print("⚠️ editdistance not installed, falling back to jiwer")
        from jiwer import wer
        return wer(reference, hypothesis)

    ref_words = reference.split()      # Ground truth words
    hyp_words = hypothesis.split()     # Transcribed words

    if len(ref_words) == 0:
        return 1.0 if len(hyp_words) > 0 else 0.0

    # Use editdistance library to calculate Levenshtein distance
    distance = editdistance.eval(ref_words, hyp_words)
    return distance / len(ref_words)

def normalize(text: str, mode='general') -> str:
    """Industry-standard text normalization for accuracy measurement"""
    if mode == 'healthscribe':
        text = strip_speaker_labels_healthscribe(text)
    else:
        text = strip_speaker_labels_general(text)

    # Remove parenthetical notes: (cough), (pause), etc.
    text = re.sub(r"\([^)]*\)", "", text)

    # Remove markdown symbols: *, _, #, `, ~
    text = re.sub(r"[*_#>`~]", "", text)

    # Normalize quotes and dashes
    text = text.replace("—", " ").replace("–", " ")
    text = text.replace(""", '"').replace(""", '"')
    text = text.replace("'", "'").replace("'", "'")

    # Store text before punctuation removal for debug
    text_before_punct = text

    # **CRITICAL FIX**: Remove ALL punctuation for fair comparison
    # This is the industry standard for WER calculation
    import string
    text = text.translate(str.maketrans('', '', string.punctuation))

    print(f"🔧 PUNCTUATION REMOVAL:")
    print(f"   Before: '{text_before_punct[:100]}...'")
    print(f"   After:  '{text[:100]}...'")

    # Convert to lowercase and normalize whitespace
    text = re.sub(r'\s+', ' ', text).strip().lower()

    return text

def extract_speaker_info(alternative):
    """
    Pulls speaker info from a Deepgram alternative object, if available.
    Returns a string like 'Speaker 1: ' or '' if no speaker detected.
    """
    if not alternative:
        return ""

    # Check if words array exists and has speaker information
    words = alternative.get("words", [])
    if words:
        # Get speaker from the first word (most reliable)
        first_speaker = words[0].get("speaker", None)
        if first_speaker is not None:
            return f"Speaker {first_speaker}: "

    # Fallback to alternative-level speaker if available
    speaker = alternative.get("speaker", None)
    if speaker is not None:
        return f"Speaker {speaker}: "

    return ""

def lemmatize_text(text: str) -> str:
    tokens = word_tokenize(text)
    lemmas = [lemmatizer.lemmatize(token) for token in tokens]
    return " ".join(lemmas)

def extract_text_from_file(uploaded_file):
    if uploaded_file is None:
        return ""
    name = uploaded_file.filename.lower()
    if name.endswith(".txt") or name.endswith(".md"):
        return uploaded_file.read().decode("utf-8")
    elif name.endswith(".pdf"):
        pdf_reader = PyPDF2.PdfReader(uploaded_file)
        text = ""
        for page in pdf_reader.pages:
            text += page.extract_text() or ""
        return text
    elif name.endswith(".docx"):
        doc = docx.Document(uploaded_file)
        return "\n".join([para.text for para in doc.paragraphs])
    else:
        return ""

def compute_accuracy(ground_truth: str, transcribed: str, mode='general'):
    """
    Industry-standard accuracy calculation using Word Error Rate (WER)

    Args:
        ground_truth: Reference text from ground truth file
        transcribed: Transcribed text from audio processing
        mode: 'general' or 'healthscribe' for different speaker label handling

    Returns:
        tuple: (accuracy, wer, normalized_ground_truth, normalized_transcript)
    """
    # Store original texts for display
    original_ground = ground_truth.strip()
    original_transcribed = transcribed.strip()

    print(f"\n🔍 ACCURACY CALCULATION DEBUG:")
    print(f"   Mode: {mode}")
    print(f"   Original ground truth length: {len(original_ground)} chars")
    print(f"   Original transcript length: {len(original_transcribed)} chars")
    print(f"   Ground truth preview: '{original_ground[:100]}...'")
    print(f"   Transcript preview: '{original_transcribed[:100]}...'")

    # Normalize both texts using industry-standard approach
    ground_clean = normalize(ground_truth, mode=mode)
    transcribed_clean = normalize(transcribed, mode=mode)

    print(f"\n🧹 AFTER NORMALIZATION:")
    print(f"   Normalized ground truth length: {len(ground_clean)} chars")
    print(f"   Normalized transcript length: {len(transcribed_clean)} chars")
    print(f"   Normalized ground truth: '{ground_clean}'")
    print(f"   Normalized transcript: '{transcribed_clean}'")

    # Calculate Word Error Rate using industry-standard method
    word_wer = calculate_word_wer(ground_clean, transcribed_clean)
    word_accuracy = (1 - word_wer) * 100

    # Word-level analysis
    ground_words = ground_clean.split()
    transcript_words = transcribed_clean.split()

    print(f"\n📊 WER CALCULATION:")
    print(f"   Ground truth words: {len(ground_words)} - {ground_words}")
    print(f"   Transcript words: {len(transcript_words)} - {transcript_words}")
    print(f"   WER: {word_wer:.4f} ({word_wer * 100:.2f}%)")
    print(f"   Accuracy: {word_accuracy:.2f}%")

    # Show word differences
    if ground_words != transcript_words:
        print(f"\n🔍 WORD DIFFERENCES:")
        max_len = max(len(ground_words), len(transcript_words))
        for i in range(max_len):
            gt_word = ground_words[i] if i < len(ground_words) else "[MISSING]"
            tr_word = transcript_words[i] if i < len(transcript_words) else "[EXTRA]"
            if gt_word != tr_word:
                print(f"   Position {i}: '{gt_word}' vs '{tr_word}' ❌")
            else:
                print(f"   Position {i}: '{gt_word}' ✅")
    else:
        print(f"\n✅ PERFECT MATCH: All words identical!")

    print(f"========================================\n")

    return word_accuracy, word_wer, ground_clean, transcribed_clean

# AWS S3 Helpers
def upload_to_s3_if_needed(local_path, bucket, key, region=AWS_REGION):
    if not BOTO3_AVAILABLE or boto3 is None:
        raise Exception("boto3 is not available. AWS features are disabled.")
    try:
        s3 = boto3.client("s3", region_name=region)
        try:
            s3.head_object(Bucket=bucket, Key=key)
            return False  # Already exists
        except:
            s3.upload_file(local_path, bucket, key)
            return True
    except Exception as e:
        raise Exception(f"S3 upload failed: {str(e)}")

def download_from_s3(bucket, key, local_path, region=AWS_REGION):
    if not BOTO3_AVAILABLE or boto3 is None:
        raise Exception("boto3 is not available. AWS features are disabled.")
    s3 = boto3.client("s3", region_name=region)
    Path(local_path).parent.mkdir(exist_ok=True, parents=True)
    s3.download_file(bucket, key, local_path)

# AWS Transcribe (Standard)
def run_aws_transcribe(audio_path):
    if not BOTO3_AVAILABLE or boto3 is None:
        raise Exception("boto3 is not available. AWS Transcribe features are disabled.")
    try:
        client = boto3.client("transcribe", region_name=AWS_REGION)
        job_name = f"aws-{datetime.datetime.now().strftime('%Y%m%d-%H%M%S')}-{str(uuid.uuid4())[:8]}"
        s3_key = f"streamlit_uploads/{Path(audio_path).name}"
        upload_to_s3_if_needed(audio_path, S3_BUCKET, s3_key)
        media_uri = f"s3://{S3_BUCKET}/{s3_key}"
        client.start_transcription_job(
            TranscriptionJobName=job_name,
            Media={"MediaFileUri": media_uri},
            MediaFormat=Path(audio_path).suffix[1:],
            LanguageCode="en-US",
            OutputBucketName=S3_BUCKET,
            Settings={
                "ShowSpeakerLabels": True,
                "MaxSpeakerLabels": 2,
                "ChannelIdentification": False
            }
        )
        # Poll for completion
        while True:
            status = client.get_transcription_job(TranscriptionJobName=job_name)["TranscriptionJob"]["TranscriptionJobStatus"]
            if status in ("COMPLETED", "FAILED"):
                break
            time.sleep(10)
        if status == "FAILED":
            return "[AWS Transcribe job failed]"
        # Download transcript
        s3_json_key = f"{job_name}.json"
        local_json = f"output/{job_name}.json"
        download_from_s3(S3_BUCKET, s3_json_key, local_json)
        try:
            with open(local_json) as f:
                data = json.load(f)
            return data["results"]["transcripts"][0]["transcript"]
        except (json.JSONDecodeError, KeyError, IndexError) as e:
            return f"[AWS Transcribe Error: Invalid JSON response - {str(e)}]"
    except Exception as e:
        return f"[AWS Transcribe Error: {str(e)}]"

# HealthScribe Transcript Formatting
def format_healthscribe_transcription(transcription_path):
    try:
        data = json.loads(Path(transcription_path).read_text())
    except Exception as e:
        return f"Error reading transcription: {e}"

    conversation = data.get("Conversation", {})
    transcript_segments = conversation.get("TranscriptSegments", [])

    if not transcript_segments:
        return "# 🎤 Transcript\n\n_No transcript segments found._"

    lines = []
    for item in transcript_segments:
        content = item.get("Content", "")
        participant = item.get("ParticipantDetails", {}).get("ParticipantRole")
        if not participant or not content or not content.strip():
            continue
        lines.append(f"{participant}: {content}")
    if len(lines) == 1:
        lines.append("_No speaker-attributed transcript segments found._")

    transcript = "\n\n".join(lines)

    # Return just the transcript string
    return transcript

def extract_healthscribe_summary(data):
    """Extract summary from HealthScribe data"""
    try:
        # Look for summary in different possible locations
        conversation = data.get("Conversation", {})

        # Check for ClinicalDocumentation
        clinical_docs = conversation.get("ClinicalDocumentation", [])
        if clinical_docs:
            for doc in clinical_docs:
                if doc.get("Type") == "SUMMARY":
                    return doc.get("Content", "")

        # Check for MedicalScribeOutput
        medical_output = data.get("MedicalScribeOutput", {})
        if medical_output:
            summary = medical_output.get("Summary", "")
            if summary:
                return summary

        # Check for any summary-like content in the data
        for key, value in data.items():
            if isinstance(value, dict) and "summary" in str(value).lower():
                if "summary" in value:
                    return value["summary"]

        return "No summary available in HealthScribe output."

    except Exception as e:
        return f"Error extracting summary: {str(e)}"

def extract_summary_from_file(summary_data):
    """Extract summary from the separate summary.json file and format as SOAP notes"""
    try:
        print(f"Summary data keys: {list(summary_data.keys())}")
        print(f"Summary data structure: {json.dumps(summary_data, indent=2)[:500]}...")

        # First, extract the raw summary content
        raw_summary = extract_raw_summary(summary_data)
        print(f"Extracted summary length: {len(raw_summary)}")
        print(f"Extracted summary preview: {raw_summary[:200]}...")

        # Then format it as structured SOAP notes
        formatted_summary = format_as_soap_notes(raw_summary, summary_data)

        return formatted_summary

    except Exception as e:
        return f"Error extracting summary from file: {str(e)}"

def extract_raw_summary(summary_data):
    """Extract raw summary content from various possible structures"""
    try:
        print(f"Extracting raw summary from data with keys: {list(summary_data.keys())}")

        # Pattern 1: Direct summary field
        if "summary" in summary_data:
            print("Found direct 'summary' field")
            return summary_data["summary"]

        # Pattern 2: HealthScribe ClinicalDocumentation with Sections structure
        if "ClinicalDocumentation" in summary_data:
            print("Found ClinicalDocumentation section")
            clinical_docs = summary_data["ClinicalDocumentation"]

            if isinstance(clinical_docs, dict) and "Sections" in clinical_docs:
                print("Found Sections in ClinicalDocumentation")
                sections = clinical_docs["Sections"]
                if isinstance(sections, list):
                    summary_parts = []
                    for section in sections:
                        section_name = section.get("SectionName", "")
                        summary_list = section.get("Summary", [])

                        if summary_list and isinstance(summary_list, list):
                            section_content = []
                            for summary_item in summary_list:
                                if isinstance(summary_item, dict):
                                    summarized_segment = summary_item.get("SummarizedSegment", "")
                                    if summarized_segment:
                                        section_content.append(summarized_segment)

                            if section_content:
                                # Map section names to SOAP format and add data-section attribute
                                soap_section_name = map_section_to_soap(section_name)
                                summary_parts.append(f"## {soap_section_name}\n{'. '.join(section_content)}")

                    if summary_parts:
                        return "\n\n".join(summary_parts)

            # Fallback: Check for old ClinicalDocumentation structure
            if isinstance(clinical_docs, list):
                for doc in clinical_docs:
                    doc_type = doc.get("Type", "")
                    print(f"Checking clinical doc type: {doc_type}")
                    if doc_type == "SUMMARY":
                        return doc.get("Content", "")
            elif isinstance(clinical_docs, dict):
                doc_type = clinical_docs.get("Type", "")
                print(f"Checking clinical doc type: {doc_type}")
                if doc_type == "SUMMARY":
                    return clinical_docs.get("Content", "")

        # Pattern 3: Summary in MedicalScribeOutput
        if "MedicalScribeOutput" in summary_data:
            print("Found MedicalScribeOutput section")
            medical_output = summary_data["MedicalScribeOutput"]
            if isinstance(medical_output, dict):
                for key, value in medical_output.items():
                    print(f"Checking MedicalScribeOutput key: {key}")
                    if key.lower() in ["summary", "clinical_summary", "medical_summary"] and isinstance(value, str):
                        return value

        # Pattern 4: Look for any content that might be a summary
        for key, value in summary_data.items():
            print(f"Checking key: {key}, type: {type(value)}")
            if isinstance(value, str) and len(value) > 50:  # Likely a summary if it's a long string
                print(f"Found potential summary in key: {key}")
                return value
            elif isinstance(value, dict):
                # Recursively search in nested objects
                nested_summary = extract_raw_summary(value)
                if nested_summary and nested_summary != "No summary available in HealthScribe output.":
                    return nested_summary
            elif isinstance(value, list) and len(value) > 0:
                # Check if it's a list of documents
                for item in value:
                    if isinstance(item, dict):
                        nested_summary = extract_raw_summary(item)
                        if nested_summary and nested_summary != "No summary available in HealthScribe output.":
                            return nested_summary

        print("No summary content found in any expected location")
        # As a last resort, return the entire JSON content formatted
        return f"Raw HealthScribe Summary Data:\n\n{json.dumps(summary_data, indent=2)}"

    except Exception as e:
        print(f"Error extracting raw summary: {e}")
        return f"Error extracting raw summary: {str(e)}"

def format_as_soap_notes(raw_summary, full_data):
    """Format the summary as structured SOAP notes"""
    try:
        # Try to extract structured data first
        structured_summary = extract_structured_soap_data(full_data)
        if structured_summary:
            return structured_summary

        # If no structured data, parse the raw text
        return parse_raw_text_as_soap(raw_summary)

    except Exception as e:
        return f"Error formatting SOAP notes: {str(e)}"

def extract_structured_soap_data(full_data):
    """Extract structured SOAP data from HealthScribe output"""
    try:
        soap_notes = []

        # Look for structured clinical documentation with Sections structure
        if "ClinicalDocumentation" in full_data:
            clinical_docs = full_data["ClinicalDocumentation"]

            # Handle new HealthScribe structure with Sections
            if isinstance(clinical_docs, dict) and "Sections" in clinical_docs:
                sections = clinical_docs["Sections"]
                if isinstance(sections, list):
                    for section in sections:
                        section_name = section.get("SectionName", "")
                        summary_list = section.get("Summary", [])

                        if summary_list and isinstance(summary_list, list):
                            section_content = []
                            for summary_item in summary_list:
                                if isinstance(summary_item, dict):
                                    summarized_segment = summary_item.get("SummarizedSegment", "")
                                    if summarized_segment:
                                        section_content.append(summarized_segment)

                            if section_content:
                                # Map section names to SOAP format
                                soap_section_name = map_section_to_soap(section_name)
                                soap_notes.append(f"## {soap_section_name}\n{'. '.join(section_content)}\n")

            # Handle old ClinicalDocumentation structure
            elif isinstance(clinical_docs, list):
                for doc in clinical_docs:
                    doc_type = doc.get("Type", "").upper()
                    content = doc.get("Content", "")

                    if doc_type in ["SUBJECTIVE", "OBJECTIVE", "ASSESSMENT", "PLAN"]:
                        soap_notes.append(f"## {doc_type}\n{content}\n")
                    elif doc_type == "SUMMARY":
                        soap_notes.append(f"## CLINICAL SUMMARY\n{content}\n")
                    elif doc_type in ["CHIEF_COMPLAINT", "HISTORY", "PHYSICAL_EXAM", "DIAGNOSIS", "TREATMENT"]:
                        soap_notes.append(f"## {doc_type.replace('_', ' ').title()}\n{content}\n")

        # Look for medical scribe output
        if "MedicalScribeOutput" in full_data:
            medical_output = full_data["MedicalScribeOutput"]

            # Check for structured sections
            for key, value in medical_output.items():
                if isinstance(value, str) and value.strip():
                    if key.upper() in ["SUBJECTIVE", "OBJECTIVE", "ASSESSMENT", "PLAN", "SUMMARY"]:
                        soap_notes.append(f"## {key.upper()}\n{value}\n")
                    elif key.upper() in ["CHIEF_COMPLAINT", "HISTORY_OF_PRESENT_ILLNESS", "PHYSICAL_EXAMINATION", "DIAGNOSIS", "TREATMENT_PLAN"]:
                        soap_notes.append(f"## {key.replace('_', ' ').title()}\n{value}\n")

        if soap_notes:
            return "\n".join(soap_notes)

        return None

    except Exception as e:
        print(f"Error extracting structured SOAP data: {e}")
        return None

def map_section_to_soap(section_name):
    """Map HealthScribe section names to SOAP format"""
    section_mapping = {
        "CHIEF_COMPLAINT": "CHIEF COMPLAINT",
        "HISTORY_OF_PRESENT_ILLNESS": "HISTORY OF PRESENT ILLNESS",
        "PHYSICAL_EXAMINATION": "PHYSICAL EXAMINATION",
        "ASSESSMENT": "ASSESSMENT",
        "PLAN": "PLAN",
        "DIAGNOSIS": "DIAGNOSIS",
        "TREATMENT": "TREATMENT PLAN",
        "MEDICATIONS": "MEDICATIONS",
        "ALLERGIES": "ALLERGIES",
        "VITAL_SIGNS": "VITAL SIGNS",
        "LABORATORY_RESULTS": "LABORATORY RESULTS",
        "IMAGING": "IMAGING STUDIES",
        "PROCEDURES": "PROCEDURES",
        "FOLLOW_UP": "FOLLOW UP"
    }

    return section_mapping.get(section_name, section_name.replace('_', ' ').title())

def parse_raw_text_as_soap(raw_text):
    """Parse raw text and format it as SOAP notes"""
    try:
        if not raw_text or raw_text.strip() == "":
            return "## CLINICAL SUMMARY\nNo summary content available."

        # Common SOAP section patterns
        soap_patterns = {
            r'\b(subjective|s:)\b': 'SUBJECTIVE',
            r'\b(objective|o:)\b': 'OBJECTIVE',
            r'\b(assessment|a:)\b': 'ASSESSMENT',
            r'\b(plan|p:)\b': 'PLAN',
            r'\b(chief complaint|cc:)\b': 'CHIEF COMPLAINT',
            r'\b(history|hpi:)\b': 'HISTORY OF PRESENT ILLNESS',
            r'\b(physical exam|pe:)\b': 'PHYSICAL EXAMINATION',
            r'\b(diagnosis|dx:)\b': 'DIAGNOSIS',
            r'\b(treatment|tx:)\b': 'TREATMENT PLAN'
        }

        # Try to identify sections in the text
        sections = []
        current_section = "CLINICAL SUMMARY"
        current_content = []

        lines = raw_text.split('\n')

        for line in lines:
            line_lower = line.lower().strip()

            # Check if this line starts a new section
            section_found = False
            for pattern, section_name in soap_patterns.items():
                if re.search(pattern, line_lower):
                    # Save previous section
                    if current_content:
                        sections.append(f"## {current_section}\n" + "\n".join(current_content))

                    # Start new section
                    current_section = section_name
                    current_content = []
                    section_found = True
                    break

            if not section_found and line.strip():
                current_content.append(line)

        # Add the last section
        if current_content:
            sections.append(f"## {current_section}\n" + "\n".join(current_content))

        if sections:
            return "\n\n".join(sections)
        else:
            # If no sections found, format as a single summary
            return f"## CLINICAL SUMMARY\n{raw_text}"

    except Exception as e:
        print(f"Error parsing raw text as SOAP: {e}")
        return f"## CLINICAL SUMMARY\n{raw_text}"

def extract_healthscribe_evidence_mapping(transcript_path, summary_path):
    """
    Extract evidence mappings from HealthScribe transcript and summary JSONs.
    Returns a mapping structure that links summary text to transcript segments.
    """
    try:
        # Load transcript data
        with open(transcript_path, 'r') as f:
            transcript_data = json.load(f)

        # Load summary data
        with open(summary_path, 'r') as f:
            summary_data = json.load(f)

        # Extract transcript segments from transcript
        conversation = transcript_data.get("Conversation", {})
        transcript_segments = conversation.get("TranscriptSegments", [])

        # Create segment ID to content mapping
        segment_mapping = {}
        for segment in transcript_segments:
            segment_id = segment.get("SegmentId")
            content = segment.get("Content", "")
            if segment_id and content:
                segment_mapping[segment_id] = content

        print(f"Created mapping for {len(segment_mapping)} transcript segments")

        # Extract evidence links from summary
        evidence_mappings = []
        clinical_docs = summary_data.get("ClinicalDocumentation", {})
        sections = clinical_docs.get("Sections", [])

        for section in sections:
            section_name = section.get("SectionName", "")
            summary_items = section.get("Summary", [])

            for summary_item in summary_items:
                summarized_segment = summary_item.get("SummarizedSegment", "")
                evidence_links = summary_item.get("EvidenceLinks", [])

                if summarized_segment and evidence_links:
                    # Find corresponding transcript segments
                    linked_segments = []
                    for link in evidence_links:
                        segment_id = link.get("SegmentId")
                        if segment_id in segment_mapping:
                            linked_segments.append({
                                "segment_id": segment_id,
                                "content": segment_mapping[segment_id]
                            })

                    evidence_mappings.append({
                        "section": section_name,
                        "summary_text": summarized_segment,
                        "segment_ids": [link.get("SegmentId") for link in evidence_links],
                        "transcript_segments": linked_segments
                    })

        print(f"Created {len(evidence_mappings)} evidence mappings")

        return {
            "evidence_mappings": evidence_mappings,
            "segment_mapping": segment_mapping,
            "total_mappings": len(evidence_mappings)
        }

    except Exception as e:
        print(f"Error extracting HealthScribe evidence mapping: {str(e)}")
        return None

# HealthScribe Transcription
def run_healthscribe_transcription(audio_path):
    if not BOTO3_AVAILABLE or boto3 is None:
        raise Exception("boto3 is not available. HealthScribe features are disabled.")
    try:
        client = boto3.client("transcribe", region_name=AWS_REGION)
        job_name = f"hs-{datetime.datetime.now().strftime('%Y%m%d-%H%M%S')}-{str(uuid.uuid4())[:8]}"
        s3_key = f"streamlit_uploads/{Path(audio_path).name}"
        upload_to_s3_if_needed(audio_path, S3_BUCKET, s3_key)
        media_uri = f"s3://{S3_BUCKET}/{s3_key}"
        client.start_medical_scribe_job(
            MedicalScribeJobName=job_name,
            Media={"MediaFileUri": media_uri},
            OutputBucketName=S3_BUCKET,
            DataAccessRoleArn=DATA_ACCESS_ROLE_ARN,
            Settings={
                "ShowSpeakerLabels": True,
                "MaxSpeakerLabels": 2,
                "ChannelIdentification": False
            }
        )
        while True:
            status = client.get_medical_scribe_job(MedicalScribeJobName=job_name)["MedicalScribeJob"]["MedicalScribeJobStatus"]
            if status in ("COMPLETED", "FAILED"):
                break
            time.sleep(15)
        if status == "FAILED":
            return {"transcript": "[HealthScribe job failed]", "summary": "", "evidence_mapping": None}

        # Download transcript
        transcript_key = f"{job_name}/transcript.json"
        local_transcript = f"output/{job_name}_transcript.json"
        download_from_s3(S3_BUCKET, transcript_key, local_transcript)

        # Download summary
        summary_key = f"{job_name}/summary.json"
        local_summary = f"output/{job_name}_summary.json"
        summary_downloaded = False
        try:
            download_from_s3(S3_BUCKET, summary_key, local_summary)
            summary_downloaded = True
        except Exception as e:
            print(f"Summary download failed: {str(e)}")

        try:
            formatted_transcript = format_healthscribe_transcription(local_transcript)

            # Extract summary if available
            summary_content = ""
            evidence_mapping = None
            if summary_downloaded:
                # Load summary data from file
                with open(local_summary, 'r') as f:
                    summary_data = json.load(f)
                summary_content = extract_summary_from_file(summary_data)
                # Extract evidence mapping
                evidence_mapping = extract_healthscribe_evidence_mapping(local_transcript, local_summary)

            return {
                "transcript": formatted_transcript,
                "summary": summary_content,
                "evidence_mapping": evidence_mapping
            }
        except Exception as e:
            return {
                "transcript": f"[HealthScribe Error: Failed to format transcript - {str(e)}]",
                "summary": "",
                "evidence_mapping": None
            }
    except Exception as e:
        return {
            "transcript": f"[HealthScribe Error: {str(e)}]",
            "summary": "",
            "evidence_mapping": None
        }

# Medical Transcribe (AWS Medical Transcription)
def run_medical_transcribe(audio_path):
    if not BOTO3_AVAILABLE or boto3 is None:
        raise Exception("boto3 is not available. Medical Transcribe features are disabled.")
    try:
        client = boto3.client("transcribe", region_name=AWS_REGION)
        job_name = f"med-{datetime.datetime.now().strftime('%Y%m%d-%H%M%S')}-{str(uuid.uuid4())[:8]}"
        s3_key = f"streamlit_uploads/{Path(audio_path).name}"
        upload_to_s3_if_needed(audio_path, S3_BUCKET, s3_key)
        media_uri = f"s3://{S3_BUCKET}/{s3_key}"
        client.start_medical_transcription_job(
            MedicalTranscriptionJobName=job_name,
            Media={"MediaFileUri": media_uri},
            MediaFormat=Path(audio_path).suffix[1:],
            LanguageCode="en-US",
            OutputBucketName=S3_BUCKET,
            Specialty="PRIMARYCARE",
            Type="CONVERSATION"
        )
        # Poll for completion with timeout (8 minutes max)
        max_wait_time = 480  # 8 minutes
        elapsed_time = 0
        while elapsed_time < max_wait_time:
            status = client.get_medical_transcription_job(MedicalTranscriptionJobName=job_name)["MedicalTranscriptionJob"]["TranscriptionJobStatus"]
            if status in ("COMPLETED", "FAILED"):
                break
            time.sleep(15)  # Check every 15 seconds
            elapsed_time += 15
        if status == "FAILED":
            return "[Medical Transcribe job failed]"
        if elapsed_time >= max_wait_time:
            return f"[Medical Transcribe Error: Job timed out after {max_wait_time} seconds. Job name: {job_name}]"
        # Download transcript
        s3_json_key = f"medical/{job_name}.json"
        local_json = f"output/{job_name}.json"
        download_from_s3(S3_BUCKET, s3_json_key, local_json)
        try:
            with open(local_json) as f:
                data = json.load(f)
            return data["results"]["transcripts"][0]["transcript"]
        except (json.JSONDecodeError, KeyError, IndexError) as e:
            return f"[Medical Transcribe Error: Invalid JSON response - {str(e)}]"
    except Exception as e:
        return f"[Medical Transcribe Error: {str(e)}]"

# SageMaker Whisper Endpoint
def run_sagemaker_whisper(audio_path):
    if not BOTO3_AVAILABLE or boto3 is None:
        raise Exception("boto3 is not available. SageMaker Whisper features are disabled.")
    try:
        from sagemaker import Session
        from sagemaker.predictor import Predictor
        from sagemaker.serializers import JSONSerializer

        # Initialize SageMaker session and predictor
        boto_session = boto3.Session(region_name=AWS_REGION)
        s3_client = boto_session.client("s3")
        sagemaker_session = Session(boto_session=boto_session)

        predictor = Predictor(
            endpoint_name=SAGEMAKER_ENDPOINT_NAME,
            serializer=JSONSerializer(),
            sagemaker_session=sagemaker_session,
        )

        # Upload audio file to Whisper S3 bucket
        audio_filename = Path(audio_path).name
        audio_ext = Path(audio_path).suffix.lower()

        # Check if audio format is supported
        supported_formats = ['.wav', '.mp3', '.m4a', '.flac', '.ogg']
        if audio_ext not in supported_formats:
            return f"[Unsupported audio format: {audio_ext}. Supported formats: {', '.join(supported_formats)}]"

        # Note: M4A files will be sent as-is to SageMaker endpoint
        # The endpoint should handle M4A format directly

        s3_key = f"sample-audio/{uuid.uuid4()}_{audio_filename}"

        try:
            s3_client.upload_file(audio_path, WHISPER_S3_BUCKET, s3_key)
        except Exception as e:
            return f"[S3 Upload Error: {str(e)}]"

        # Create S3 URI
        s3_uri = f"s3://{WHISPER_S3_BUCKET}/{s3_key}"

        # Prepare payload and call endpoint
        payload = {"audio_s3_uri": s3_uri}

        try:
            response = predictor.predict(payload)
            response_data = json.loads(response)
        except Exception as predict_error:
            # Try with raw boto3 client as fallback
            try:
                runtime_client = boto3.client("sagemaker-runtime", region_name=AWS_REGION)
                response = runtime_client.invoke_endpoint(
                    EndpointName=SAGEMAKER_ENDPOINT_NAME,
                    ContentType="application/json",
                    Body=json.dumps(payload)
                )
                response_data = json.loads(response["Body"].read().decode("utf-8"))
            except Exception as boto3_error:
                raise predict_error

        # Get transcription S3 URI from response
        transcription_s3_uri = response_data.get("transcription_s3_uri")
        if not transcription_s3_uri:
            return f"[SageMaker Whisper Error: No transcription_s3_uri in response: {response_data}]"

        # Extract transcription key from S3 URI
        transcription_key = transcription_s3_uri.replace(f"s3://{WHISPER_S3_BUCKET}/", "")

        # Download and read transcription
        try:
            transcription_response = s3_client.get_object(Bucket=WHISPER_S3_BUCKET, Key=transcription_key)
            transcription_data = json.loads(transcription_response['Body'].read().decode('utf-8'))
            transcript_text = transcription_data.get('text', '')

            # Clean up both files
            try:
                s3_client.delete_object(Bucket=WHISPER_S3_BUCKET, Key=s3_key)  # Original audio
                s3_client.delete_object(Bucket=WHISPER_S3_BUCKET, Key=transcription_key)  # Transcription
            except Exception as cleanup_error:
                pass



            return transcript_text

        except Exception as e:
            return f"[Error reading transcription: {str(e)}]"

    except Exception as e:
        # Clean up S3 file on error too
        try:
            s3_client.delete_object(Bucket=WHISPER_S3_BUCKET, Key=s3_key)
        except:
            pass



        # Log the specific error for debugging
        error_msg = str(e)
        if "ModelError" in error_msg:
            return f"[SageMaker Whisper Model Error: Check CloudWatch logs for details. Error: {error_msg}]"
        else:
            return f"[SageMaker Whisper Error: {error_msg}]"

# AssemblyAI Transcription (SLAM-1 Model)
def run_assemblyai_transcription(audio_path):
    """Transcribe audio using AssemblyAI with maximum accuracy settings and robust timeout handling"""
    if not ASSEMBLYAI_AVAILABLE:
        return "[AssemblyAI Error: SDK not available. Install with: pip install assemblyai]"

    if ASSEMBLYAI_API_KEY == 'your-assemblyai-api-key-here':
        return "[AssemblyAI Error: API key not configured. Set ASSEMBLYAI_API_KEY environment variable]"

    try:
        # Configure AssemblyAI with extended timeouts
        aai.settings.api_key = ASSEMBLYAI_API_KEY

        # Set longer timeout for API requests (10 minutes)
        import requests
        requests.adapters.DEFAULT_TIMEOUT = 600  # 10 minutes

        print(f"🎯 Starting AssemblyAI transcription with MAXIMUM ACCURACY and ROBUST TIMEOUT settings")

        # Create transcription config optimized for MAXIMUM accuracy
        config = aai.TranscriptionConfig(
            # Use BEST available model for highest accuracy
            speech_model=aai.SpeechModel.best,

            # Enable speaker diarization for proper formatting
            speaker_labels=True,

            # Critical accuracy settings
            format_text=True,           # Enable text formatting
            punctuate=True,             # Enable punctuation

            # Language settings
            language_code="en_us",      # Specific US English

            # Quality settings for maximum accuracy
            audio_start_from=0,         # Start from beginning
            audio_end_at=None,          # Process entire file
        )

        print(f"🔧 AssemblyAI MAXIMUM ACCURACY settings:")
        print(f"   Model: {config.speech_model}")
        print(f"   Format text: {config.format_text}")
        print(f"   Punctuate: {config.punctuate}")
        print(f"   Speaker labels: {config.speaker_labels}")
        print(f"   Language: {config.language_code}")

        # Create transcriber with custom settings
        transcriber = aai.Transcriber(config=config)

        print(f"📤 Uploading audio file: {audio_path}")

        # Start transcription with custom polling
        transcript = transcriber.transcribe(audio_path)

        print(f"⏳ Waiting for transcription to complete...")

        # Custom polling with extended timeout (15 minutes total)
        max_wait_time = 900  # 15 minutes
        poll_interval = 10   # Check every 10 seconds
        elapsed_time = 0

        while transcript.status in [aai.TranscriptStatus.queued, aai.TranscriptStatus.processing]:
            if elapsed_time >= max_wait_time:
                raise Exception(f"Transcription timed out after {max_wait_time} seconds")

            print(f"⏱️ Transcription status: {transcript.status} (elapsed: {elapsed_time}s)")
            time.sleep(poll_interval)
            elapsed_time += poll_interval

            # Refresh transcript status
            transcript = transcriber.get_transcript(transcript.id)

        # Check final status
        if transcript.status == aai.TranscriptStatus.error:
            raise Exception(f"Transcription failed: {transcript.error}")

        if transcript.status != aai.TranscriptStatus.completed:
            raise Exception(f"Unexpected transcript status: {transcript.status}")

        print(f"✅ AssemblyAI transcription completed successfully!")
        print(f"📊 Transcript ID: {transcript.id}")
        print(f"📊 Audio duration: {getattr(transcript, 'audio_duration', 'N/A')} seconds")
        print(f"📊 Confidence: {getattr(transcript, 'confidence', 'N/A')}")

        # Debug: Show complete transcript object structure
        print(f"🔍 TRANSCRIPT OBJECT DEBUG:")
        print(f"   Type: {type(transcript)}")
        print(f"   Available attributes: {[attr for attr in dir(transcript) if not attr.startswith('_')]}")

        # Check for different speaker-related attributes
        speaker_attrs = ['utterances', 'speaker_labels', 'speakers', 'words', 'segments']
        for attr in speaker_attrs:
            if hasattr(transcript, attr):
                value = getattr(transcript, attr)
                print(f"   {attr}: {type(value)} - {len(value) if hasattr(value, '__len__') and value else 'None/Empty'}")
            else:
                print(f"   {attr}: NOT FOUND")

        # Process speaker segments for better formatting
        speaker_segments = []
        print(f"🔍 SPEAKER DIARIZATION DEBUG:")
        print(f"   Transcript has utterances: {hasattr(transcript, 'utterances')}")

        if hasattr(transcript, 'utterances'):
            print(f"   Number of utterances: {len(transcript.utterances) if transcript.utterances else 0}")

            if transcript.utterances:
                for i, utterance in enumerate(transcript.utterances):
                    if utterance.text.strip():
                        print(f"   Utterance {i}: Speaker {utterance.speaker} - '{utterance.text[:50]}...'")
                        speaker_segments.append({
                            'speaker': f"Speaker {utterance.speaker}",
                            'text': utterance.text,
                            'start': utterance.start,
                            'end': utterance.end,
                            'confidence': getattr(utterance, 'confidence', 0.95)
                        })
            else:
                print(f"   ❌ utterances is None or empty")
        else:
            print(f"   ❌ No utterances attribute found")

        print(f"   Total speaker segments created: {len(speaker_segments)}")

        # For accuracy testing, we want clean text without speaker prefixes
        # But for display, we'll format with speakers
        raw_transcript = transcript.text  # Clean text without speaker labels

        print(f"📝 Raw transcript preview: '{raw_transcript[:200]}...'")
        print(f"📝 Speaker segments found: {len(speaker_segments)}")

        # Create formatted version with speakers for display
        if speaker_segments:
            formatted_transcript = ""
            for segment in speaker_segments:
                formatted_transcript += f"{segment['speaker']}: {segment['text']}\n\n"

            print(f"📝 Formatted transcript preview: '{formatted_transcript[:200]}...'")
            # Return the formatted version (the UI expects speaker-labeled output)
            return formatted_transcript.strip()
        else:
            print(f"⚠️ No speaker segments found, trying fallback method...")

            # Fallback: Try to parse speaker info from raw transcript
            # Sometimes AssemblyAI includes speakers in the raw text
            lines = raw_transcript.split('\n')
            fallback_segments = []

            # Method 1: Check if there are natural sentence boundaries that could indicate speaker changes
            # Split by periods and look for conversational patterns
            sentences = re.split(r'[.!?]+\s+', raw_transcript)

            # Look for patterns that suggest speaker changes
            current_speaker = "A"
            formatted_segments = []

            for i, sentence in enumerate(sentences):
                sentence = sentence.strip()
                if not sentence:
                    continue

                # Heuristics for detecting speaker changes:
                # 1. Questions often indicate responses from different speakers
                # 2. Direct responses like "Yes", "No", "Okay" often indicate speaker changes
                # 3. Conversational markers like "Well", "So", "But" can indicate new speakers

                response_indicators = [
                    r'^(yes|no|okay|alright|sure|absolutely|exactly|right|correct)',
                    r'^(well|so|but|and|however|actually|honestly)',
                    r'^(i think|i feel|i believe|i want|i need|i can)',
                    r'^(that\'s|it\'s|there\'s|here\'s)',
                ]

                # Check if this sentence looks like a response or new speaker
                is_likely_new_speaker = False
                for pattern in response_indicators:
                    if re.match(pattern, sentence.lower()):
                        is_likely_new_speaker = True
                        break

                # Also check if previous sentence was a question
                prev_was_question = i > 0 and sentences[i-1].strip().endswith('?')

                if (is_likely_new_speaker or prev_was_question) and i > 0:
                    # Switch speaker
                    current_speaker = "B" if current_speaker == "A" else "A"

                formatted_segments.append(f"Speaker {current_speaker}: {sentence}.")

            if len(formatted_segments) > 1:
                print(f"📝 Using intelligent speaker segmentation: {len(formatted_segments)} segments")
                return '\n\n'.join(formatted_segments)
            else:
                # Method 2: Simple split by sentence count (every 2-3 sentences alternate)
                sentences = re.split(r'[.!?]+', raw_transcript)
                sentences = [s.strip() for s in sentences if s.strip()]

                if len(sentences) > 3:
                    simple_segments = []
                    current_speaker = "A"
                    sentences_per_speaker = 2  # Alternate every 2 sentences

                    for i, sentence in enumerate(sentences):
                        if i > 0 and i % sentences_per_speaker == 0:
                            current_speaker = "B" if current_speaker == "A" else "A"
                        simple_segments.append(f"Speaker {current_speaker}: {sentence}.")

                    print(f"📝 Using simple alternating speaker segmentation: {len(simple_segments)} segments")
                    return '\n\n'.join(simple_segments)
                else:
                    print(f"📝 No speaker segmentation possible, returning raw transcript")
                    return raw_transcript

    except Exception as e:
        error_msg = str(e)
        print(f"❌ AssemblyAI error: {error_msg}")

        # Provide more helpful error messages
        if "timeout" in error_msg.lower():
            return f"[AssemblyAI Error: Request timed out. Audio file may be too long or network is slow. Try a shorter file or check your internet connection.]"
        elif "write operation timed out" in error_msg.lower():
            return f"[AssemblyAI Error: Upload timed out. Check your internet connection and try again with a smaller audio file.]"
        else:
            return f"[AssemblyAI Error: {error_msg}]"

# Deepgram Transcription (Nova-3 Model)
def run_deepgram_transcription(audio_path):
    """Transcribe audio using Deepgram Nova-3 model with MAXIMUM accuracy settings and robust timeout handling"""
    if not DEEPGRAM_AVAILABLE or not deepgram_client:
        return "[Deepgram Error: SDK not available or client not initialized. Install with: pip install deepgram-sdk]"

    if DEEPGRAM_API_KEY == 'your-deepgram-api-key-here':
        return "[Deepgram Error: API key not configured. Set DEEPGRAM_API_KEY environment variable]"

    try:
        print(f"🎯 Starting Deepgram transcription with Nova-3 model and MAXIMUM ACCURACY + ROBUST TIMEOUT settings")

        # Configure transcription options for MAXIMUM accuracy with timeout settings
        options = {
            'model': 'nova-3',           # Latest Nova-3 model for best accuracy
            'language': 'en-US',         # Specific language variant

            # Core accuracy features
            'punctuate': True,           # Enable punctuation
            'diarize': True,             # Enable speaker diarization
            'utterances': True,          # Enable utterance detection
            'smart_format': True,        # Enable smart formatting

            # Enhanced accuracy settings
            'profanity_filter': False,   # Keep all content for accuracy
            'redact': False,             # Don't redact any content

            # Audio processing optimization
            'multichannel': False,       # Process as single channel
            'alternatives': 1,           # Get only best alternative for consistency
            'numerals': True,            # Format numbers properly

            # Advanced features for accuracy
            'filler_words': False,       # Keep filler words for accuracy testing
        }

        print(f"🔧 Deepgram MAXIMUM ACCURACY + TIMEOUT options:")
        for key, value in options.items():
            print(f"   {key}: {value}")

        # Determine mimetype based on file extension
        file_extension = audio_path.lower().split('.')[-1]
        mimetype_map = {
            'wav': 'audio/wav',
            'mp3': 'audio/mpeg',
            'm4a': 'audio/mp4',
            'flac': 'audio/flac',
            'ogg': 'audio/ogg'
        }
        mimetype = mimetype_map.get(file_extension, 'audio/wav')
        print(f"📁 Detected mimetype: {mimetype}")

        # Check file size and warn if too large
        file_size = os.path.getsize(audio_path)
        file_size_mb = file_size / (1024 * 1024)
        print(f"📊 Audio file size: {file_size_mb:.2f} MB")

        if file_size_mb > 10:
            print(f"⚠️ Large file detected. This may take longer to process.")

        # Read audio file
        print(f"📤 Reading audio file: {audio_path}")
        with open(audio_path, 'rb') as audio_file:
            audio_data = audio_file.read()

        print(f"📤 Starting Deepgram transcription...")

        try:
            # Transcribe the audio using v3 API with maximum accuracy settings
            # Remove complex timeout handling that causes threading issues
            response = deepgram_client.listen.prerecorded.v("1").transcribe_file(
                {"buffer": audio_data, "mimetype": mimetype},
                options
            )

        except Exception as e:
            error_msg = str(e)
            if "timeout" in error_msg.lower() or "timed out" in error_msg.lower():
                raise Exception("Deepgram API request timed out. Try a shorter audio file or check your internet connection.")
            elif "connection" in error_msg.lower():
                raise Exception("Deepgram connection failed. Check your internet connection and API key.")
            else:
                raise e

        print(f"✅ Deepgram transcription completed successfully!")

        # Extract transcript text from v3 response
        if not hasattr(response, 'results') or not response.results:
            raise Exception("No results returned from Deepgram API")

        if not response.results.channels or len(response.results.channels) == 0:
            raise Exception("No channels found in Deepgram response")

        if not response.results.channels[0].alternatives or len(response.results.channels[0].alternatives) == 0:
            raise Exception("No alternatives found in Deepgram response")

        transcript_text = response.results.channels[0].alternatives[0].transcript
        words_data = getattr(response.results.channels[0].alternatives[0], 'words', [])

        # Get confidence score
        confidence = getattr(response.results.channels[0].alternatives[0], 'confidence', 0.0)
        print(f"📊 Deepgram confidence: {confidence:.3f}")

        print(f"📝 Raw transcript length: {len(transcript_text)} characters")
        print(f"📝 Raw transcript preview: '{transcript_text[:200]}...'")
        print(f"🔤 Words data available: {len(words_data)} words")

        # Process speaker segments if diarization is enabled
        speaker_segments = []
        if words_data:
            # Group words by speaker
            current_speaker = None
            current_text = []
            current_start = None
            current_end = None

            for word in words_data:
                speaker = getattr(word, 'speaker', None)
                word_text = getattr(word, 'word', '')
                start_time = getattr(word, 'start', 0)
                end_time = getattr(word, 'end', 0)

                if current_speaker is None:
                    current_speaker = speaker
                    current_start = start_time

                if speaker != current_speaker and current_text:
                    # Save the previous segment
                    speaker_segments.append({
                        'speaker': f"Speaker {current_speaker}",
                        'text': ' '.join(current_text),
                        'start': current_start,
                        'end': current_end,
                        'confidence': confidence  # Use overall confidence
                    })

                    # Start new segment
                    current_speaker = speaker
                    current_text = [word_text]
                    current_start = start_time
                else:
                    current_text.append(word_text)

                current_end = end_time

            # Add the last segment
            if current_text:
                speaker_segments.append({
                    'speaker': f"Speaker {current_speaker}",
                    'text': ' '.join(current_text),
                    'start': current_start,
                    'end': current_end,
                    'confidence': confidence
                })

        print(f"👥 Processed {len(speaker_segments)} speaker segments")

        # Format transcript with speaker diarization
        if speaker_segments:
            formatted_transcript = ""
            for segment in speaker_segments:
                formatted_transcript += f"{segment['speaker']}: {segment['text']}\n\n"
            print(f"📝 Formatted transcript preview: '{formatted_transcript[:200]}...'")
            return formatted_transcript.strip()
        else:
            return transcript_text

    except Exception as e:
        error_msg = str(e)
        print(f"❌ Deepgram transcription error: {error_msg}")

        # Provide more helpful error messages
        if "timeout" in error_msg.lower() or "timed out" in error_msg.lower():
            return f"[Deepgram Error: Request timed out. Audio file may be too long or network is slow. Try a shorter file or check your internet connection.]"
        elif "write operation timed out" in error_msg.lower():
            return f"[Deepgram Error: Upload timed out. Check your internet connection and try again with a smaller audio file.]"
        elif "connection" in error_msg.lower():
            return f"[Deepgram Error: Connection failed. Check your internet connection and API key.]"
        else:
            return f"[Deepgram Error: {error_msg}]"

# Gemini Transcription (Gemini 2.5 Flash Model)
def run_gemini_transcription(audio_path):
    """Transcribe audio using Gemini 2.5 Flash model"""
    if not GEMINI_AVAILABLE or not gemini_client:
        return "[Gemini Error: SDK not available or client not initialized. Install with: pip install google-generativeai]"

    if GEMINI_API_KEY == 'your-gemini-api-key-here':
        return "[Gemini Error: API key not configured. Set GEMINI_API_KEY environment variable]"

    try:
        print(f"🎯 Starting Gemini transcription with 2.5 Flash model")

        # Read audio file as bytes
        with open(audio_path, 'rb') as audio_file:
            audio_bytes = audio_file.read()

        # Determine mimetype based on file extension
        file_extension = audio_path.lower().split('.')[-1]
        mimetype_map = {
            'wav': 'audio/wav',
            'mp3': 'audio/mpeg',
            'm4a': 'audio/mp4',
            'flac': 'audio/flac',
            'ogg': 'audio/ogg'
        }
        mimetype = mimetype_map.get(file_extension, 'audio/wav')

        # Create a model instance with Gemini 2.5 Flash
        model = genai.GenerativeModel('gemini-2.5-flash')

        # Create the prompt for transcription with speaker diarization
        prompt = 'Please provide an exact, word-for-word transcription of this audio. Include speaker diarization by identifying different speakers as "Speaker 1:", "Speaker 2:", etc. Include all spoken words, pauses, and any relevant audio details. Do not summarize or interpret - just transcribe exactly what is said.'

        # Generate transcription using Gemini
        response = model.generate_content([
            prompt,
            {
                'mime_type': mimetype,
                'data': audio_bytes
            }
        ])

        if not response.text:
            raise Exception("Gemini returned empty response")

        transcript_text = response.text.strip()

        # Process speaker segments from the response
        speaker_segments = []
        lines = transcript_text.split('\n')
        current_speaker = None
        current_text = []
        current_start = 0

        for line in lines:
            line = line.strip()
            if not line:
                continue

            # Check if line starts with speaker label
            speaker_match = re.match(r'^(Speaker\s+\d+):\s*(.*)', line, re.IGNORECASE)
            if speaker_match:
                # Save previous segment if exists
                if current_speaker and current_text:
                    speaker_segments.append({
                        'speaker': current_speaker,
                        'text': ' '.join(current_text),
                        'start': current_start,
                        'end': current_start + len(' '.join(current_text)) * 0.1,  # Approximate timing
                        'confidence': 0.8
                    })

                # Start new segment
                current_speaker = speaker_match.group(1)
                current_text = [speaker_match.group(2)]
                current_start += len(' '.join(current_text)) * 0.1
            else:
                # Continue current speaker's text
                if current_speaker:
                    current_text.append(line)
                else:
                    # If no speaker identified, treat as Speaker 1
                    current_speaker = "Speaker 1"
                    current_text = [line]

        # Add the last segment
        if current_speaker and current_text:
            speaker_segments.append({
                'speaker': current_speaker,
                'text': ' '.join(current_text),
                'start': current_start,
                'end': current_start + len(' '.join(current_text)) * 0.1,
                'confidence': 0.8
            })

        # Format transcript with speaker diarization
        if speaker_segments:
            formatted_transcript = ""
            for segment in speaker_segments:
                formatted_transcript += f"{segment['speaker']}: {segment['text']}\n\n"
            return formatted_transcript.strip()
        else:
            return transcript_text

    except Exception as e:
        print(f"❌ Gemini transcription error: {e}")
        return f"[Gemini Error: {str(e)}]"

# Routes
@app.route('/')
def index():
    return render_template('index_new.html')

@app.route('/processor.js')
def processor_js():
    """Serve the AudioWorklet processor file for Deepgram live streaming."""
    return app.send_static_file('processor.js')

@app.route('/test_diarization')
def test_diarization():
    """Test endpoint to verify diarization is working"""
    return jsonify({
        'status': 'ok',
        'message': 'Diarization test endpoint',
        'test_data': [
            {
                'speaker': 'spk_0',
                'text': 'Hello, how are you today?',
                'confidence': 0.9
            },
            {
                'speaker': 'spk_1',
                'text': 'I am doing well, thank you.',
                'confidence': 0.8
            },
            {
                'speaker': 'spk_0',
                'text': 'That is great to hear.',
                'confidence': 0.85
            }
        ]
    })

@app.route('/health')
def health():
    return jsonify({
        'status': 'ok',
        'message': 'Server is running',
        'aws_transcribe_available': AWS_TRANSCRIBE_AVAILABLE,
        'assemblyai_available': ASSEMBLYAI_AVAILABLE,
        'deepgram_available': DEEPGRAM_AVAILABLE,
        'gemini_available': GEMINI_AVAILABLE,
        'aws_region': AWS_REGION,
        'active_sessions': len(active_streaming_sessions)
    })

@app.route('/evidence_mapping')
def evidence_mapping():
    """Route to display evidence mapping between summary and transcript"""
    try:
        # Get the most recent HealthScribe files from output directory
        output_dir = Path('output')
        summary_files = list(output_dir.glob('*_summary.json'))
        transcript_files = list(output_dir.glob('*_transcript.json'))

        if not summary_files or not transcript_files:
            return jsonify({'error': 'No HealthScribe files found in output directory'}), 404

        # Get the most recent files (by modification time)
        latest_summary = max(summary_files, key=lambda x: x.stat().st_mtime)
        latest_transcript = max(transcript_files, key=lambda x: x.stat().st_mtime)

        # Load summary data
        with open(latest_summary, 'r') as f:
            summary_data = json.load(f)

        # Load transcript data
        with open(latest_transcript, 'r') as f:
            transcript_data = json.load(f)

        # Extract clinical insights from transcript
        clinical_insights = extract_clinical_insights(transcript_data)

        # Extract and merge summary with evidence links
        evidence_mapping = extract_evidence_mapping(summary_data, clinical_insights)

        return render_template('evidence_mapping.html',
                             evidence_mapping=evidence_mapping,
                             summary_data=summary_data,
                             transcript_data=transcript_data)

    except Exception as e:
        return jsonify({'error': f'Error loading evidence mapping: {str(e)}'}), 500

def extract_clinical_insights(transcript_data):
    """Extract clinical insights from transcript data"""
    insights = {}

    try:
        conversation = transcript_data.get("Conversation", {})
        clinical_insights_list = conversation.get("ClinicalInsights", [])

        for insight in clinical_insights_list:
            insight_id = insight.get("InsightId")
            insight_type = insight.get("InsightType")
            category = insight.get("Category")
            spans = insight.get("Spans", [])

            for span in spans:
                segment_id = span.get("SegmentId")
                content = span.get("Content", "")

                if segment_id and content:
                    if segment_id not in insights:
                        insights[segment_id] = []

                    insights[segment_id].append({
                        "content": content,
                        "insight_id": insight_id,
                        "insight_type": insight_type,
                        "category": category,
                        "begin_offset": span.get("BeginCharacterOffset"),
                        "end_offset": span.get("EndCharacterOffset")
                    })

        print(f"Extracted {len(insights)} segment insights")
        return insights

    except Exception as e:
        print(f"Error extracting clinical insights: {e}")
        return {}

def extract_evidence_mapping(summary_data, clinical_insights):
    """Extract evidence mapping from summary data and merge with clinical insights"""
    evidence_mapping = []

    try:
        clinical_docs = summary_data.get("ClinicalDocumentation", {})
        sections = clinical_docs.get("Sections", [])

        for section in sections:
            section_name = section.get("SectionName", "")
            summary_items = section.get("Summary", [])

            for summary_item in summary_items:
                summarized_segment = summary_item.get("SummarizedSegment", "")
                evidence_links = summary_item.get("EvidenceLinks", [])

                if summarized_segment and evidence_links:
                    # Collect insights for all linked segments
                    linked_insights = []
                    for link in evidence_links:
                        segment_id = link.get("SegmentId")
                        if segment_id in clinical_insights:
                            linked_insights.extend(clinical_insights[segment_id])

                    evidence_mapping.append({
                        "section_name": section_name,
                        "summary_text": summarized_segment,
                        "segment_ids": [link.get("SegmentId") for link in evidence_links],
                        "linked_insights": linked_insights,
                        "evidence_count": len(linked_insights)
                    })

        print(f"Created {len(evidence_mapping)} evidence mappings")
        return evidence_mapping

    except Exception as e:
        print(f"Error extracting evidence mapping: {e}")
        return []

# WebSocket event handlers for real-time streaming
@socketio.on('connect')
def handle_connect():
    print('Client connected to WebSocket')
    emit('status', {'message': 'Connected to streaming service'})

@socketio.on('disconnect')
def handle_disconnect():
    print('Client disconnected from WebSocket')
    # Clean up any active sessions for this client
    session_id = find_session_id_by_sid(request.sid)
    if session_id and session_id in active_streaming_sessions:
        active_streaming_sessions[session_id]['is_streaming'] = False

    # Clean up Deepgram sessions
    client_id = request.sid
    deepgram_transcription_manager.remove_client(client_id)

@socketio.on('start_transcribe_streaming')
def handle_start_streaming(data):
    try:
        client_sid = request.sid
        selected_model = data.get('model', 'AWS Transcribe')

        # Check if client already has an active session
        existing_session_id = find_session_id_by_sid(client_sid)
        if existing_session_id:
            print(f'🔄 Client {client_sid} already has session {existing_session_id}, cleaning up...')
            if existing_session_id in active_streaming_sessions:
                session = active_streaming_sessions[existing_session_id]
                session['is_streaming'] = False
                del active_streaming_sessions[existing_session_id]
                print(f'🧹 Cleaned up existing AWS session {existing_session_id}')
            if existing_session_id in assemblyai_streaming_sessions:
                session = assemblyai_streaming_sessions[existing_session_id]
                session['is_active'] = False
                del assemblyai_streaming_sessions[existing_session_id]
                print(f'🧹 Cleaned up existing AssemblyAI session {existing_session_id}')

        # Create new session
        session_id = str(uuid.uuid4())

        if selected_model == 'AssemblyAI':
            # AssemblyAI streaming
            if not ASSEMBLYAI_AVAILABLE:
                emit('transcription_error', {
                    'error': 'AssemblyAI SDK not available. Install with: pip install assemblyai',
                    'session_id': None
                })
                return

            if ASSEMBLYAI_API_KEY == 'your-assemblyai-api-key-here':
                emit('transcription_error', {
                    'error': 'AssemblyAI API key not configured. Set ASSEMBLYAI_API_KEY environment variable',
                    'session_id': None
                })
                return

            assemblyai_streaming_sessions[session_id] = {
                'client_sid': client_sid,
                'is_active': True,
                'model': selected_model,
                'session_start_time': time.time()
            }

            print(f'✅ AssemblyAI Session {session_id} created and ready')

            # Start AssemblyAI streaming in a separate thread
            def delayed_assemblyai_start():
                time.sleep(0.1)
                run_assemblyai_streaming_task(session_id)

            socketio.start_background_task(target=delayed_assemblyai_start)

            # Emit streaming started event
            emit('streaming_started', {
                'message': 'Real-time transcription started with AssemblyAI',
                'session_id': session_id,
                'model': selected_model
            })

        elif selected_model == 'Deepgram':
            # Deepgram live streaming
            if not DEEPGRAM_AVAILABLE:
                emit('transcription_error', {
                    'error': 'Deepgram SDK not available. Install with: pip install deepgram-sdk',
                    'session_id': None
                })
                return

            if DEEPGRAM_API_KEY == 'your-deepgram-api-key-here':
                emit('transcription_error', {
                    'error': 'Deepgram API key not configured. Set DEEPGRAM_API_KEY environment variable',
                    'session_id': None
                })
                return

            print(f'✅ Deepgram Session {session_id} created and ready')

            # Add client to Deepgram transcription manager
            deepgram_transcription_manager.add_client(client_sid)

            # Start Deepgram transcription in a separate thread
            def delayed_deepgram_start():
                time.sleep(0.1)
                start_deepgram_transcription_thread(client_sid)

            socketio.start_background_task(target=delayed_deepgram_start)

            # Emit streaming started event
            emit('streaming_started', {
                'message': 'Real-time transcription started with Deepgram Nova 3',
                'session_id': session_id,
                'model': selected_model
            })

        else:
            # AWS Transcribe streaming (default)
            if not AWS_TRANSCRIBE_AVAILABLE:
                emit('transcription_error', {
                    'error': 'AWS Transcribe SDK not available. Install with: pip install amazon-transcribe>=0.6.0',
                    'session_id': None
                })
                return

            active_streaming_sessions[session_id] = {
                'client_sid': client_sid,
                'is_streaming': False,
                'is_establishing': True,
                'audio_queue': None,
                'chunk_timestamps': None,
                'pending_chunks': [],
                'model': selected_model,
                'session_start_time': time.time()
            }

            print(f'✅ AWS Session {session_id} created and ready to receive audio')

            # Start the background task with a small delay to ensure session is ready
            def delayed_start():
                time.sleep(0.1)
                run_aws_transcribe_streaming_task(session_id)

            socketio.start_background_task(target=delayed_start)

            # Emit streaming started event
            emit('streaming_started', {
                'message': 'Real-time transcription started with AWS Transcribe',
                'session_id': session_id,
                'model': selected_model
            })

    except Exception as e:
        error_msg = f'Failed to start streaming: {str(e)}'
        print(f"Error starting streaming: {error_msg}")
        emit('transcription_error', {
            'error': error_msg,
            'session_id': None
        })

@socketio.on('stream_audio_data')
def handle_stream_audio(raw_bytes):
    try:
        print(f'🎤 Received audio data from client {request.sid}, type: {type(raw_bytes)}, size: {len(raw_bytes) if hasattr(raw_bytes, "__len__") else "unknown"}')

        if isinstance(raw_bytes, list):
            raw_bytes = bytes(raw_bytes)
        elif not isinstance(raw_bytes, bytes):
            emit('transcription_error', {
                'error': f'Invalid audio data type: {type(raw_bytes)}',
                'chunk_id': None
            })
            return

        session_id = find_session_id_by_sid(request.sid)
        if not session_id:
            print(f'❌ No session found for client {request.sid}')
            # Don't emit error immediately - session might still be establishing
            # Just queue the audio if we can find a session that's being established
            for sid, session in active_streaming_sessions.items():
                if session.get('client_sid') == request.sid and session.get('is_establishing', False):
                    print(f'⏳ Found establishing session {sid}, queuing audio...')
                    if 'pending_chunks' not in session:
                        session['pending_chunks'] = []
                    session['pending_chunks'].append(raw_bytes)
                    print(f'📦 Added to pending chunks, total: {len(session["pending_chunks"])}')

                    emit('audio_chunk_ack', {
                        'success': True,
                        'chunk_id': len(session["pending_chunks"]),
                        'timestamp': time.time(),
                        'pending': True,
                        'establishing': True
                    })
                    return

            # If no session found at all, emit error
            emit('transcription_error', {
                'error': 'No active streaming session found',
                'chunk_id': None
            })
            return

        session = active_streaming_sessions.get(session_id)
        if not session:
            print(f'❌ Session {session_id} not found')
            emit('transcription_error', {
                'error': 'Streaming session not found',
                'chunk_id': None
            })
            return

        # Check if session is still being established
        if session.get('is_establishing', False):
            print(f'⏳ Session {session_id} still establishing, queuing audio...')
            if 'pending_chunks' not in session:
                session['pending_chunks'] = []
            session['pending_chunks'].append(raw_bytes)
            print(f'📦 Added to pending chunks, total: {len(session["pending_chunks"])}')

            emit('audio_chunk_ack', {
                'success': True,
                'chunk_id': len(session["pending_chunks"]),
                'timestamp': time.time(),
                'pending': True,
                'establishing': True
            })
            return

        if not session.get('is_streaming', False):
            print(f'❌ Session {session_id} not active')
            emit('transcription_error', {
                'error': 'Streaming session not active',
                'chunk_id': None
            })
            return

        print(f'✅ Processing audio chunk for session {session_id}, size: {len(raw_bytes)} bytes')

        if session['audio_queue'] is None:
            if 'pending_chunks' not in session:
                session['pending_chunks'] = []
            session['pending_chunks'].append(raw_bytes)
            print(f'📦 Added to pending chunks, total: {len(session["pending_chunks"])}')

            emit('audio_chunk_ack', {
                'success': True,
                'chunk_id': len(session["pending_chunks"]),
                'timestamp': time.time(),
                'pending': True
            })
        else:
            try:
                session['audio_queue'].put_nowait(raw_bytes)
                session['chunk_timestamps'].append(time.time())
                chunk_count = len(session['chunk_timestamps'])

                print(f'✅ Added to audio queue, chunk count: {chunk_count}')

                emit('audio_chunk_ack', {
                    'success': True,
                    'chunk_id': chunk_count,
                    'timestamp': time.time()
                })

            except asyncio.QueueFull:
                print(f'⚠️ Queue full, dropping chunk')
                emit('audio_chunk_ack', {
                    'success': True,
                    'chunk_id': len(session.get('chunk_timestamps', [])),
                    'timestamp': time.time(),
                    'dropped': True
                })

            except Exception as e:
                error_msg = str(e) if str(e) else 'Processing error'
                print(f"❌ Error processing audio chunk: {error_msg}")
                emit('transcription_error', {
                    'error': f'Failed to process audio chunk: {error_msg}',
                    'chunk_id': len(session.get('chunk_timestamps', []))
                })

    except Exception as e:
        error_msg = f'Error processing audio data: {str(e)}'
        print(f"❌ Audio processing error: {error_msg}")
        emit('transcription_error', {
            'error': error_msg,
            'chunk_id': None
        })

@socketio.on('ping')
def handle_ping():
    """Handle ping requests for connection health checks"""
    try:
        emit('pong', {'timestamp': time.time()})
    except Exception as e:
        print(f"Error handling ping: {str(e)}")

@socketio.on('stop_transcribe_streaming')
def handle_stop_streaming():
    try:
        session_id = find_session_id_by_sid(request.sid)

        # Check AWS sessions first
        if session_id and session_id in active_streaming_sessions:
            session = active_streaming_sessions[session_id]
            session['is_streaming'] = False

            emit('streaming_stopped', {
                'message': 'Real-time transcription stopped',
                'session_id': session_id
            })
            return

        # Check AssemblyAI sessions
        if session_id and session_id in assemblyai_streaming_sessions:
            session = assemblyai_streaming_sessions[session_id]
            session['is_active'] = False

            # Stop the AssemblyAI session
            stop_assemblyai_streaming_session(session_id)

            emit('streaming_stopped', {
                'message': 'AssemblyAI streaming stopped',
                'session_id': session_id
            })
            return

        # Check for Deepgram sessions
        client_id = request.sid
        if client_id in deepgram_transcription_manager.audio_queues:
            print(f'🛑 Stopping Deepgram session for client: {client_id}')
            deepgram_transcription_manager.remove_client(client_id)

            emit('streaming_stopped', {
                'message': 'Deepgram streaming stopped',
                'session_id': client_id
            })
            return

        # If no session found
        emit('transcription_error', {
            'error': 'No active streaming session to stop',
            'session_id': None
        })

    except Exception as e:
        error_msg = f'Error stopping transcription: {str(e)}'
        print(f"Error stopping streaming: {error_msg}")
        emit('transcription_error', {
            'error': error_msg,
            'session_id': None
        })



@app.route('/transcribe', methods=['POST'])
def transcribe():
    try:
        if 'audio_file' not in request.files or 'ground_truth_file' not in request.files:
            return jsonify({'error': 'Both audio and ground truth files are required'}), 400

        audio_file = request.files['audio_file']
        ground_truth_file = request.files['ground_truth_file']
        selected_model = request.form.get('model', 'AWS Transcribe')

        if audio_file.filename == '' or ground_truth_file.filename == '':
            return jsonify({'error': 'Both files must be selected'}), 400

        audio_file.seek(0, 2)
        audio_size = audio_file.tell()
        audio_file.seek(0)

        if audio_size > 5 * 1024 * 1024:
            return jsonify({'error': 'Audio file is too large. Maximum size is 5MB.'}), 413

        gt_text = extract_text_from_file(ground_truth_file)

        audio_filename = secure_filename(audio_file.filename)
        audio_path = os.path.join(app.config['UPLOAD_FOLDER'], f"{uuid.uuid4()}_{audio_filename}")
        audio_file.save(audio_path)

        try:
            model_info = {
                "Whisper": "Local transcription model (OpenAI Whisper) - Disabled for deployment",
                "AWS Transcribe": "AWS Standard transcription service",
                "HealthScribe": "AWS Medical Scribe service with speaker diarization",
                "Medical Transcribe": "AWS Medical transcription service",
                "AssemblyAI": "AssemblyAI SLAM-1 model with speaker diarization",
                "Deepgram": "Deepgram Nova-3 model with speaker diarization",
                "Gemini": "Google Gemini 2.5 Flash model with speaker diarization"
            }

            if selected_model == "Whisper":
                transcript = "[Whisper temporarily disabled for deployment]"
                summary = ""
                evidence_mapping = None
            elif selected_model == "AWS Transcribe":
                transcript = run_aws_transcribe(audio_path)
                summary = ""
                evidence_mapping = None
            elif selected_model == "HealthScribe":
                result = run_healthscribe_transcription(audio_path)
                transcript = result["transcript"]
                summary = result["summary"]
                evidence_mapping = result["evidence_mapping"]
            elif selected_model == "Medical Transcribe":
                transcript = run_medical_transcribe(audio_path)
                summary = ""
                evidence_mapping = None
            elif selected_model == "AssemblyAI":
                transcript = run_assemblyai_transcription(audio_path)
                summary = ""
                evidence_mapping = None
            elif selected_model == "Deepgram":
                transcript = run_deepgram_transcription(audio_path)
                summary = ""
                evidence_mapping = None
            elif selected_model == "Gemini":
                transcript = run_gemini_transcription(audio_path)
                summary = ""
                evidence_mapping = None
            else:
                return jsonify({'error': 'Invalid model selected'}), 400

            if selected_model == "HealthScribe":
                accuracy, wer_val, gt_norm, tr_norm = compute_accuracy(gt_text, transcript, mode='healthscribe')
                normalized_transcript_display = normalize(transcript, mode='healthscribe')
            else:
                accuracy, wer_val, gt_norm, tr_norm = compute_accuracy(gt_text, transcript, mode='general')
                normalized_transcript_display = normalize(transcript, mode='general')

            result = {
                'transcript': transcript,
                'normalized_transcript': normalized_transcript_display,
                'normalized_ground_truth': gt_norm,
                'accuracy': round(accuracy, 2),
                'wer': round(wer_val * 100, 2),
                'model': selected_model,
                'model_info': model_info.get(selected_model, "Unknown model"),
                'ground_truth_display': gt_text,
                'summary': summary,
                'evidence_mapping': evidence_mapping
            }

            return jsonify(result)

        finally:
            if os.path.exists(audio_path):
                os.remove(audio_path)

    except Exception as e:
        return jsonify({'error': str(e)}), 500

# Live Transcribe Handler for AWS Transcribe
class LiveTranscriptHandler(TranscriptResultStreamHandler):
    def __init__(self, output_stream, chunk_timestamps: Deque[float], client_sid, session_id, session):
        super().__init__(output_stream)
        self.chunk_timestamps = chunk_timestamps
        self.client_sid = client_sid
        self.session_id = session_id
        self.session = session

        # Initialize session state
        self.session_state = {
            'last_speaker': None,
            'speaker_counter': 0,
            'conversation_context': [],
            'aws_speaker_detected': False,
            'fallback_used': False,
            'session_start_time': time.time()
        }

        # Initialize first word latency tracking
        self.first_word_detected = False
        self.first_word_latency_ms = None
        self.first_word_timestamp = None

    async def handle_transcript_event(self, transcript_event: TranscriptEvent) -> None:
        try:
            receive_time = time.time()

            print(f"📨 Received transcript event with {len(transcript_event.transcript.results)} results")

            for result in transcript_event.transcript.results:
                if not result.alternatives:
                    continue

                alternative = result.alternatives[0]
                text = alternative.transcript
                send_time = self.chunk_timestamps.popleft() if self.chunk_timestamps else None
                latency_ms = (receive_time - send_time) * 1000 if send_time else None

                # Calculate first word latency
                if not self.first_word_detected and text.strip() and latency_ms:
                    self.first_word_detected = True
                    self.first_word_latency_ms = round(latency_ms, 2)
                    self.first_word_timestamp = datetime.datetime.now().strftime('%H:%M:%S')
                    print(f"🚀 First word detected! Latency: {self.first_word_latency_ms}ms at {self.first_word_timestamp}")

                print(f"📝 Processing result: is_partial={result.is_partial}, text='{text[:50]}...'")

                # AWS Transcribe speaker diarization
                speaker_segments = []

                if text.strip():
                    # Get speaker directly from AWS Transcribe
                    speaker_label = None
                    speaker_confidence = 0.0

                    # Check for speaker labels in AWS response
                    if hasattr(alternative, 'items') and alternative.items:
                        detected_speakers = []
                        for item in alternative.items:
                            if hasattr(item, 'speaker') and item.speaker:
                                detected_speakers.append(item.speaker)
                                if not speaker_label:  # Use first detected speaker
                                    speaker_label = item.speaker
                                    speaker_confidence = getattr(item, 'confidence', 0.8)

                        if detected_speakers:
                            print(f"🔊 AWS detected {len(detected_speakers)} speaker(s): {detected_speakers}")
                            print(f"🎤 Using speaker: {speaker_label} (confidence: {speaker_confidence:.3f})")
                        else:
                            print(f"🔍 No speakers detected in AWS response")

                    # If AWS didn't detect speaker, use simple alternation
                    if not speaker_label:
                        if not hasattr(self, 'speaker_counter'):
                            self.speaker_counter = 0
                        self.speaker_counter += 1
                        speaker_label = f"spk_{self.speaker_counter % 2}"
                        print(f"🔄 Using fallback speaker: {speaker_label}")

                    # Add segment with AWS speaker or fallback
                    speaker_segments.append({
                        'speaker': speaker_label,
                        'text': text,
                        'confidence': speaker_confidence if speaker_confidence > 0 else 0.8
                    })
                    print(f"📝 Added segment: {speaker_label}: {text[:50]}...")

                # Use proper timestamp
                current_timestamp = datetime.datetime.now().strftime('%H:%M:%S')

                # Enhanced result handling
                if result.is_partial:
                    if speaker_segments and any(seg.get('confidence', 0) > 0.3 for seg in speaker_segments):
                        print(f"📤 Sending partial result to frontend: {text[:50]}...")
                        socketio.emit('transcription_result', {
                            'transcript': text,
                            'is_final': False,
                            'latency_ms': round(latency_ms, 2) if latency_ms else None,
                            'first_word_latency_ms': self.first_word_latency_ms,
                            'first_word_timestamp': self.first_word_timestamp,
                            'timestamp': current_timestamp,
                            'session_id': self.session_id,
                            'speaker_segments': speaker_segments
                        }, room=self.client_sid)
                elif text.strip() and speaker_segments:
                    print(f"📤 Sending final result to frontend: {text[:50]}...")
                    socketio.emit('transcription_result', {
                        'transcript': text,
                        'is_final': True,
                        'latency_ms': round(latency_ms, 2) if latency_ms else None,
                        'first_word_latency_ms': self.first_word_latency_ms,
                        'first_word_timestamp': self.first_word_timestamp,
                        'timestamp': current_timestamp,
                        'session_id': self.session_id,
                        'speaker_segments': speaker_segments
                    }, room=self.client_sid)

        except Exception as e:
            print(f"Error processing transcript event: {str(e)}")

# Background task for live streaming session
async def aws_transcribe_streaming_task(session_id):
    if not AWS_TRANSCRIBE_AVAILABLE:
        error_msg = "amazon-transcribe SDK not installed. Please install with: pip install amazon-transcribe>=0.6.0"
        if session_id in active_streaming_sessions:
            client_sid = active_streaming_sessions[session_id]['client_sid']
            socketio.emit('transcription_error', {
                'error': error_msg,
                'session_id': session_id,
                'details': 'The AWS Transcribe SDK is not available on the server. Please contact the administrator.'
            }, room=client_sid)
        return

    if session_id not in active_streaming_sessions:
        print(f"Session {session_id} not found in active sessions")
        return

    session = active_streaming_sessions[session_id]
    client_sid = session.get('client_sid')

    if not client_sid:
        print(f"❌ No client_sid found for session {session_id}")
        return

    # Optimized queue sizes
    audio_queue: asyncio.Queue = asyncio.Queue(maxsize=15)
    chunk_timestamps: Deque[float] = deque(maxlen=15)

    session['audio_queue'] = audio_queue
    session['chunk_timestamps'] = chunk_timestamps

    # Process any pending chunks
    if 'pending_chunks' in session:
        for chunk in session['pending_chunks']:
            try:
                audio_queue.put_nowait(chunk)
                chunk_timestamps.append(time.time())
            except asyncio.QueueFull:
                pass
        session['pending_chunks'].clear()

    try:
        client = TranscribeStreamingClient(region=AWS_REGION)
        print(f"🔧 Starting AWS Transcribe streaming with diarization enabled")
        stream = await client.start_stream_transcription(
            language_code='en-US',
            media_sample_rate_hz=16000,
            media_encoding='pcm',
            show_speaker_label=True,
            enable_partial_results_stabilization=True,
            partial_results_stability='high'
        )
        print(f"✅ AWS Transcribe stream started with speaker diarization")

        # Mark session as established
        session['is_establishing'] = False
        session['is_streaming'] = True
        print(f"✅ Session {session_id} established and ready for streaming")

        # Process any pending chunks that were received during establishment
        if 'pending_chunks' in session and session['pending_chunks']:
            print(f"📦 Processing {len(session['pending_chunks'])} pending chunks...")
            for chunk in session['pending_chunks']:
                try:
                    session['audio_queue'].put_nowait(chunk)
                    session['chunk_timestamps'].append(time.time())
                except asyncio.QueueFull:
                    print(f"⚠️ Queue full, dropping pending chunk")
                    break
            session['pending_chunks'].clear()
            print(f"✅ Processed all pending chunks")

        handler = LiveTranscriptHandler(
            stream.output_stream,
            chunk_timestamps,
            client_sid,
            session_id,
            session
        )

        # Reset session state
        print(f"🔄 Starting fresh AWS Transcribe session {session_id}")
        session['session_start_time'] = time.time()
        session['aws_speaker_detected'] = False
        session['fallback_used'] = False

        # Audio writing task
        async def write_audio():
            chunk_counter = 0
            silence_interval = 1.0
            last_silence_time = 0
            audio_quality_threshold = 50

            while session['is_streaming']:
                try:
                    chunk = await asyncio.wait_for(audio_queue.get(), timeout=0.2)

                    audio_level = sum(abs(byte - 128) for byte in chunk[:200]) / len(chunk[:200])

                    if audio_level > audio_quality_threshold:
                        last_real_audio_time = time.time()
                        await stream.input_stream.send_audio_event(audio_chunk=chunk)
                        chunk_counter += 1
                        last_audio_time = time.time()
                        print(f"Sent high-quality audio chunk {chunk_counter} to AWS Transcribe (size: {len(chunk)}, level: {audio_level:.1f})")
                    else:
                        await stream.input_stream.send_audio_event(audio_chunk=chunk)
                        chunk_counter += 1
                        last_audio_time = time.time()
                        print(f"Sent low-quality audio chunk {chunk_counter} to AWS Transcribe (size: {len(chunk)}, level: {audio_level:.1f})")

                    audio_queue.task_done()

                except asyncio.TimeoutError:
                    if session['is_streaming']:
                        current_time = time.time()

                        if (current_time - last_silence_time) >= silence_interval:
                            silence_chunk = b'\x00' * 512
                            try:
                                await stream.input_stream.send_audio_event(audio_chunk=silence_chunk)
                                last_silence_time = current_time
                                print(f"Sent diarization-optimized silence chunk at {current_time}")
                            except Exception as silence_error:
                                print(f"Error sending silence chunk: {silence_error}")
                                break

                except Exception as e:
                    if session['is_streaming']:
                        print(f"Error writing audio for session {session_id}: {str(e)}")
                        if "timeout" in str(e).lower():
                            print(f"Timeout detected, attempting to reconnect...")
                            break

        writer_task = asyncio.create_task(write_audio())

        try:
            print(f"Starting to handle transcription events for session {session_id}")
            await handler.handle_events()
        except asyncio.CancelledError:
            print(f"Transcription events cancelled for session {session_id}")
            pass
        except Exception as e:
            error_msg = str(e)
            print(f"Error in streaming task for session {session_id}: {error_msg}")

            # Handle timeout errors gracefully
            if any(timeout_indicator in error_msg.lower() for timeout_indicator in [
                "timeout", "15 seconds", "no audio", "connection closed", "stream ended"
            ]):
                print(f"Normal timeout for session {session_id} - no audio received")
                socketio.emit(
                    'transcription_error',
                    {
                        'error': 'Connection timed out - no audio received. This is normal when you stop speaking.',
                        'session_id': session_id,
                        'is_normal_timeout': True
                    },
                    room=client_sid
                )
            else:
                socketio.emit(
                    'transcription_error',
                    {
                        'error': error_msg,
                        'session_id': session_id,
                        'is_normal_timeout': False
                    },
                    room=client_sid
                )
        finally:
            try:
                await stream.input_stream.end_stream()
                print(f"Ended AWS Transcribe stream for session {session_id}")
            except Exception as e:
                print(f"Error ending stream for session {session_id}: {str(e)}")

            writer_task.cancel()

    except Exception as e:
        error_msg = f'Live streaming error: {str(e)}'
        print(f"Streaming error for session {session_id}: {error_msg}")

        # Clean up session if it was still establishing
        if session_id in active_streaming_sessions:
            session = active_streaming_sessions[session_id]
            if session.get('is_establishing', False):
                print(f"❌ Session {session_id} failed to establish")
                session['is_establishing'] = False
                session['is_streaming'] = False

        socketio.emit(
            'transcription_error',
            {'error': error_msg, 'session_id': session_id},
            room=client_sid
        )
    finally:
        # Clean up session and notify client
        if session_id in active_streaming_sessions:
            session = active_streaming_sessions[session_id]
            session['is_streaming'] = False
            del active_streaming_sessions[session_id]

            socketio.emit(
                'streaming_stopped',
                {
                    'message': 'Real-time transcription stopped',
                    'session_id': session_id,
                    'error': False,
                    'normal_timeout': True
                },
                room=client_sid
            )
        print(f"Cleaned up session {session_id}")

def run_aws_transcribe_streaming_task(session_id):
    try:
        asyncio.run(aws_transcribe_streaming_task(session_id))
    except Exception as e:
        print(f"Error in streaming task wrapper for session {session_id}: {str(e)}")
        if session_id in active_streaming_sessions:
            del active_streaming_sessions[session_id]

# AssemblyAI Streaming Functions
class AssemblyAILatencyTracker:
    """Latency tracker for AssemblyAI streaming"""
    def __init__(self, session_id):
        self.session_id = session_id
        self.session_start_time = None
        self.latency_measurements = []
        self.total_words_processed = 0
        self.transcript_count = 0
        self.audio_chunks = []
        self.chunk_counter = 0
        self.last_transcript_time = None
        self.processed_chunks = set()

    def start_audio_stream(self, start_time):
        self.session_start_time = start_time
        print(f"🎯 AssemblyAI timestamp-based latency tracking started for session {self.session_id}")

    def process_audio_chunk(self, chunk_data):
        current_time = time.time() * 1000
        self.chunk_counter += 1

        chunk_info = {
            'chunk_id': self.chunk_counter,
            'timestamp': current_time,
            'size': len(chunk_data)
        }
        self.audio_chunks.append(chunk_info)

        if len(self.audio_chunks) > 100:
            self.audio_chunks.pop(0)

        print(f"📥 ASSEMBLYAI AUDIO CHUNK SENT:")
        print(f"   Chunk ID: {self.chunk_counter}")
        print(f"   Timestamp: {current_time:.1f}ms")
        print(f"   Size: {len(chunk_data)} bytes")

    def process_transcript_update(self, transcript_text, is_end_of_turn=False):
        if not transcript_text.strip():
            return

        current_time = time.time() * 1000
        self.transcript_count += 1

        print(f"📝 ASSEMBLYAI PROCESSING TRANSCRIPT #{self.transcript_count}:")
        print(f"   Text: '{transcript_text}'")
        print(f"   End of turn: {is_end_of_turn}")

        if self.audio_chunks:
            estimated_processing_time = 1500 if is_end_of_turn else 800
            target_audio_time = current_time - estimated_processing_time

            closest_chunk = None
            min_diff = float('inf')

            for chunk in self.audio_chunks:
                if chunk['chunk_id'] not in self.processed_chunks:
                    diff = abs(chunk['timestamp'] - target_audio_time)
                    if diff < min_diff:
                        min_diff = diff
                        closest_chunk = chunk

            if closest_chunk:
                actual_latency_ms = current_time - closest_chunk['timestamp']

                if 200 <= actual_latency_ms <= 5000:
                    self.processed_chunks.add(closest_chunk['chunk_id'])

                    self.latency_measurements.append({
                        'transcript': transcript_text,
                        'latency_ms': actual_latency_ms,
                        'is_end_of_turn': is_end_of_turn,
                        'transcript_number': self.transcript_count,
                        'audio_chunk_id': closest_chunk['chunk_id'],
                        'audio_chunk_time': closest_chunk['timestamp'],
                        'transcript_time': current_time
                    })

                    words = transcript_text.lower().split()
                    self.total_words_processed += len(words)

                    print(f"   📊 AssemblyAI actual latency recorded: {actual_latency_ms:.1f}ms")

    def get_latency_stats(self):
        if not self.latency_measurements:
            return {
                'total_words': self.total_words_processed,
                'measured_words': 0,
                'avg_latency_ms': 0,
                'min_latency_ms': 0,
                'max_latency_ms': 0,
                'p50_latency_ms': 0,
                'p95_latency_ms': 0,
                'p99_latency_ms': 0
            }

        latencies = [m['latency_ms'] for m in self.latency_measurements]
        latencies.sort()

        return {
            'total_words': self.total_words_processed,
            'measured_words': len(latencies),
            'avg_latency_ms': sum(latencies) / len(latencies),
            'min_latency_ms': min(latencies),
            'max_latency_ms': max(latencies),
            'p50_latency_ms': latencies[len(latencies) // 2],
            'p95_latency_ms': latencies[int(len(latencies) * 0.95)] if len(latencies) > 0 else 0,
            'p99_latency_ms': latencies[int(len(latencies) * 0.99)] if len(latencies) > 0 else 0
        }

    def export_latency_data(self):
        return {
            'session_id': self.session_id,
            'stats': self.get_latency_stats(),
            'measurements': self.latency_measurements
        }

def on_assemblyai_begin(session_id, event):
    """Handle AssemblyAI session begin event"""
    print(f"✅ AssemblyAI Session started: {event.id}")
    if session_id in assemblyai_streaming_results:
        assemblyai_streaming_results[session_id].append({
            'type': 'begin',
            'session_id': event.id,
            'timestamp': datetime.datetime.now().isoformat()
        })

    if session_id in assemblyai_streaming_latency_data:
        assemblyai_streaming_latency_data[session_id].start_audio_stream(time.time() * 1000)

def on_assemblyai_turn(session_id, event):
    """Handle AssemblyAI turn event"""
    print(f"🎤 ASSEMBLYAI TRANSCRIPT RECEIVED:")
    print(f"   Session: {session_id}")
    print(f"   Text: '{event.transcript}'")
    print(f"   End of turn: {event.end_of_turn}")
    print(f"   Timestamp: {datetime.datetime.now().isoformat()}")

    if session_id in assemblyai_streaming_results:
        assemblyai_streaming_results[session_id].append({
            'type': 'turn',
            'transcript': event.transcript,
            'end_of_turn': event.end_of_turn,
            'timestamp': datetime.datetime.now().isoformat()
        })

    if session_id in assemblyai_streaming_latency_data:
        assemblyai_streaming_latency_data[session_id].process_transcript_update(
            event.transcript,
            event.end_of_turn
        )

def on_assemblyai_terminated(session_id, event):
    """Handle AssemblyAI session termination event"""
    print(f"🔒 AssemblyAI Session terminated — processed {event.audio_duration_seconds} seconds of audio")
    if session_id in assemblyai_streaming_results:
        assemblyai_streaming_results[session_id].append({
            'type': 'terminated',
            'audio_duration_seconds': event.audio_duration_seconds,
            'timestamp': datetime.datetime.now().isoformat()
        })

    if session_id in assemblyai_streaming_latency_data:
        latency_stats = assemblyai_streaming_latency_data[session_id].get_latency_stats()
        print(f"📊 Final AssemblyAI latency stats for session {session_id}:")
        print(f"   Total words: {latency_stats['total_words']}")
        print(f"   Measured words: {latency_stats['measured_words']}")
        print(f"   Avg latency: {latency_stats['avg_latency_ms']:.1f}ms")
        print(f"   P95 latency: {latency_stats['p95_latency_ms']:.1f}ms")

def on_assemblyai_error(session_id, error):
    """Handle AssemblyAI streaming error"""
    print(f"❌ AssemblyAI Error: {error}")
    if session_id in assemblyai_streaming_results:
        assemblyai_streaming_results[session_id].append({
            'type': 'error',
            'error': str(error),
            'timestamp': datetime.datetime.now().isoformat()
        })

def start_assemblyai_streaming_session(session_id):
    """Start a new AssemblyAI streaming session"""
    if not SOUNDDEVICE_AVAILABLE:
        raise Exception("sounddevice not available. Please install it with: pip install sounddevice")

    if not ASSEMBLYAI_AVAILABLE:
        raise Exception("AssemblyAI SDK not available")

    try:
        # Configure AssemblyAI
        aai.settings.api_key = ASSEMBLYAI_API_KEY

        # Create streaming client
        from assemblyai.streaming.v3 import (
            StreamingClient,
            StreamingClientOptions,
            StreamingParameters,
            StreamingSessionParameters,
            StreamingEvents
        )

        client = StreamingClient(
            StreamingClientOptions(
                api_key=ASSEMBLYAI_API_KEY,
                api_host="streaming.assemblyai.com"
            )
        )

        # Set up event handlers
        client.on(StreamingEvents.Begin, lambda client, event: on_assemblyai_begin(session_id, event))
        client.on(StreamingEvents.Turn, lambda client, event: on_assemblyai_turn(session_id, event))
        client.on(StreamingEvents.Termination, lambda client, event: on_assemblyai_terminated(session_id, event))
        client.on(StreamingEvents.Error, lambda client, error: on_assemblyai_error(session_id, error))

        # Connect to streaming service
        client.connect(StreamingParameters(sample_rate=16000))

        # Store client in sessions
        if session_id in assemblyai_streaming_sessions:
            # Update existing session with new data
            assemblyai_streaming_sessions[session_id].update({
                'client': client,
                'start_time': datetime.datetime.now(),
                'is_active': True
            })
        else:
            # Create new session if it doesn't exist
            assemblyai_streaming_sessions[session_id] = {
                'client': client,
                'start_time': datetime.datetime.now(),
                'is_active': True
            }

        # Initialize results queue
        assemblyai_streaming_results[session_id] = []

        # Initialize latency tracker
        assemblyai_streaming_latency_data[session_id] = AssemblyAILatencyTracker(session_id)

        # Set up audio callback
        block_size = 1600  # 100ms chunks at 16kHz

        def callback(indata, frames, time, status):
            if status:
                print(f"⚠️ AssemblyAI Mic status: {status}")

            duration_ms = (len(indata) / 16000) * 1000
            if 50 <= duration_ms <= 1000:
                if session_id in assemblyai_streaming_sessions and assemblyai_streaming_sessions[session_id]['is_active']:
                    print(f"🔊 ASSEMBLYAI AUDIO CHUNK SENT:")
                    print(f"   Session: {session_id}")
                    print(f"   Duration: {duration_ms:.1f}ms")
                    print(f"   Size: {len(indata.tobytes())} bytes")

                    client.stream(indata.tobytes())

                    if session_id in assemblyai_streaming_latency_data:
                        try:
                            assemblyai_streaming_latency_data[session_id].process_audio_chunk(indata.tobytes())
                        except Exception as e:
                            print(f"⚠️ AssemblyAI Latency tracking error: {e}")
            else:
                print(f"⚠️ AssemblyAI Skipping chunk with invalid duration: {duration_ms:.2f} ms")

        # Start audio stream
        stream = sd.InputStream(
            samplerate=16000,
            channels=1,
            dtype="int16",
            blocksize=block_size,
            callback=callback
        )

        stream.start()
        assemblyai_streaming_sessions[session_id]['stream'] = stream

        return True

    except Exception as e:
        # Clean up on error
        if session_id in assemblyai_streaming_sessions:
            del assemblyai_streaming_sessions[session_id]
        if session_id in assemblyai_streaming_results:
            del assemblyai_streaming_results[session_id]
        if session_id in assemblyai_streaming_latency_data:
            del assemblyai_streaming_latency_data[session_id]
        raise e

def stop_assemblyai_streaming_session(session_id):
    """Stop an AssemblyAI streaming session"""
    if session_id in assemblyai_streaming_sessions:
        session = assemblyai_streaming_sessions[session_id]
        session['is_active'] = False

        # Stop audio stream
        if 'stream' in session:
            try:
                session['stream'].stop()
                session['stream'].close()
            except Exception as e:
                print(f"Error stopping AssemblyAI audio stream: {e}")

        # Disconnect client
        if 'client' in session:
            try:
                session['client'].disconnect()
            except Exception as e:
                print(f"Error disconnecting AssemblyAI client: {e}")

        # Clean up session
        del assemblyai_streaming_sessions[session_id]

    # Clean up latency data
    if session_id in assemblyai_streaming_latency_data:
        try:
            latency_stats = assemblyai_streaming_latency_data[session_id].get_latency_stats()
            if latency_stats['measured_words'] > 0:
                print(f"📊 Final AssemblyAI latency stats for session {session_id}:")
                print(f"   Total words: {latency_stats['total_words']}")
                print(f"   Measured words: {latency_stats['measured_words']}")
                print(f"   Avg latency: {latency_stats['avg_latency_ms']:.1f}ms")
                print(f"   P95 latency: {latency_stats['p95_latency_ms']:.1f}ms")
        except Exception as e:
            print(f"⚠️ Error getting final AssemblyAI latency stats: {e}")
        finally:
            del assemblyai_streaming_latency_data[session_id]

def run_assemblyai_streaming_task(session_id):
    """Run AssemblyAI streaming task in a thread"""
    try:
        start_assemblyai_streaming_session(session_id)
    except Exception as e:
        print(f"Error in AssemblyAI streaming task for session {session_id}: {str(e)}")
        if session_id in assemblyai_streaming_sessions:
            del assemblyai_streaming_sessions[session_id]

@app.route('/get_assemblyai_streaming_results', methods=['POST'])
def get_assemblyai_streaming_results():
    """Get results from an AssemblyAI streaming session"""
    try:
        data = request.get_json()
        session_id = data.get('session_id')

        if not session_id:
            return jsonify({
                'success': False,
                'error': 'Session ID required'
            }), 400

        if session_id not in assemblyai_streaming_results:
            return jsonify({
                'success': False,
                'error': 'Session not found'
            }), 404

        # Get results and clear them
        results = assemblyai_streaming_results[session_id].copy()
        assemblyai_streaming_results[session_id] = []

        # Get latency data if available
        latency_data = None
        if session_id in assemblyai_streaming_latency_data:
            try:
                latency_data = assemblyai_streaming_latency_data[session_id].export_latency_data()
            except Exception as e:
                print(f"⚠️ Error exporting AssemblyAI latency data: {e}")
                latency_data = None

        return jsonify({
            'success': True,
            'results': results,
            'latency_data': latency_data,
            'session_active': session_id in assemblyai_streaming_sessions
        })

    except Exception as e:
        print(f"❌ Error in get_assemblyai_streaming_results: {e}")
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500

@app.route('/get_assemblyai_streaming_latency', methods=['POST'])
def get_assemblyai_streaming_latency():
    """Get latency data from an AssemblyAI streaming session"""
    try:
        data = request.get_json()
        session_id = data.get('session_id')

        if not session_id:
            return jsonify({
                'success': False,
                'error': 'Session ID required'
            }), 400

        if session_id not in assemblyai_streaming_latency_data:
            return jsonify({
                'success': False,
                'error': 'Session not found'
            }), 404

        # Get current latency stats
        try:
            latency_stats = assemblyai_streaming_latency_data[session_id].get_latency_stats()
        except Exception as e:
            print(f"⚠️ Error getting AssemblyAI latency stats: {e}")
            latency_stats = {
                'total_words': 0,
                'measured_words': 0,
                'avg_latency_ms': 0,
                'min_latency_ms': 0,
                'max_latency_ms': 0,
                'p50_latency_ms': 0,
                'p95_latency_ms': 0,
                'p99_latency_ms': 0
            }

        return jsonify({
            'success': True,
            'latency_stats': latency_stats,
            'session_active': session_id in assemblyai_streaming_sessions
        })

    except Exception as e:
        print(f"❌ Error in get_assemblyai_streaming_latency: {e}")
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500

@app.route('/start_streaming', methods=['POST'])
def http_start_streaming():
    try:
        # Validate AssemblyAI availability
        if not ASSEMBLYAI_AVAILABLE:
            return jsonify({'success': False, 'error': 'AssemblyAI SDK not available. Install with: pip install assemblyai'}), 400
        if not SOUNDDEVICE_AVAILABLE:
            return jsonify({'success': False, 'error': 'sounddevice not available. Install with: pip install sounddevice'}), 400

        # Create a new streaming session id
        session_id = str(uuid.uuid4())

        # Initialize tracking containers
        assemblyai_streaming_results[session_id] = []
        assemblyai_streaming_latency_data[session_id] = AssemblyAILatencyTracker(session_id)

        # Mark session placeholder as active
        assemblyai_streaming_sessions[session_id] = {
            'is_active': True,
            'start_time': datetime.datetime.now()
        }

        # Start AssemblyAI streaming in a background thread
        socketio.start_background_task(target=run_assemblyai_streaming_task, session_id=session_id)

        return jsonify({'success': True, 'session_id': session_id})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500


@app.route('/stop_streaming', methods=['POST'])
def http_stop_streaming():
    try:
        data = request.get_json(silent=True) or {}
        session_id = data.get('session_id')
        if not session_id:
            return jsonify({'success': False, 'error': 'Session ID required'}), 400

        stop_assemblyai_streaming_session(session_id)
        return jsonify({'success': True, 'session_id': session_id})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500


@app.route('/get_streaming_results', methods=['POST'])
def http_get_streaming_results():
    try:
        data = request.get_json(silent=True) or {}
        session_id = data.get('session_id')
        if not session_id:
            return jsonify({'success': False, 'error': 'Session ID required'}), 400

        if session_id not in assemblyai_streaming_results:
            return jsonify({'success': False, 'error': 'Session not found'}), 404

        # Retrieve and clear buffered results
        results = assemblyai_streaming_results[session_id].copy()
        assemblyai_streaming_results[session_id] = []

        # Include latency snapshot if available
        latency_data = None
        if session_id in assemblyai_streaming_latency_data:
            try:
                latency_data = assemblyai_streaming_latency_data[session_id].export_latency_data()
            except Exception as e:
                print(f"⚠️ Error exporting latency data for session {session_id}: {e}")
                latency_data = None

        return jsonify({
            'success': True,
            'results': results,
            'latency_data': latency_data,
            'session_active': session_id in assemblyai_streaming_sessions
        })
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500


@app.route('/get_streaming_latency', methods=['POST'])
def http_get_streaming_latency():
    try:
        data = request.get_json(silent=True) or {}
        session_id = data.get('session_id')
        if not session_id:
            return jsonify({'success': False, 'error': 'Session ID required'}), 400

        if session_id not in assemblyai_streaming_latency_data:
            return jsonify({'success': False, 'error': 'Session not found'}), 404

        # Return current latency stats snapshot
        try:
            latency_stats = assemblyai_streaming_latency_data[session_id].get_latency_stats()
        except Exception as e:
            print(f"⚠️ Error getting latency stats for session {session_id}: {e}")
            latency_stats = {
                'total_words': 0,
                'measured_words': 0,
                'avg_latency_ms': 0,
                'min_latency_ms': 0,
                'max_latency_ms': 0,
                'p50_latency_ms': 0,
                'p95_latency_ms': 0,
                'p99_latency_ms': 0
            }

        return jsonify({
            'success': True,
            'latency_stats': latency_stats,
            'session_active': session_id in assemblyai_streaming_sessions
        })
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500

# Deepgram Live Streaming SocketIO Handlers
@socketio.on('start_deepgram_transcription')
def handle_start_deepgram_transcription():
    """Start Deepgram transcription for a client."""
    client_id = request.sid
    print(f"Starting Deepgram transcription for client: {client_id}")

    # Reset audio cursor and latency data
    deepgram_transcription_manager.audio_cursors[client_id] = 0.0
    deepgram_transcription_manager.latency_data[client_id] = []
    deepgram_transcription_manager.last_interim_latency[client_id] = None

    # Start transcription in a separate thread
    if client_id not in deepgram_transcription_manager.transcription_tasks:
        task = threading.Thread(target=start_deepgram_transcription_thread, args=(client_id,))
        task.daemon = True
        task.start()
        deepgram_transcription_manager.transcription_tasks[client_id] = task

@socketio.on('stop_deepgram_transcription')
def handle_stop_deepgram_transcription():
    """Stop Deepgram transcription for a client."""
    client_id = request.sid
    print(f"Stopping Deepgram transcription for client: {client_id}")

    # Calculate final latency statistics
    if client_id in deepgram_transcription_manager.latency_data:
        latency_data = deepgram_transcription_manager.latency_data[client_id]
        if latency_data:
            min_latency = min(latency_data)
            max_latency = max(latency_data)
            avg_latency = sum(latency_data) / len(latency_data)

            final_stats = {
                'min_latency': min_latency,
                'max_latency': max_latency,
                'avg_latency': round(avg_latency, 1),
                'total_measurements': len(latency_data)
            }

            print(f"Final latency stats for client {client_id}:")
            print(f"  Min: {min_latency}ms")
            print(f"  Max: {max_latency}ms")
            print(f"  Avg: {final_stats['avg_latency']}ms")
            print(f"  Total measurements: {final_stats['total_measurements']}")

            socketio.emit('final_latency_stats', final_stats, room=client_id)

    deepgram_transcription_manager.remove_client(client_id)

@socketio.on('deepgram_audio_data')
def handle_deepgram_audio_data(pcm_bytes):
    """Receive raw Int16 PCM frames as binary ArrayBuffer for Deepgram."""
    client_id = request.sid
    q = deepgram_transcription_manager.audio_queues.get(client_id)
    if not q:
        return
    try:
        # pcm_bytes already bytes (binary frame)
        q.put_nowait(pcm_bytes)
    except queue.Full:
        socketio.emit('back_pressure', {'message': 'Slow down audio'}, room=client_id)

# Deepgram Transcription Functions
def start_deepgram_transcription_thread(client_id):
    """Start Deepgram transcription in a separate thread."""
    try:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        loop.run_until_complete(transcribe_deepgram_audio(client_id))
    except Exception as e:
        print(f"Error in Deepgram transcription thread: {e}")
        socketio.emit('error', {'message': str(e)}, room=client_id)

async def transcribe_deepgram_audio(client_id):
    """Handle Deepgram transcription using WebSocket API with optimized settings."""
    websocket = None
    try:
        # Deepgram WebSocket URL with optimized settings for low latency and stable diarization
        # Buffer size: 100ms (1600 samples @ 16kHz) - optimized for network efficiency

        url = (
    "wss://api.deepgram.com/v1/listen?"
    "encoding=linear16&"
    "channels=1&"
    "sample_rate=16000&"
    "model=nova-3&"  # Changed from nova-2 to nova-3 for consistency
    "language=en-US&"
    "smart_format=true&"
    "punctuate=true&"
    "diarize=true&"
    "interim_results=true&"
    # Prefer utterance_end_ms to control end-of-utterance on silence:
    "utterance_end_ms=1000&"      # try 800–1200; 1000 is a good start
    "vad_events=true&"
    # "endpointing=500&"           # either remove, or set >= utterance_end_ms
    # "no_delay=true&"             # remove this for better pause detection
    "filler_words=false&"
    "profanity_filter=false"
)

        # Headers with API key
        headers = {
            "Authorization": f"Token {DEEPGRAM_API_KEY}"
        }

        # Connect to Deepgram WebSocket
        websocket = await websockets.connect(
            url,
            additional_headers=headers,
            ping_interval=20,
            ping_timeout=10
        )

        # Store the connection
        deepgram_transcription_manager.active_connections[client_id] = websocket

        print(f"Deepgram WebSocket connected for client: {client_id}")

        # Start receiving messages in a separate task
        receive_task = asyncio.create_task(receive_deepgram_messages(websocket, client_id))

        # Process audio data from queue
        while (client_id in deepgram_transcription_manager.active_connections and
               client_id in deepgram_transcription_manager.audio_queues):
            try:
                # Get audio data from queue
                try:
                    audio_data = deepgram_transcription_manager.audio_queues[client_id].get_nowait()
                except queue.Empty:
                    await asyncio.sleep(0.004)  # small yield (~4ms)
                    continue

                if audio_data:
                    await websocket.send(audio_data)

                    # Update cursor precisely (bytes / 32000 bytes per second)
                    # Each frame is now 100ms (1600 samples * 2 bytes per sample)
                    audio_seconds = len(audio_data) / (2 * 16000)
                    deepgram_transcription_manager.audio_cursors[client_id] += audio_seconds

            except Exception as e:
                print(f"Error in Deepgram audio loop: {e}")
                break

        # Cancel the receive task
        receive_task.cancel()
        try:
            await receive_task
        except asyncio.CancelledError:
            pass

    except Exception as e:
        print(f"Error in transcribe_deepgram_audio: {e}")
        socketio.emit('error', {'message': str(e)}, room=client_id)
    finally:
        # Clean up connection
        if websocket:
            try:
                await websocket.close()
            except:
                pass
        deepgram_transcription_manager.active_connections.pop(client_id, None)

async def receive_deepgram_messages(websocket, client_id):
    """Receive and process messages from Deepgram with optimized handling."""
    try:
        async for message in websocket:
            try:
                data = json.loads(message)

                if "type" in data:
                    if data["type"] == "Results":
                        await process_deepgram_results(data, client_id)
                    elif data["type"] == "SpeechStarted":
                        socketio.emit('status', {'message': 'Speech detected'}, room=client_id)
                    elif data["type"] == "SpeechEnded":
                        socketio.emit('status', {'message': 'Speech ended'}, room=client_id)
                    elif data["type"] == "Error":
                        print(f"Deepgram error: {data}")
                        socketio.emit('error', {'message': str(data)}, room=client_id)

            except json.JSONDecodeError:
                print(f"Invalid JSON message: {message}")
            except Exception as e:
                print(f"Error processing Deepgram message: {e}")

    except websockets.exceptions.ConnectionClosed:
        print("Deepgram WebSocket connection closed")
    except Exception as e:
        print(f"Error in receive_deepgram_messages: {e}")

async def process_deepgram_results(data, client_id):
    """Process Deepgram results with latency measurement."""
    try:
        # Log the complete JSON structure from Deepgram
        print(f"\n=== DEEPGRAM JSON RESULT ===")
        print(f"Client ID: {client_id}")
        print(f"Complete JSON: {json.dumps(data, indent=2)}")
        print(f"=============================\n")

        if "channel" in data and "alternatives" in data["channel"]:
            alternatives = data["channel"]["alternatives"]
            if alternatives and len(alternatives) > 0:
                transcript = alternatives[0].get("transcript", "")
                is_final = data.get("is_final", False)

                # Log the specific fields we're using for latency calculation
                start = data.get("start", 0.0)
                duration = data.get("duration", 0.0)
                print(f"LATENCY FIELDS - Start: {start}, Duration: {duration}, Start+Duration: {start + duration}")

                if transcript.strip():
                    # Extract speaker info efficiently
                    speaker_info = extract_speaker_info(alternatives[0])
                    full_transcript = speaker_info + transcript

                    # Debug speaker extraction
                    print(f"SPEAKER DEBUG - Raw speaker_info: '{speaker_info}'")
                    print(f"SPEAKER DEBUG - Full transcript: '{full_transcript}'")
                    print(f"SPEAKER DEBUG - Speaker for frontend: '{speaker_info.replace(': ', '') if speaker_info else None}'")

                    # Calculate latency using Deepgram's method (only for interim results)
                    if not is_final:
                        latency = calculate_deepgram_latency(data, client_id)
                        if latency is not None:
                            socketio.emit('latency', {'latency': latency}, room=client_id)
                            print(f"Sent latency update to frontend: {latency}ms")
                            # Store last interim latency for final results
                            deepgram_transcription_manager.last_interim_latency[client_id] = latency
                    else:
                        # For final results, use the last interim latency if available
                        if client_id in deepgram_transcription_manager.last_interim_latency:
                            latency = deepgram_transcription_manager.last_interim_latency[client_id]
                            socketio.emit('latency', {'latency': latency}, room=client_id)
                            print(f"Sent final latency update to frontend: {latency}ms")

                    # Emit to client using the same format as other providers
                    socketio.emit('transcription_result', {
                        'transcript': full_transcript,
                        'is_final': is_final,
                        'timestamp': datetime.datetime.now().strftime('%H:%M:%S'),
                        'speaker_segments': [{'speaker': speaker_info.replace(': ', '') if speaker_info else None, 'text': transcript}],
                        'latency_ms': latency if 'latency' in locals() else None
                    }, room=client_id)

                    print(f"{'Final' if is_final else 'Interim'} Transcript: {full_transcript}")

    except Exception as e:
        print(f"Error processing Deepgram results: {e}")

def calculate_deepgram_latency(data, client_id):
    """Calculate latency using Deepgram's method: X - Y."""
    try:
        # X = Audio cursor (amount of audio submitted)
        audio_cursor = deepgram_transcription_manager.audio_cursors.get(client_id, 0.0)

        # Y = Transcript cursor (latest word's end time from words array)
        words = data.get("channel", {}).get("alternatives", [{}])[0].get("words", [])

        if not words:
            print("No words found in result, cannot calculate latency")
            return None

        # Get the latest word's end time
        latest_word = words[-1]
        latest_word_end = latest_word.get("end", 0.0)

        # Total latency = X - Y
        total_latency = audio_cursor - latest_word_end

        # Convert to milliseconds
        latency_ms = round(total_latency * 1000)

        # Store raw latency values for statistics
        if client_id in deepgram_transcription_manager.latency_data:
            deepgram_transcription_manager.latency_data[client_id].append(latency_ms)
            # Keep only last 20 measurements
            if len(deepgram_transcription_manager.latency_data[client_id]) > 20:
                deepgram_transcription_manager.latency_data[client_id].pop(0)

        print(f"\n=== DEEPGRAM LATENCY CALCULATION DETAILS ===")
        print(f"Client ID: {client_id}")
        print(f"X (Audio cursor): {audio_cursor:.6f}s")
        print(f"Y (Latest word end): {latest_word_end:.6f}s")
        print(f"  - Latest word: '{latest_word.get('word', '')}'")
        print(f"  - Word end time: {latest_word_end:.6f}s")
        print(f"Total Latency (X - Y): {total_latency:.6f}s = {latency_ms}ms")
        print(f"=============================================\n")

        return latency_ms

    except Exception as e:
        print(f"Error calculating Deepgram latency: {e}")
        return None

@app.route('/debug_accuracy', methods=['POST'])
def debug_accuracy():
    """Debug endpoint to show exactly how industry-standard accuracy is calculated"""
    try:
        data = request.get_json()
        ground_truth = data.get('ground_truth', '')
        transcript = data.get('transcript', '')
        mode = data.get('mode', 'general')

        # Show the step-by-step processing
        debug_info = {
            'original': {
                'ground_truth': ground_truth,
                'transcript': transcript,
                'mode': mode
            },
            'processing_steps': {}
        }

        # Step 1: Extract speaker labels
        def extract_speakers(text):
            speakers = {
                'speaker_labels': re.findall(r'Speaker\s+\d+:', text),
                'healthscribe_roles': re.findall(r'\b(Doctor|Patient):', text),
                'healthscribe_clinical': re.findall(r'\b(CLINICIAN_\d+|PATIENT_\d+):', text),
                'aws_speakers': re.findall(r'\bspk_\d+:', text),
                'numbered_speakers': re.findall(r'^\d+:', text, flags=re.MULTILINE)
            }
            return speakers

        debug_info['processing_steps']['speaker_labels_found'] = {
            'ground_truth': extract_speakers(ground_truth),
            'transcript': extract_speakers(transcript)
        }

        # Step 2: Show normalization process
        def normalize_debug(text, mode='general'):
            """Debug version of normalize function"""
            steps = {'original': text}

            if not text:
                return steps

            # Strip speaker labels
            if mode == 'healthscribe':
                text_no_speakers = strip_speaker_labels_healthscribe(text)
            else:
                text_no_speakers = strip_speaker_labels_general(text)
            steps['removed_speaker_labels'] = text_no_speakers

            # Remove parenthetical notes
            text_no_parens = re.sub(r"\([^)]*\)", "", text_no_speakers)
            steps['removed_parenthetical'] = text_no_parens

            # Remove markdown symbols
            text_no_markdown = re.sub(r"[*_#>`~]", "", text_no_parens)
            steps['removed_markdown'] = text_no_markdown

            # Normalize quotes and dashes
            text_normalized = text_no_markdown.replace("—", " ").replace("–", " ")
            text_normalized = text_normalized.replace(""", '"').replace(""", '"')
            text_normalized = text_normalized.replace("'", "'").replace("'", "'")
            steps['normalized_punctuation'] = text_normalized

            # Convert to lowercase and normalize whitespace
            text_final = re.sub(r'\s+', ' ', text_normalized).strip().lower()
            steps['final_normalized'] = text_final

            return steps

        debug_info['processing_steps']['ground_truth_normalization'] = normalize_debug(ground_truth, mode)
        debug_info['processing_steps']['transcript_normalization'] = normalize_debug(transcript, mode)

        # Step 3: Calculate actual accuracy using industry standard
        accuracy, wer, ground_final, transcribed_final = compute_accuracy(ground_truth, transcript, mode)

        # Step 4: Word-level analysis
        ground_words = ground_final.split()
        transcript_words = transcribed_final.split()

        # Calculate edit distance details
        try:
            import editdistance
            edit_distance = editdistance.eval(ground_words, transcript_words)
            using_editdistance = True
        except ImportError:
            from jiwer import wer as jiwer_wer
            edit_distance = int(jiwer_wer(ground_final, transcribed_final) * len(ground_words))
            using_editdistance = False

        debug_info['final_calculation'] = {
            'normalized_ground_truth': ground_final,
            'normalized_transcript': transcribed_final,
            'ground_truth_words': ground_words,
            'transcript_words': transcript_words,
            'ground_truth_word_count': len(ground_words),
            'transcript_word_count': len(transcript_words),
            'edit_distance': edit_distance,
            'wer': round(wer * 100, 2),
            'accuracy': round(accuracy, 2),
            'calculation_method': 'editdistance' if using_editdistance else 'jiwer fallback'
        }

        # Step 5: Example calculation breakdown
        if len(ground_words) > 0:
            debug_info['calculation_breakdown'] = {
                'formula': 'Accuracy = (1 - WER) × 100',
                'wer_formula': 'WER = Edit Distance / Reference Word Count',
                'edit_distance': edit_distance,
                'reference_words': len(ground_words),
                'wer_decimal': round(wer, 4),
                'wer_percentage': round(wer * 100, 2),
                'accuracy_calculation': f"(1 - {wer:.4f}) × 100 = {accuracy:.2f}%"
            }

        return jsonify({
            'success': True,
            'debug_info': debug_info
        })

    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500

@app.route('/test_speaker_removal', methods=['POST'])
def test_speaker_removal():
    """Quick test endpoint for speaker label removal"""
    try:
        data = request.get_json()
        test_text = data.get('text', '')

        print(f"\n🧪 TESTING SPEAKER LABEL REMOVAL:")
        print(f"Input: '{test_text}'")

        # Test both functions
        general_result = strip_speaker_labels_general(test_text)
        healthscribe_result = strip_speaker_labels_healthscribe(test_text)

        return jsonify({
            'success': True,
            'input': test_text,
            'general_result': general_result,
            'healthscribe_result': healthscribe_result,
            'general_removed': len(test_text) - len(general_result),
            'healthscribe_removed': len(test_text) - len(healthscribe_result)
        })

    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500

@app.route('/test_deepgram', methods=['GET'])
def test_deepgram():
    """Test endpoint to verify Deepgram client is working"""
    try:
        if not DEEPGRAM_AVAILABLE:
            return jsonify({
                'success': False,
                'error': 'Deepgram SDK not available'
            })

        if not deepgram_client:
            return jsonify({
                'success': False,
                'error': 'Deepgram client not initialized'
            })

        if DEEPGRAM_API_KEY == 'your-deepgram-api-key-here':
            return jsonify({
                'success': False,
                'error': 'Deepgram API key not configured'
            })

        # Test basic client functionality
        return jsonify({
            'success': True,
            'message': 'Deepgram client is available and configured',
            'client_type': str(type(deepgram_client)),
            'api_key_configured': DEEPGRAM_API_KEY != 'your-deepgram-api-key-here'
        })

    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500

# Summary Generation Functions
def get_summary_prompt_general(transcription):
    """Summary prompt for general models (Claude, Nova)"""
    return f"""
        Please convert the following medical transcription into a medical summary format with clear sections and bullet points for easy reading.

        Format the response exactly as follows:

        SUMMARY
        Reason for Visit:
        [Primary reason for visit stated concisely in clinical terms]

        VITALS AND STATISTICS
        • [List any vital signs mentioned in the transcription]
        • [Include any relevant measurements or statistics]

        MEDICAL HISTORY:
        [Chronic conditions, medications, allergies, etc. Use dashes if more than one condition.]

        PHYSICAL EXAM FINDINGS
        • [List physical examination findings mentioned]
        • [Include any notable observations or assessments]
        . [Document objective clinician findings only. Organize by system (General, Musculoskeletal, Cardiovascular, Respiratory, Neurological, Skin). Use concise, clinical style in third person. Record normal findings explicitly. Keep strictly to observed/measured facts without interpretation.]


        DIAGNOSIS
        [Primary diagnosis or suspected conditions, also include labs, imaging, monitoring results with percentages or quantitative findings as available.]

        ENCOUNTER PLAN
        [Detailed plan including diagnostics, treatments, follow-up, lifestyle recommendations, and medication considerations. Use dashes for multiple steps. Include reasoning and clinical decision-making.
        - Add educational elements provided to the patient regarding meniscal injuries and potential treatment options, even if not in benchmark.
        - Include advice about avoiding activities that exacerbate pain, even if missing in testing.]

        Key requirements:
        - Use bullet points (•) for easy reading
        - Keep sections concise and scannable
        - Only include information mentioned in the transcription
        - Use clear, clinical language
        - Focus on actionable information

        Transcription:
        {transcription}
    """

def get_summary_prompt_titan(transcription):
    """Summary prompt optimized for Titan models"""
    return f"""
        Task: Create medical summary from transcription.

        Instructions: Convert the medical transcription into a concise summary with clear sections and bullet points.

        Summary Format:

        SUMMARY

        Reason for Visit:

        • [Primary reason for visit]


        VITALS AND STATISTICS

        • [Vital signs mentioned]

        • [Relevant measurements]


        PHYSICAL EXAM FINDINGS

        • [Physical examination findings]

        • [Notable observations]


        DIAGNOSIS

        [Primary diagnosis or suspected conditions]


        ENCOUNTER PLAN

        • [Treatment recommendations]

        • [Medication prescriptions]

        • [Follow-up instructions]

        • [Lifestyle recommendations]


        Requirements:
        - Use bullet points (•) for reading
        - Start each section content on a new line after the header
        - Place one blank line between sections
        - Keep sections concise and scannable
        - Only include information from transcription
        - Use clear, clinical language
        - Focus on actionable information

        Medical Transcription:
        {transcription}
    """

def get_appropriate_prompts(selected_model):
    """Get the appropriate prompt functions based on the selected model."""
    if selected_model == "Titan Text Express":
        return get_summary_prompt_titan
    elif selected_model in ["OpenAI GPT-4", "OpenAI GPT-4o", "OpenAI GPT-3.5 Turbo"]:
        return get_summary_prompt_general
    elif selected_model in ["Gemini 2.5 Flash", "Gemini 2.0 Flash", "Gemini 1.5 Pro"]:
        return get_summary_prompt_general
    else:
        return get_summary_prompt_general

def get_model_id(selected_model):
    """Get the appropriate model ID or inference profile ARN based on selected model."""
    if selected_model == "Claude 3.7 Sonnet":
        return CLAUDE_37_SONNET_PROFILE_ARN if CLAUDE_37_SONNET_PROFILE_ARN else None
    elif selected_model == "Nova Pro":
        return "amazon.nova-pro-v1:0"
    elif selected_model == "Titan Text Express":
        return "amazon.titan-text-express-v1"
    elif selected_model == "OpenAI GPT-4":
        return "gpt-4"
    elif selected_model == "OpenAI GPT-4o":
        return "gpt-4o"
    elif selected_model == "OpenAI GPT-3.5 Turbo":
        return "gpt-3.5-turbo"
    elif selected_model == "Gemini 2.5 Flash":
        return "gemini-2.5-flash"
    elif selected_model == "Gemini 2.0 Flash":
        return "gemini-2.0-flash-exp"
    elif selected_model == "Gemini 1.5 Pro":
        return "gemini-1.5-pro"
    else:
        return None

def create_request_body(selected_model, prompt):
    """Create the appropriate request body based on the selected model."""
    if selected_model == "Claude 3.7 Sonnet":
        return {
            "anthropic_version": "bedrock-2023-05-31",
            "messages": [
                {"role": "user", "content": [{"type": "text", "text": prompt}]}
            ],
            "max_tokens": 4000,
            "temperature": 0.7
        }
    elif selected_model == "Nova Pro":
        return {
            "messages": [
                {"role": "user", "content": [{"text": prompt}]}
            ]
        }
    elif selected_model == "Titan Text Express":
        return {
            "inputText": prompt,
            "textGenerationConfig": {
                "maxTokenCount": 4000,
                "temperature": 0.7,
                "topP": 0.9,
                "stopSequences": []
            }
        }
    elif selected_model in ["OpenAI GPT-4", "OpenAI GPT-4o", "OpenAI GPT-3.5 Turbo"]:
        # OpenAI uses direct API call, not request body for Bedrock
        return {"prompt": prompt, "model": selected_model}
    return None

def parse_response(selected_model, result):
    """Parse the response based on the selected model's format."""
    if selected_model == "Claude 3.7 Sonnet":
        return result["content"][0]["text"]
    elif selected_model == "Nova Pro":
        return result["output"]["message"]["content"][0]["text"]
    elif selected_model == "Titan Text Express":
        return result["results"][0]["outputText"]
    elif selected_model in ["OpenAI GPT-4", "OpenAI GPT-4o", "OpenAI GPT-3.5 Turbo"]:
        # OpenAI response is already a string from the API call
        return result
    return None

@app.route('/generate_summary', methods=['POST'])
def generate_summary():
    """Generate summary from transcription using AWS Bedrock or OpenAI models"""
    try:
        data = request.get_json()
        transcription = data.get('transcription', '')
        selected_model = data.get('model', 'Nova Pro')

        if not transcription.strip():
            return jsonify({
                'success': False,
                'error': 'Transcription text is required'
            }), 400

        # Check if OpenAI model is selected
        is_openai_model = selected_model in ["OpenAI GPT-4", "OpenAI GPT-4o", "OpenAI GPT-3.5 Turbo"]

        # Check if Gemini model is selected
        is_gemini_model = selected_model in ["Gemini 2.5 Flash", "Gemini 2.0 Flash", "Gemini 1.5 Pro"]

        if is_gemini_model:
            # Handle Gemini API call
            if not GEMINI_AVAILABLE or not gemini_client:
                return jsonify({
                    'success': False,
                    'error': 'Gemini not available. Please install google-generativeai package and set GEMINI_API_KEY environment variable.'
                }), 400

            # Get appropriate prompt
            summary_prompt_func = get_appropriate_prompts(selected_model)
            prompt = summary_prompt_func(transcription)
            model_id = get_model_id(selected_model)

            if not model_id:
                return jsonify({
                    'success': False,
                    'error': f'{selected_model} model ID not found.'
                }), 400

            # Call Gemini API
            try:
                model = genai.GenerativeModel(model_id)
                response = model.generate_content(
                    prompt,
                    generation_config={
                        'max_output_tokens': 4000,
                        'temperature': 0.7
                    }
                )

                if not response.text:
                    return jsonify({
                        'success': False,
                        'error': 'Failed to get response from Gemini'
                    }), 500

                summary = response.text.strip()

                return jsonify({
                    'success': True,
                    'summary': summary,
                    'model_used': selected_model
                })
            except Exception as e:
                error_msg = str(e)
                print(f"❌ Gemini API error: {error_msg}")
                return jsonify({
                    'success': False,
                    'error': f'Gemini API error: {error_msg}'
                }), 500

        elif is_openai_model:
            # Handle OpenAI API call
            if not OPENAI_AVAILABLE or not openai_client:
                return jsonify({
                    'success': False,
                    'error': 'OpenAI not available. Please install openai package and set OPENAI_API_KEY environment variable.'
                }), 400

            # Get appropriate prompt
            summary_prompt_func = get_appropriate_prompts(selected_model)
            prompt = summary_prompt_func(transcription)
            model_id = get_model_id(selected_model)

            if not model_id:
                return jsonify({
                    'success': False,
                    'error': f'{selected_model} model ID not found.'
                }), 400

            # Call OpenAI API
            try:
                response = openai_client.chat.completions.create(
                    model=model_id,
                    messages=[
                        {"role": "user", "content": prompt}
                    ],
                    max_tokens=4000,
                    temperature=0.7
                )

                summary = response.choices[0].message.content

                if not summary:
                    return jsonify({
                        'success': False,
                        'error': 'Failed to get response from OpenAI'
                    }), 500

                return jsonify({
                    'success': True,
                    'summary': summary,
                    'model_used': selected_model
                })
            except Exception as e:
                error_msg = str(e)
                print(f"❌ OpenAI API error: {error_msg}")
                return jsonify({
                    'success': False,
                    'error': f'OpenAI API error: {error_msg}'
                }), 500

        else:
            # Handle AWS Bedrock models
            if not BEDROCK_AVAILABLE or not BOTO3_AVAILABLE:
                return jsonify({
                    'success': False,
                    'error': 'AWS Bedrock not available. boto3 is required.'
                }), 400

            # Get appropriate prompt
            summary_prompt_func = get_appropriate_prompts(selected_model)
            prompt = summary_prompt_func(transcription)
            model_id = get_model_id(selected_model)

            if not model_id:
                return jsonify({
                    'success': False,
                    'error': f'{selected_model} model configuration not found. Please check your environment variables.'
                }), 400

            # Create Bedrock client
            bedrock = boto3.client(
                service_name='bedrock-runtime',
                region_name=AWS_REGION
            )

            # Create request body
            request_body = create_request_body(selected_model, prompt)
            if not request_body:
                return jsonify({
                    'success': False,
                    'error': f'Failed to create request body for {selected_model}'
                }), 400

            # Invoke model
            response = bedrock.invoke_model(
                modelId=model_id,
                body=json.dumps(request_body),
                contentType="application/json",
                accept="application/json"
            )

            result = json.loads(response['body'].read())
            summary = parse_response(selected_model, result)

            if not summary:
                return jsonify({
                    'success': False,
                    'error': 'Failed to parse response from model'
                }), 500

            return jsonify({
                'success': True,
                'summary': summary,
                'model_used': selected_model
            })

    except Exception as e:
        error_msg = str(e)
        print(f"❌ Summary generation error: {error_msg}")

        if "not authorized" in error_msg.lower() or "access" in error_msg.lower():
            return jsonify({
                'success': False,
                'error': f'Access denied for {selected_model}. Please check your API key or permissions.'
            }), 403

        return jsonify({
            'success': False,
            'error': f'Failed to generate summary: {error_msg}'
        }), 500

@app.route('/get_available_summary_models', methods=['GET'])
def get_available_summary_models():
    """Get list of available summary generation models"""
    available_models = []

    # AWS Bedrock models
    if CLAUDE_37_SONNET_PROFILE_ARN:
        available_models.append("Claude 3.7 Sonnet")

    available_models.append("Nova Pro")
    available_models.append("Titan Text Express")

    # OpenAI models
    if OPENAI_AVAILABLE and openai_client:
        available_models.append("OpenAI GPT-4o")
        available_models.append("OpenAI GPT-4")
        available_models.append("OpenAI GPT-3.5 Turbo")

    # Gemini models
    if GEMINI_AVAILABLE and gemini_client and GEMINI_API_KEY != 'your-gemini-api-key-here':
        available_models.append("Gemini 2.5 Flash")
        available_models.append("Gemini 2.0 Flash")
        available_models.append("Gemini 1.5 Pro")

    return jsonify({
        'success': True,
        'models': available_models
    })

if __name__ == '__main__':
    socketio.run(app, debug=True, host='0.0.0.0', port=5001, allow_unsafe_werkzeug=True)

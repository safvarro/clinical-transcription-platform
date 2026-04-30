# Clinical Transcription Platform

This project is a Flask-based web application for medical transcription workflows.  
It supports file-based and real-time transcription using multiple providers, plus summary generation and evidence mapping.

## Features

- Multi-provider transcription support (AWS, Deepgram, AssemblyAI, Gemini)
- Real-time updates via Socket.IO
- Summary generation endpoints
- Evidence mapping views
- Basic transcription evaluation and utility routes

## Tech Stack

- Python 3
- Flask + Flask-SocketIO
- NLTK / jiwer / editdistance
- AWS SDK (`boto3`, `amazon-transcribe`)
- Deepgram, AssemblyAI, Gemini, OpenAI SDKs

## Project Structure

- `app.py` - main Flask + Socket.IO server
- `templates/` - HTML templates
- `static/` - frontend JS/CSS assets
- `data/` - local sample/input data
- `output/` - generated output artifacts
- `temp_uploads/` - temporary upload storage
- `setup_nltk.py` - NLTK bootstrap helper
- `requirements.txt` - Python dependencies

## Prerequisites

- Python 3.10+ recommended
- `pip`
- (Optional) API keys / AWS credentials for the providers you want to use

## Setup

1. Create and activate a virtual environment:

```bash
python3 -m venv myenv
source myenv/bin/activate
```

2. Install dependencies:

```bash
pip install -r requirements.txt
```

3. Download NLTK resources:

```bash
python setup_nltk.py
```

4. Configure environment variables in `.env` (or shell):

```env
AWS_ACCESS_KEY_ID=
AWS_SECRET_ACCESS_KEY=
AWS_REGION=us-east-1
FLASK_SECRET_KEY=

ASSEMBLYAI_API_KEY=
DEEPGRAM_API_KEY=
GEMINI_API_KEY=
OPENAI_API_KEY=

# Optional depending on your AWS setup
S3_BUCKET=
DATA_ACCESS_ROLE_ARN=
CLAUDE_37_SONNET_PROFILE_ARN=
NOVA_PRO_PROFILE_ARN=
```

## Run Locally

Start the development server:

```bash
python app.py
```

By default, the app runs on:

- `http://0.0.0.0:5001`

Open in browser:

- `http://localhost:5001`

## Notes

- The app starts even if some provider SDKs are missing; related features are disabled automatically.
- Keep secrets only in local environment variables and never commit real keys.
- `temp_uploads/` is used at runtime and can be safely cleared.

## Troubleshooting

- If NLTK errors appear, re-run:

```bash
python setup_nltk.py
```

- If a provider feature fails, confirm its API key/credentials are set and valid.


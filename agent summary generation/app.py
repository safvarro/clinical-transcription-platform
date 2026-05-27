import streamlit as st
import json
import boto3
import os
from datetime import datetime
from dotenv import load_dotenv
from prompts import (
    get_summary_prompt_general, get_summary_prompt_titan
)

# Load environment variables
load_dotenv()

def validate_aws_credentials():
    """Check if AWS credentials are configured."""
    return os.getenv('AWS_ACCESS_KEY_ID') and os.getenv('AWS_SECRET_ACCESS_KEY')


def create_bedrock_client():
    """Create and return a configured Bedrock client."""
    return boto3.client(
        service_name='bedrock-runtime',
        region_name=os.getenv('AWS_REGION', 'us-east-1'),
        aws_access_key_id=os.getenv('AWS_ACCESS_KEY_ID'),
        aws_secret_access_key=os.getenv('AWS_SECRET_ACCESS_KEY')
    )


def get_appropriate_prompts(selected_model):
    """Get the appropriate prompt functions based on the selected model."""
    if selected_model == "Titan Text Express":
        return get_summary_prompt_titan
    else:
        # For Claude and Nova models
        return get_summary_prompt_general


def get_model_id(selected_model):
    """Get the appropriate model ID or inference profile ARN based on selected model."""
    if selected_model == "Claude 3.7 Sonnet":
        return os.getenv('CLAUDE_37_SONNET_PROFILE_ARN')
    elif selected_model == "Nova Pro":
        return "amazon.nova-pro-v1:0"  # Direct model ID
    elif selected_model == "Titan Text Express":
        return "amazon.titan-text-express-v1"  # Direct model ID (simpler version)
    else:
        st.error(f"Unknown model: {selected_model}")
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


def parse_response(selected_model, result):
    """Parse the response based on the selected model's format."""
    if selected_model == "Claude 3.7 Sonnet":
        return result["content"][0]["text"]
    elif selected_model == "Nova Pro":
        return result["output"]["message"]["content"][0]["text"]
    elif selected_model == "Titan Text Express":
        return result["results"][0]["outputText"]

def generate_summary(transcription, selected_model):
    """Generate summary from transcription using selected model."""
    bedrock = create_bedrock_client()
    summary_prompt_func = get_appropriate_prompts(selected_model)
    prompt = summary_prompt_func(transcription)
    model_id = get_model_id(selected_model)

    if not model_id:
        st.error(f"{selected_model} model configuration not found.")
        return None

    try:
        request_body = create_request_body(selected_model, prompt)

        response = bedrock.invoke_model(
            modelId=model_id,
            body=json.dumps(request_body),
            contentType="application/json",
            accept="application/json"
        )

        result = json.loads(response['body'].read())
        return parse_response(selected_model, result)

    except Exception as e:
        error_msg = str(e)
        st.error(f"❌ Failed to generate summary: {error_msg}")

        if "not authorized" in error_msg.lower() or "access" in error_msg.lower():
            st.error(f"🔒 Access denied for {selected_model}")

        return None

def setup_model_selection():
    """Setup and return the model selection interface."""
    st.sidebar.header("Model Selection")

    claude_37_arn = os.getenv('CLAUDE_37_SONNET_PROFILE_ARN')
    nova_pro_arn = os.getenv('NOVA_PRO_PROFILE_ARN')

    available_models = []
    if claude_37_arn:
        available_models.append("Claude 3.7 Sonnet")

    # Nova Pro and Titan Text Express are always available as they use direct model IDs
    available_models.append("Nova Pro")
    available_models.append("Titan Text Express")

    if not available_models:
        st.error("❌ No models available. Please check your configuration.")
        return None

    selected_model = st.sidebar.selectbox(
        "Choose Model:",
        available_models,
        help="Select the AI model to use for generating summaries"
    )

    st.session_state.selected_model = selected_model
    return selected_model


def handle_file_upload():
    """Handle file upload and return transcription text."""
    uploaded_file = st.file_uploader(
        "Upload transcription file",
        type=['txt'],
        help="Upload a .txt file containing medical transcription"
    )

    if uploaded_file is not None:
        try:
            transcription_text = uploaded_file.read().decode('utf-8')
            st.success(f"✅ File uploaded: {uploaded_file.name}")
            return transcription_text
        except Exception as e:
            st.error(f"Error reading file: {str(e)}")

    return ""


def create_generation_buttons(transcription_text, selected_model):
    """Create the generation button and handle the logic for summary."""
    # Create a more compact button layout
    col1, col2, col3 = st.columns([1, 2, 1])

    with col2:
        if st.button("Generate Summary", type="primary"):
            if not transcription_text.strip():
                st.error("Please upload a transcription file.")
            else:
                with st.spinner("Generating summary..."):
                    try:
                        # Generate summary
                        summary = generate_summary(transcription_text, selected_model)
                        if not summary:
                            st.error("❌ Failed to generate summary.")
                            return

                        # Store in session state
                        st.session_state.summary = summary
                        st.session_state.transcription = transcription_text
                        st.session_state.model_used = selected_model

                        st.success("✅ Summary generated successfully!")

                    except Exception as e:
                        st.error(f"❌ Error generating summary: {str(e)}")


def display_summaries():
    """Display the generated summary."""
    st.header("Generated Summary")

    if 'summary' in st.session_state:
        if 'model_used' in st.session_state:
            st.info(f"Generated using: {st.session_state.model_used}")

        st.markdown(st.session_state.summary)

        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"summary_{timestamp}.txt"

        # Create a more compact download button layout
        col1, col2, col3 = st.columns([1, 2, 1])

        with col2:
            st.download_button(
                label="📥 Download Summary",
                data=st.session_state.summary,
                file_name=filename,
                mime="text/plain"
            )
    else:
        st.info("Generate summary to see it here.")


def main():
    """Main application function."""
    st.set_page_config(
        page_title="Summary Generator",
        layout="wide"
    )

    st.title("Summary Generator")

    # Check AWS credentials
    if not validate_aws_credentials():
        st.error("❌ AWS credentials not configured properly. Please check your .env file.")
        st.info("Required environment variables: AWS_ACCESS_KEY_ID, AWS_SECRET_ACCESS_KEY, AWS_REGION")
        return

    # Setup model selection
    selected_model = setup_model_selection()
    if not selected_model:
        return

    # Main content area
    st.header("Input Transcription")
    transcription_text = handle_file_upload()

    # Create generation buttons
    create_generation_buttons(transcription_text, selected_model)

    # Display summaries
    display_summaries()


if __name__ == "__main__":
    main()

import os
import json
from openai import OpenAI
from dotenv import load_dotenv

load_dotenv()  # loads variables from .env
api_key = os.getenv("OPENAI_API_KEY")

client = OpenAI(api_key=api_key)

def get_guardrail_prompt(transcription, summary):
    return f"""
    You are a clinical summary guardrail agent.
    You will receive:
    1. Transcript of a patient-doctor encounter
    2. A generated medical summary with multiple sections

    Required sections:
      - Reason for Visit
      - Vitals and Statistics
      - Medical History
      - Physical Exam Findings
      - Diagnosis
      - Encounter Plan

    Your job:
    - For each section in the generated summary, compare its contents to the transcript.
      * Mark hallucinations: claims not supported by the transcript.
      * Mark missing_info: details in transcript missing from that section.
      * Provide actionable recommendations.
    - If the summary includes sections beyond the required set, flag them as "unexpected_sections".
    - If required sections are missing, list them under "missing_sections".

    CRITICAL EVALUATION RULES:
    - ONLY flag information as "missing_info" if it was ACTUALLY PRESENT in the transcript but missing from the summary
    - Do NOT flag the absence of information that was never discussed in the transcript
    - For sections like "Vitals and Statistics" and "Physical Exam Findings": if no exam/vitals were performed, the summary should state "None provided" or similar - this is CORRECT, not missing
    - ONLY provide recommendations when there are actual issues (hallucinations or missing_info)
    - Do NOT provide recommendations that just confirm everything is correct

    Output strictly in JSON with this structure:

    {{
      "section_reviews": {{
        "<section name>": {{
          "hallucinations": [{{"span": "...", "reason": "..."}}],
          "missing_info": [{{"detail": "...", "reason": "..."}}],
          "recommendations": ["..."]
        }}
      }},
      "unexpected_sections": ["..."],
      "missing_sections": ["..."],
      "overall_status": "pass" | "needs_review"
    }}

    Transcript:
    {transcription}

    Generated Summary:
    {summary}
    """

def evaluate_guardrail(transcription, summary):
    """
    Evaluate a medical summary against a transcript using the guardrail agent.

    Args:
        transcription (str): The original doctor-patient conversation transcript
        summary (str): The generated medical summary to evaluate

    Returns:
        dict: Guardrail evaluation results in JSON format
    """
    prompt = get_guardrail_prompt(transcription, summary)

    try:
        response = client.chat.completions.create(
            model="gpt-4o",
            messages=[{"role": "user", "content": prompt}],
            temperature=0
        )

        # Extract the JSON response
        response_text = response.choices[0].message.content.strip()

        # Try to parse the JSON response
        try:
            # Remove markdown code blocks if present
            if response_text.startswith("```json"):
                # Find the start and end of the JSON content
                start_marker = "```json"
                end_marker = "```"
                start_idx = response_text.find(start_marker) + len(start_marker)
                end_idx = response_text.rfind(end_marker)
                if end_idx > start_idx:
                    response_text = response_text[start_idx:end_idx].strip()
                else:
                    # Fallback: remove just the opening marker
                    response_text = response_text[len(start_marker):].strip()
            elif response_text.startswith("```"):
                # Handle case where it's just ``` without json
                start_marker = "```"
                end_marker = "```"
                start_idx = response_text.find(start_marker) + len(start_marker)
                end_idx = response_text.rfind(end_marker)
                if end_idx > start_idx:
                    response_text = response_text[start_idx:end_idx].strip()
                else:
                    response_text = response_text[len(start_marker):].strip()

            result = json.loads(response_text)
            return result
        except json.JSONDecodeError as e:
            # If JSON parsing fails, return an error structure
            return {
                "error": f"Failed to parse JSON response: {str(e)}",
                "raw_response": response_text,
                "overall_status": "error"
            }

    except Exception as e:
        return {
            "error": f"API call failed: {str(e)}",
            "overall_status": "error"
        }

def print_guardrail_results(results):
    """
    Print guardrail evaluation results in a clean, data-focused format suitable for Google Sheets.

    Args:
        results (dict): The guardrail evaluation results
    """
    if "error" in results:
        print(f"ERROR: {results['error']}")
        if "raw_response" in results:
            print(f"Raw response: {results['raw_response']}")
        return

    # Overall status
    status = results.get("overall_status", "unknown").upper()
    print(f"Overall Status: {status}")
    print()

    # Missing sections
    if results.get("missing_sections"):
        print("Missing Sections:")
        for section in results["missing_sections"]:
            print(f"- {section}")
        print()

    # Unexpected sections
    if results.get("unexpected_sections"):
        print("Unexpected Sections:")
        for section in results["unexpected_sections"]:
            print(f"- {section}")
        print()

    # Section reviews
    section_reviews = results.get("section_reviews", {})
    if section_reviews:
        print("Section Analysis:")
        print()

        for section_name, review in section_reviews.items():
            print(f"{section_name}:")

            # Check if section has any issues
            hallucinations = review.get("hallucinations", [])
            missing_info = review.get("missing_info", [])
            recommendations = review.get("recommendations", [])

            if not hallucinations and not missing_info and not recommendations:
                print("  Status: PASS")
            else:
                print("  Status: NEEDS_REVIEW")

                # Hallucinations
                if hallucinations:
                    print("  Hallucinations:")
                    for hall in hallucinations:
                        print(f"    - {hall.get('span', 'N/A')} | {hall.get('reason', 'N/A')}")

                # Missing info
                if missing_info:
                    print("  Missing Information:")
                    for missing in missing_info:
                        print(f"    - {missing.get('detail', 'N/A')} | {missing.get('reason', 'N/A')}")

                # Recommendations
                if recommendations:
                    print("  Recommendations:")
                    for rec in recommendations:
                        print(f"    - {rec}")

            print()

def main():
    """
    Main function to test the guardrail agent with the existing files.
    """
    # Read the transcript and summary files
    try:
        with open("transcript.txt", "r", encoding="utf-8") as f:
            transcript = f.read()

        with open("summary.txt", "r", encoding="utf-8") as f:
            summary = f.read()

        print("🚀 Running Guardrail Evaluation...")
        print("=" * 50)

        # Run the guardrail evaluation
        results = evaluate_guardrail(transcript, summary)

        # Print the results
        print_guardrail_results(results)

        # Save results to files
        with open("guardrail_results.json", "w", encoding="utf-8") as f:
            json.dump(results, f, indent=2)

        # Save clean data format for Google Sheets
        with open("guardrail_data.txt", "w", encoding="utf-8") as f:
            import sys
            from io import StringIO

            # Capture the clean output
            old_stdout = sys.stdout
            sys.stdout = captured_output = StringIO()
            print_guardrail_results(results)
            sys.stdout = old_stdout

            # Write to file
            f.write(captured_output.getvalue())

        print(f"\n💾 Results saved to guardrail_results.json")
        print(f"📊 Data saved to guardrail_data.txt (Google Sheets ready)")

    except FileNotFoundError as e:
        print(f"❌ Error: Could not find required file - {e}")
    except Exception as e:
        print(f"❌ Error: {e}")

if __name__ == "__main__":
    main()

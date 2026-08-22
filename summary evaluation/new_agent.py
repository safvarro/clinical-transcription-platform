import os
import json
from datetime import datetime
from dotenv import load_dotenv
from jinja2 import Template
from main_agent import initialize_bedrock_client, generate_summary_with_claude, read_transcript, save_summary
from GuardRail import evaluate_guardrail, print_guardrail_results

# Load environment variables
load_dotenv()

# AWS Bedrock configuration
CLAUDE_37_SONNET_PROFILE_ARN = "arn:aws:bedrock:us-east-1:000000000000:inference-profile/us.anthropic.claude-3-7-sonnet-20250219-v1:0"

class IterativeSummaryAgent:
    """
    An iterative agent that generates medical summaries and improves them based on guardrail feedback.
    """

    def __init__(self, max_iterations=3):
        self.max_iterations = max_iterations
        self.bedrock_client = None
        self.iteration_history = []

    def initialize(self):
        """Initialize the Bedrock client"""
        print("🔧 Initializing Iterative Summary Agent...")
        self.bedrock_client = initialize_bedrock_client()
        if not self.bedrock_client:
            raise Exception("Failed to initialize Bedrock client")
        print("✅ Agent initialized successfully")

    def create_improved_prompt(self, transcript, guardrail_feedback, iteration):
        """
        Create an improved prompt based on guardrail feedback using Jinja2 templating.

        Args:
            transcript (str): Original transcript
            guardrail_feedback (dict): Feedback from guardrail evaluation
            iteration (int): Current iteration number

        Returns:
            str: Improved prompt
        """

        # Base prompt template
        base_template = """
Please convert the following medical transcription into a medical summary format with clear sections and bullet points for easy reading.

{% if iteration > 1 %}
IMPORTANT: This is iteration {{ iteration }} of summary generation. Please address the following feedback from the previous evaluation:

{% if guardrail_feedback.section_reviews %}
SECTION-SPECIFIC FEEDBACK:
{% for section_name, review in guardrail_feedback.section_reviews.items() %}
{{ section_name }}:
{% if review.hallucinations %}
  - HALLUCINATIONS TO AVOID: {{ review.hallucinations | map(attribute='span') | join(', ') }}
{% endif %}
{% if review.missing_info %}
  - MISSING INFORMATION TO INCLUDE: {{ review.missing_info | map(attribute='detail') | join(', ') }}
{% endif %}
{% if review.recommendations %}
  - RECOMMENDATIONS: {{ review.recommendations | join(', ') }}
{% endif %}
{% endfor %}
{% endif %}

{% if guardrail_feedback.missing_sections %}
MISSING SECTIONS TO INCLUDE: {{ guardrail_feedback.missing_sections | join(', ') }}
{% endif %}

{% if guardrail_feedback.unexpected_sections %}
UNEXPECTED SECTIONS TO REMOVE: {{ guardrail_feedback.unexpected_sections | join(', ') }}
{% endif %}

Please ensure the new summary addresses all the above feedback while maintaining accuracy and completeness.
{% endif %}

Format the response exactly as follows:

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
• [Document objective clinician findings only. Organize by system (General, Musculoskeletal, Cardiovascular, Respiratory, Neurological, Skin). Use concise, clinical style in third person. Record normal findings explicitly. Keep strictly to observed/measured facts without interpretation.]

DIAGNOSIS
[Primary diagnosis or suspected conditions, also include labs, imaging, monitoring results with percentages or quantitative findings as available.]

ENCOUNTER PLAN
[Detailed plan including diagnostics, treatments, follow-up, lifestyle recommendations, and medication considerations. Use dashes for multiple steps. Include reasoning and clinical decision-making.
- Add educational elements provided to the patient regarding conditions and potential treatment options, even if not in benchmark.
- Include advice about avoiding activities that exacerbate conditions, even if missing in testing.]

Key requirements:
- Use bullet points (•) for easy reading
- Keep sections concise and scannable
- Only include information mentioned in the transcription
- Use clear, clinical language
- Focus on actionable information
- Do NOT use markdown formatting (no asterisks, no bold, no italics)
- Do NOT use # or ## characters anywhere
- Do NOT use any special characters except bullet points (•)
- Do NOT use any HTML tags (no <div>, <p>, <span>, etc.)
- Do NOT use any quotes or special punctuation marks
- Output plain text only
- Do NOT include any formatting codes or tags
- Do NOT include any CSS classes or styling

Transcription:
{{ transcript }}
        """

        # Create Jinja2 template
        template = Template(base_template)

        # Render with context
        prompt = template.render(
            transcript=transcript,
            guardrail_feedback=guardrail_feedback,
            iteration=iteration
        )

        return prompt

    def generate_summary_with_feedback(self, transcript, guardrail_feedback=None, iteration=1):
        """
        Generate summary using improved prompt based on feedback.

        Args:
            transcript (str): Medical transcript
            guardrail_feedback (dict): Previous guardrail feedback
            iteration (int): Current iteration number

        Returns:
            str: Generated summary
        """
        try:
            # Create improved prompt
            prompt = self.create_improved_prompt(transcript, guardrail_feedback, iteration)

            # Prepare the request body for Claude
            request_body = {
                "anthropic_version": "bedrock-2023-05-31",
                "max_tokens": 4000,
                "temperature": 0.1,  # Low temperature for consistent medical summaries
                "messages": [
                    {
                        "role": "user",
                        "content": prompt
                    }
                ]
            }

            # Make the API call to Bedrock
            response = self.bedrock_client.invoke_model(
                modelId=CLAUDE_37_SONNET_PROFILE_ARN,
                body=json.dumps(request_body),
                contentType='application/json'
            )

            # Parse the response
            response_body = json.loads(response['body'].read())

            # Extract the generated summary
            if 'content' in response_body and len(response_body['content']) > 0:
                summary = response_body['content'][0]['text']
                return summary
            else:
                raise Exception("No content in response")

        except Exception as e:
            print(f"Error generating summary in iteration {iteration}: {e}")
            return None

    def run_iterative_improvement(self, transcript_path="transcript.txt"):
        """
        Run the complete iterative improvement process.

        Args:
            transcript_path (str): Path to transcript file

        Returns:
            dict: Final results and iteration history
        """
        print("🚀 Starting Iterative Medical Summary Improvement")
        print("=" * 60)

        # Read transcript
        print("📖 Reading transcript...")
        transcript = read_transcript(transcript_path)
        if not transcript:
            raise Exception("Failed to read transcript")

        print(f"✅ Transcript loaded ({len(transcript)} characters)")

        # Initialize guardrail feedback
        guardrail_feedback = None

        for iteration in range(1, self.max_iterations + 1):
            print(f"\n🔄 ITERATION {iteration}/{self.max_iterations}")
            print("-" * 40)

            # Generate summary
            print(f"🤖 Generating summary (iteration {iteration})...")
            summary = self.generate_summary_with_feedback(transcript, guardrail_feedback, iteration)

            if not summary:
                print(f"❌ Failed to generate summary in iteration {iteration}")
                break

            print(f"✅ Summary generated ({len(summary)} characters)")

            # Save summary
            output_file = f"summary{iteration}.txt" if iteration > 1 else "summary.txt"
            if save_summary(summary, output_file):
                print(f"💾 Summary saved to {output_file}")

            # Run guardrail evaluation
            print(f"🛡️ Running guardrail evaluation (iteration {iteration})...")
            guardrail_results = evaluate_guardrail(transcript, summary)

            # Store iteration results
            iteration_data = {
                "iteration": iteration,
                "summary": summary,
                "guardrail_results": guardrail_results,
                "output_file": output_file,
                "timestamp": datetime.now().isoformat()
            }
            self.iteration_history.append(iteration_data)

            # Print guardrail results
            print(f"\n📊 Guardrail Results for Iteration {iteration}:")
            print_guardrail_results(guardrail_results)

            # Check if we should continue
            if "error" in guardrail_results:
                print(f"❌ Guardrail evaluation failed in iteration {iteration}")
                break

            # Check if summary passes (no issues)
            overall_status = guardrail_results.get("overall_status", "needs_review")
            if overall_status == "pass":
                print(f"🎉 Summary passed guardrail evaluation in iteration {iteration}!")
                break

            # Prepare feedback for next iteration
            guardrail_feedback = guardrail_results
            print(f"🔄 Preparing feedback for iteration {iteration + 1}...")

        # Save iteration history
        self.save_iteration_history()

        return {
            "final_iteration": len(self.iteration_history),
            "iteration_history": self.iteration_history,
            "final_summary": self.iteration_history[-1]["summary"] if self.iteration_history else None,
            "final_guardrail_results": self.iteration_history[-1]["guardrail_results"] if self.iteration_history else None
        }

    def save_iteration_history(self):
        """Save the complete iteration history to a JSON file"""
        try:
            with open("iteration_history.json", "w", encoding="utf-8") as f:
                json.dump(self.iteration_history, f, indent=2)
            print("💾 Iteration history saved to iteration_history.json")
        except Exception as e:
            print(f"Error saving iteration history: {e}")

    def print_final_report(self, results):
        """Print a comprehensive final report"""
        print("\n" + "="*60)
        print("📋 FINAL ITERATIVE IMPROVEMENT REPORT")
        print("="*60)

        print(f"Total Iterations: {results['final_iteration']}")

        if results['final_guardrail_results']:
            final_status = results['final_guardrail_results'].get('overall_status', 'unknown')
            print(f"Final Status: {final_status.upper()}")

        print(f"Final Summary File: summary{results['final_iteration']}.txt")

        print("\n📈 Improvement Summary:")
        for i, iteration_data in enumerate(self.iteration_history, 1):
            status = iteration_data['guardrail_results'].get('overall_status', 'unknown')
            print(f"  Iteration {i}: {status.upper()}")

        if results['final_summary']:
            print(f"\n📄 Final Summary Preview:")
            print("-" * 40)
            preview = results['final_summary'][:300] + "..." if len(results['final_summary']) > 300 else results['final_summary']
            print(preview)

def main():
    """Main function to run the iterative improvement process"""
    try:
        # Create and initialize the agent
        agent = IterativeSummaryAgent(max_iterations=3)
        agent.initialize()

        # Run iterative improvement
        results = agent.run_iterative_improvement()

        # Print final report
        agent.print_final_report(results)

        print("\n🎉 Iterative improvement process completed!")

    except Exception as e:
        print(f"❌ Error in iterative improvement process: {e}")

if __name__ == "__main__":
    main()

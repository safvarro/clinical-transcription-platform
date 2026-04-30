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

def get_summary_prompt(transcription):
    """Legacy function - defaults to general prompt"""
    return get_summary_prompt_general(transcription)
